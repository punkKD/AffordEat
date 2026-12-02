import sqlite3
from datetime import datetime

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea,
                               QVBoxLayout, QWidget)

from GUI.components.budget_ring import BudgetRing, budget_state
from GUI.components.recipe_view import clear_layout
from GUI.styles.apply_theme import apply_theme
from Meals.servings import format_amount
from Pantry.ingredient_name_matcher import IngredientNameMatcher
from GUI.components.text import title_case

EXPIRING_WITHIN_DAYS = 7      # same window the planner uses to put these first
MAX_EXPIRING_CARDS = 12


class DashboardPage(QWidget):
    navigate = Signal(str)

    def __init__(self, pantry_manager=None, recipe_store=None, data_manager=None):
        super().__init__()
        self.setObjectName("dashboard")
        self._pantry = pantry_manager
        self._recipes = recipe_store
        self._history = data_manager      # the latest saved plan, for the budget ring

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(18)

        title = QLabel("Dashboard")
        title.setObjectName("pageTitle")
        layout.addWidget(title)

        subtitle = QLabel("Welcome to AffordEat: good meals you can afford.")
        subtitle.setObjectName("subtitle")
        layout.addWidget(subtitle)

        top = QHBoxLayout()
        top.setSpacing(16)
        top.addWidget(self._build_budget_section())
        top.addWidget(self._build_expiring_section(), 1)
        layout.addLayout(top)

        self._card_parts = {}             # page name -> (description, button)
        cards = QHBoxLayout()
        cards.setSpacing(16)
        cards.addWidget(self.create_card(
            "♧", "Meal Planner", "Create a meal plan based on your budget and pantry.",
            "Start Planning", "plan_meals"), 1)
        cards.addWidget(self.create_card(
            "⬡", "My Pantry", "View, add and manage your ingredients.",
            "View Pantry", "my_pantry"), 1)
        cards.addWidget(self.create_card(
            "♥", "Diet & Allergies", "Set what you can't eat. Every meal plan follows it.",
            "Edit Diet && Allergies", "profile"), 1)
        layout.addLayout(cards)
        layout.addStretch()

        apply_theme(self)
        self.refresh()

    # ---------- budget ring ----------

    def _build_budget_section(self):
        section = QFrame()
        section.setObjectName("dashboardCard")
        section.setFixedWidth(300)
        layout = QVBoxLayout(section)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(10)
        heading = QLabel("Your budget")
        heading.setObjectName("sectionTitle")
        layout.addWidget(heading)
        self.budget_caption = QLabel()
        self.budget_caption.setObjectName("questionDescription")
        self.budget_caption.setWordWrap(True)
        layout.addWidget(self.budget_caption)

        self.budget_ring = BudgetRing()
        layout.addWidget(self.budget_ring, alignment=Qt.AlignmentFlag.AlignHCenter)
        self.budget_status = QLabel()
        self.budget_status.setObjectName("budgetRingStatus")
        self.budget_status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.budget_status)
        self.budget_detail = QLabel()
        self.budget_detail.setObjectName("budgetRingDetail")
        self.budget_detail.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.budget_detail.setWordWrap(True)
        layout.addWidget(self.budget_detail)
        layout.addStretch()
        return section

    def _latest_plan(self):
        if self._history is None:
            return None
        try:
            return self._history.get_past_data()
        except (sqlite3.Error, ValueError, KeyError, TypeError):
            return None

    def _refresh_budget(self):
        plan = self._latest_plan()
        budget = float(plan.get_data("budget") or 0) if plan else 0
        spent = float(plan.get_data("estimated_total_sgd") or 0) if plan else 0
        self.budget_ring.set_values(spent, budget)
        state = budget_state(spent, budget)
        if state == "none":
            self.budget_caption.setText("Save a meal plan to see how much of your budget "
                                        "it uses.")
            self.budget_status.setText("")
            self.budget_detail.setText("")
        else:
            meals = plan.get_data("number_of_meals") or 0
            self.budget_caption.setText(f"Latest saved plan: {meals} meal"
                                        f"{'s' if meals != 1 else ''}, {self._date(plan)}.")
            self.budget_status.setText({"ok": "✓ Within budget",
                                        "near": "⚠ Close to your budget",
                                        "over": "⚠ Over budget"}[state])
            self.budget_detail.setText(
                f"${spent:.2f} of ${budget:.2f} used ({spent / budget:.0%})")
        self.budget_status.setProperty("state", state)
        self.budget_status.style().unpolish(self.budget_status)
        self.budget_status.style().polish(self.budget_status)

    # "View current plan" while a saved plan is still being cooked from
    def _refresh_planner_card(self):
        parts = self._card_parts.get("plan_meals")
        if parts is None:
            return
        description, button = parts
        current = None
        if self._history is not None and hasattr(self._history, "get_current_plan"):
            try:
                current = self._history.get_current_plan()
            except (sqlite3.Error, RuntimeError, ValueError, KeyError, TypeError):
                current = None
        if current is None:
            description.setText("Create a meal plan based on your budget and pantry.")
            button.setText("Start Planning")
            return
        _plan_id, plan, bought = current
        meals = plan.get_data("number_of_meals") or 0
        items = len(plan.get_data("shopping_list") or [])
        description.setText(
            f"Current plan: {meals} meal{'s' if meals != 1 else ''}, saved "
            f"{self._date(plan)}. {min(len(bought), items)} of {items} items bought.")
        button.setText("View current plan")

    @staticmethod
    def _date(plan):
        try:
            created = datetime.fromisoformat(str(plan.get_data("date_created")))
            return f"{created.day} {created:%b}"
        except ValueError:
            return "date unknown"

    # ---------- use it soon ----------

    def _build_expiring_section(self):
        section = QFrame()
        section.setObjectName("dashboardCard")
        layout = QVBoxLayout(section)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(10)

        top = QHBoxLayout()
        heading = QLabel("Use it soon")
        heading.setObjectName("sectionTitle")
        top.addWidget(heading)
        top.addStretch()
        pantry = QPushButton("View pantry →")
        pantry.setObjectName("linkButton")
        pantry.clicked.connect(lambda: self.navigate.emit("my_pantry"))
        top.addWidget(pantry)
        layout.addLayout(top)

        self.expiring_caption = QLabel()
        self.expiring_caption.setObjectName("questionDescription")
        self.expiring_caption.setWordWrap(True)
        layout.addWidget(self.expiring_caption)

        self.expiring_scroll = QScrollArea()
        self.expiring_scroll.setObjectName("expiringScroll")
        self.expiring_scroll.setWidgetResizable(True)
        self.expiring_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.expiring_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.expiring_scroll.setFixedHeight(150)
        strip = QWidget()
        strip.setObjectName("expiringStrip")
        self.expiring_row = QHBoxLayout(strip)
        self.expiring_row.setContentsMargins(0, 0, 0, 6)
        self.expiring_row.setSpacing(12)
        self.expiring_scroll.setWidget(strip)
        layout.addWidget(self.expiring_scroll)

        self.plan_expiring_button = QPushButton("Plan meals that use these")
        self.plan_expiring_button.setObjectName("secondaryButton")
        self.plan_expiring_button.setToolTip("Meal plans already put recipes with these "
                                             "items first.")
        self.plan_expiring_button.clicked.connect(lambda: self.navigate.emit("plan_meals"))
        layout.addWidget(self.plan_expiring_button, alignment=Qt.AlignmentFlag.AlignLeft)
        layout.addStretch()
        return section

    def refresh(self):
        self._refresh_budget()
        self._refresh_planner_card()
        items = self._expiring_items()
        clear_layout(self.expiring_row)
        self.expiring_scroll.setVisible(bool(items))
        self.plan_expiring_button.setVisible(bool(items))
        if not items:
            self.expiring_caption.setText(
                f"Nothing in your pantry expires in the next {EXPIRING_WITHIN_DAYS} days. Nice!")
            return
        count = len(items)
        self.expiring_caption.setText(
            f"{count} item{'s' if count != 1 else ''} expire{'s' if count == 1 else ''} "
            f"within {EXPIRING_WITHIN_DAYS} days. Your meal plans use them first.")
        recipes = self._known_recipes()
        for item in items[:MAX_EXPIRING_CARDS]:
            self.expiring_row.addWidget(self._expiring_card(item, recipes))
        self.expiring_row.addStretch()

    # soonest first; expired items were already asked about at start-up
    def _expiring_items(self):
        if self._pantry is None:
            return []
        try:
            items = self._pantry.get_expiring(EXPIRING_WITHIN_DAYS)
        except (sqlite3.Error, ValueError):
            return []
        items = [item for item in items if not item.is_expired()]
        return sorted(items, key=lambda item: (item.expiry_date, item.name))

    # saved recipes first, then the rest of the library (no AI call)
    def _known_recipes(self):
        if self._recipes is None:
            return []
        try:
            saved = self._recipes.list()
            names = {meal.name.lower() for meal in saved}
            return saved + [meal for meal in self._recipes.library()
                            if meal.name.lower() not in names]
        except sqlite3.Error:
            return []

    @staticmethod
    def _recipe_using(name, recipes):
        for meal in recipes:
            if any(IngredientNameMatcher.same_ingredient(name, ingredient.name)
                   for ingredient in meal.ingredients):
                return meal.name
        return None

    def _expiring_card(self, item, recipes):
        card = QFrame()
        card.setObjectName("expiringCard")
        card.setFixedWidth(220)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(6)

        days = item.days_until_expiry()
        when = ("Expires today" if days == 0 else "Expires tomorrow" if days == 1
                else f"Expires in {days} days")
        badge = QLabel(when)
        badge.setObjectName("expiryBadge")
        badge.setProperty("urgency", "high" if days <= 1 else "medium" if days <= 3 else "low")
        layout.addWidget(badge, alignment=Qt.AlignmentFlag.AlignLeft)

        name = QLabel(title_case(item.name))
        name.setObjectName("expiringName")
        name.setWordWrap(True)
        layout.addWidget(name)
        quantity = QLabel(format_amount(item.quantity, item.unit))
        quantity.setObjectName("expiringQuantity")
        layout.addWidget(quantity)

        recipe = self._recipe_using(item.name, recipes)
        idea = QLabel(f"Try: {title_case(recipe)}" if recipe else "No saved recipe uses it yet")
        idea.setObjectName("expiringIdea" if recipe else "expiringNoIdea")
        idea.setWordWrap(True)
        layout.addWidget(idea)
        layout.addStretch()
        return card

    # ---------- shortcuts ----------

    def create_card(self, icon, title, description,
                    button_text, page_name):
        card = QFrame()
        card.setObjectName("dashboardCard")

        layout = QVBoxLayout(card)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)

        icon_label = QLabel(icon)
        icon_label.setObjectName("cardIcon")
        layout.addWidget(icon_label)

        title_label = QLabel(title)
        title_label.setObjectName("cardTitle")
        layout.addWidget(title_label)

        description_label = QLabel(description)
        description_label.setObjectName("cardDescription")
        description_label.setWordWrap(True)
        layout.addWidget(description_label, 1, Qt.AlignmentFlag.AlignTop)

        button = QPushButton(button_text)
        button.setObjectName("greenButton")
        button.clicked.connect(
            lambda: self.navigate.emit(page_name)
        )
        layout.addWidget(button)
        if hasattr(self, "_card_parts"):
            self._card_parts[page_name] = (description_label, button)

        return card
