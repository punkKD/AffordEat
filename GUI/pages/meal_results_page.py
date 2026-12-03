import sqlite3
from datetime import datetime

from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QFrame,
    QScrollArea, QProgressBar, QMessageBox, QCheckBox, QTabWidget, QApplication
)

from GUI.components.app_message_box import AppMessageBox
from GUI.components.recipe_badges import RecipeBadgeRow
from GUI.components.recipe_view import RecipeView, nutrition_tiles
from GUI.dialogs.past_plans_dialog import PastPlansDialog
from GUI.dialogs.price_dialog import PriceDialog
from GUI.dialogs.rate_meals_dialog import RateMealsDialog
from GUI.dialogs.receipt_dialog import ReceiptDialog
from GUI.dialogs.spending_dialog import SpendingDialog
from Meals.grocery_item import GroceryItem
from Meals.meal import Meal
from Meals.meal_plan import MealPlan
from Meals.meal_plan_notes import get_plan_notes
from Meals.nutrition import MEAL_GUIDE_KCAL, plan_estimate
from Meals.shop_sections import group, section_name, share_text
from Prices.price_store import ingredient_key
from GUI.components.text import title_case



class MealResultsMixin:
    def _build_results(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setSpacing(14)
        header = QHBoxLayout()

        heading = QVBoxLayout()
        title = QLabel("Your Meal Plan")
        title.setObjectName("pageTitle")
        heading.addWidget(title)
        self.meals_summary_label = QLabel()
        self.meals_summary_label.setObjectName("subtitle")
        heading.addWidget(self.meals_summary_label)
        header.addLayout(heading)
        header.addStretch()

        self.budget_status_label = QLabel()
        self.budget_status_label.setObjectName("budgetStatus")
        header.addWidget(self.budget_status_label, alignment=Qt.AlignmentFlag.AlignVCenter)

        self.new_plan_button = QPushButton("New meal plan")
        self.new_plan_button.setObjectName("secondaryButton")
        self.new_plan_button.setToolTip("Start another plan. Its recipes stay in your "
                                        "recipe library.")
        self.new_plan_button.clicked.connect(self.start_new_plan)
        header.addWidget(self.new_plan_button)

        self.past_plans_button = QPushButton("Past plans")
        self.past_plans_button.setObjectName("secondaryButton")
        self.past_plans_button.setToolTip("Cook a plan you saved before again")
        self.past_plans_button.clicked.connect(self.open_past_plans)
        header.addWidget(self.past_plans_button)

        self.save_plan_button = QPushButton("Save Final Plan")
        self.save_plan_button.setObjectName("greenButton")
        self.save_plan_button.clicked.connect(self.save_current_plan)
        header.addWidget(self.save_plan_button)

        self.finish_plan_button = QPushButton("✓  Finish plan")
        self.finish_plan_button.setObjectName("greenButton")
        self.finish_plan_button.setToolTip("Done cooking from this plan? It stays in your "
                                           "history.")
        self.finish_plan_button.clicked.connect(self.finish_current_plan)
        self.finish_plan_button.hide()
        header.addWidget(self.finish_plan_button)

        layout.addLayout(header)

        self.save_status_label = QLabel(
            "Swap meals as desired, then save your final plan."
        )
        self.save_status_label.setObjectName("subtitle")
        self.save_status_label.setWordWrap(True)
        layout.addWidget(self.save_status_label)

        summary = QFrame()
        summary.setObjectName("dashboardCard")
        summary_layout = QVBoxLayout(summary)
        summary_layout.setContentsMargins(24, 24, 24, 24)
        summary_layout.setSpacing(12)

        metrics = QHBoxLayout()
        self.total_label = QLabel()
        self.total_label.setObjectName("summaryValue")
        total_card = QFrame()
        total_card.setObjectName("budgetMetricCard")
        total_card_layout = QVBoxLayout(total_card)
        total_card_layout.addWidget(QLabel("Estimated cost"))
        total_card_layout.addWidget(self.total_label)
        metrics.addWidget(total_card)

        self.remaining_label = QLabel()
        self.remaining_label.setObjectName("budgetRemainingValue")
        remaining_card = QFrame()
        remaining_card.setObjectName("budgetMetricCard")
        remaining_card_layout = QVBoxLayout(remaining_card)
        remaining_card_layout.addWidget(QLabel("Remaining budget"))
        remaining_card_layout.addWidget(self.remaining_label)
        metrics.addWidget(remaining_card)
        summary_layout.addLayout(metrics)

        usage_header = QHBoxLayout()
        usage_title = QLabel("Budget used")
        usage_title.setObjectName("budgetMetricCaption")
        usage_header.addWidget(usage_title)
        usage_header.addStretch()
        self.budget_percentage_label = QLabel()
        self.budget_percentage_label.setObjectName("summaryValue")
        usage_header.addWidget(self.budget_percentage_label)
        summary_layout.addLayout(usage_header)

        self.budget_progress = QProgressBar()
        self.budget_progress.setRange(0, 100)
        self.budget_progress.setTextVisible(False)
        summary_layout.addWidget(self.budget_progress)
        layout.addWidget(summary)

        self.results_tabs = QTabWidget()
        self.results_tabs.setObjectName("mealResultsTabs")

        planned_page = QWidget()
        planned_page_layout = QVBoxLayout(planned_page)
        planned_page_layout.setContentsMargins(8, 8, 8, 8)
        planned_scroll = QScrollArea()
        planned_scroll.setWidgetResizable(True)
        planned_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.results_container = QWidget()
        self.results_layout = QVBoxLayout(self.results_container)
        self.results_layout.setContentsMargins(4, 4, 4, 8)
        self.results_layout.setSpacing(12)
        planned_scroll.setWidget(self.results_container)
        planned_page_layout.addWidget(planned_scroll)
        self.results_tabs.addTab(planned_page, "Planned Meals")

        shopping_page = QWidget()
        shopping_layout = QVBoxLayout(shopping_page)
        shopping_layout.setContentsMargins(8, 8, 8, 8)
        shopping_header = QHBoxLayout()
        self.shopping_total_label = QLabel()
        self.shopping_total_label.setObjectName("summaryValue")
        shopping_header.addWidget(self.shopping_total_label)
        shopping_header.addStretch()
        self.copy_list_button = QPushButton("Copy the list")
        self.copy_list_button.setObjectName("secondaryButton")
        self.copy_list_button.setToolTip("Copy what's left to buy as text, sorted by "
                                         "supermarket section, e.g. to send to a family chat")
        self.copy_list_button.clicked.connect(self._copy_shopping_list)
        shopping_header.addWidget(self.copy_list_button)
        self.shopping_progress_label = QLabel()
        self.shopping_progress_label.setObjectName("subtitle")
        shopping_header.addWidget(self.shopping_progress_label)
        shopping_layout.addLayout(shopping_header)

        # fills up as items are ticked: what's in the basket, and the budget left
        self.basket_card = QFrame()
        self.basket_card.setObjectName("basketCard")
        basket_layout = QVBoxLayout(self.basket_card)
        basket_layout.setContentsMargins(16, 12, 16, 12)
        basket_layout.setSpacing(8)
        basket_text = QHBoxLayout()
        self.basket_label = QLabel()
        self.basket_label.setObjectName("basketValue")
        basket_text.addWidget(self.basket_label)
        basket_text.addStretch()
        self.basket_budget_label = QLabel()
        self.basket_budget_label.setObjectName("basketBudget")
        basket_text.addWidget(self.basket_budget_label)
        basket_layout.addLayout(basket_text)
        self.basket_progress = QProgressBar()
        self.basket_progress.setObjectName("basketProgress")
        self.basket_progress.setRange(0, 100)
        self.basket_progress.setTextVisible(False)
        basket_layout.addWidget(self.basket_progress)
        # what was actually paid, for a saved plan (Meals/spending.py)
        spend_row = QHBoxLayout()
        self.spending_label = QLabel()
        self.spending_label.setObjectName("spendingText")
        self.spending_label.setWordWrap(True)
        spend_row.addWidget(self.spending_label, 1)
        self.spending_button = QPushButton("Enter what you paid…")
        self.spending_button.setObjectName("secondaryButton")
        self.spending_button.setToolTip("The receipt total, or what items cost, to see how "
                                        "the estimate did")
        self.spending_button.clicked.connect(self._enter_spending)
        spend_row.addWidget(self.spending_button)
        self.receipt_button = QPushButton("Scan the receipt… · 1 AI call")
        self.receipt_button.setObjectName("secondaryButton")
        self.receipt_button.setToolTip("Its prices become yours, what you bought goes into the "
                                       "pantry, and it counts towards what you paid")
        self.receipt_button.clicked.connect(self.scan_receipt)
        self.receipt_button.setVisible(getattr(self, "_receipt_reader", None) is not None
                                       and self._receipt_reader.available)
        spend_row.addWidget(self.receipt_button)
        basket_layout.addLayout(spend_row)
        shopping_layout.addWidget(self.basket_card)

        shopping_scroll = QScrollArea()
        shopping_scroll.setWidgetResizable(True)
        shopping_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.shopping_list_container = QWidget()
        self.shopping_list_layout = QVBoxLayout(self.shopping_list_container)
        self.shopping_list_layout.setContentsMargins(4, 4, 4, 8)
        self.shopping_list_layout.setSpacing(10)
        shopping_scroll.setWidget(self.shopping_list_container)
        shopping_layout.addWidget(shopping_scroll)
        self.results_tabs.addTab(shopping_page, "Shopping List")
        layout.addWidget(self.results_tabs, 1)

        self._stack.addWidget(page)

        # the full recipe opens inside the planner (RECIPE_PAGE), with Back to the plan
        self.recipe_view = RecipeView(self._recipe_store)
        self.recipe_view.back_requested.connect(
            lambda: self._stack.setCurrentIndex(self.RESULTS_PAGE))
        self.recipe_view.saved_changed.connect(lambda *_: self.sync_saved_recipes())
        self._stack.addWidget(self.recipe_view)


    def _show_plan(self, meal_plan):
        self._current_meal_plan = meal_plan
        self._bought = {}       # a new plan starts with nothing bought
        self._plan_saved = False
        self._plan_id = None
        self._show_saved_state()
        self._render_current_plan()
        self.status_label.clear()
        self._stack.setCurrentIndex(self.RESULTS_PAGE)

    # Save Final Plan before saving; Finish plan once it is the current plan
    def _show_saved_state(self, saved_on=None):
        saved = self._plan_saved
        self.save_plan_button.setVisible(not saved)
        self.save_plan_button.setText("Save Final Plan")
        self.save_plan_button.setEnabled(True)
        self.finish_plan_button.setVisible(saved and self._plan_id is not None)
        if not saved:
            self.save_status_label.setText("Swap meals as desired, then save your final plan.")
        elif saved_on:
            self.save_status_label.setText(
                f"Your current plan, saved {saved_on}. Tick items as you buy them; "
                "tap Finish plan when you're done cooking from it.")
        else:
            self.save_status_label.setText(
                "Saved. This is your current plan: it stays here when you close AffordEat. "
                "Tap Finish plan when you're done cooking from it.")

    # after a restart: the saved plan the user is cooking from, with its ticks
    def _restore_current_plan(self):
        if self._meal_plan_service is None or not hasattr(self._meal_plan_service,
                                                          "current_plan"):
            return False
        try:
            found = self._meal_plan_service.current_plan()
        except (sqlite3.Error, RuntimeError, ValueError, KeyError, TypeError):
            return False
        if found is None:
            return False
        plan_id, plan, bought, saved_on = found
        self._current_meal_plan = plan
        self._plan_saved = True
        self._plan_id = plan_id
        self._bought = dict(bought)
        self._request_budget = plan.request.budget
        self._set_budget_mode(plan.request.budget_mode)   # the next plan starts the same
        self._show_saved_state(self._saved_date(saved_on))
        self._render_current_plan()
        self._stack.setCurrentIndex(self.RESULTS_PAGE)
        return True

    @staticmethod
    def _saved_date(value):
        try:
            saved = datetime.fromisoformat(str(value))
        except ValueError:
            return None
        return f"{saved.day} {saved:%b}"

    @property
    def has_current_plan(self):
        return self._current_meal_plan is not None and self._plan_id is not None

    # done cooking from it: it stays in the history, and planning starts fresh
    def finish_current_plan(self):
        if self._plan_id is None:
            return False
        answer = AppMessageBox.question(
            self, "Finish this plan?",
            "Done cooking from this plan? It stays in your history, and its recipes stay "
            "in My Recipes.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes,
            labels={QMessageBox.StandardButton.Yes: "Finish plan",
                    QMessageBox.StandardButton.No: "Keep cooking from it"})
        if answer != QMessageBox.StandardButton.Yes:
            return False
        try:
            self._meal_plan_service.finish_plan(self._plan_id)
        except sqlite3.Error as error:
            QMessageBox.critical(self, "Could not finish the plan", str(error))
            return False
        meals = list(self._current_meal_plan.meals) if self._current_meal_plan else []
        self._close_plan()
        if meals and self._recipe_store is not None:
            RateMealsDialog(meals, self._recipe_store, self).exec()
        return True

    def _close_plan(self):
        self._current_meal_plan = None
        self._plan_saved = False
        self._plan_id = None
        self._bought = {}
        self._use_saved_recipes = False
        self._show_saved_state()
        self._stack.setCurrentIndex(self.MODE_PAGE)


    def _render_current_plan(self):
        meal_plan = self._current_meal_plan
        if meal_plan is None:
            return

        total = meal_plan.total_cost()
        remaining = meal_plan.budget_remaining()
        plan_request = getattr(meal_plan, "request", None)
        budget = self._request_budget or getattr(plan_request, "budget", 0)
        percentage = int(round(total / budget * 100)) if budget > 0 else 0
        over_budget = budget > 0 and total > budget + 0.005
        within_budget = budget > 0 and not over_budget
        # best value may go a little over on purpose: amber, not red
        stretched = over_budget and getattr(plan_request, "budget_mode", "") == "best_value" \
            and total <= getattr(plan_request, "spending_limit", budget) + 0.005

        self.meals_summary_label.setText(
            f"{len(meal_plan.meals)} meals planned for this week"
        )
        self.total_label.setText(f"${total:.2f}")
        self.remaining_label.setText(f"${remaining:.2f}" if remaining >= 0
                                     else f"-${-remaining:.2f}")
        self.budget_percentage_label.setText(f"{percentage}%")
        self.budget_progress.setValue(max(0, min(100, percentage)))
        self.budget_status_label.setText(
            "Within budget" if within_budget
            else f"Best value: ${total - budget:.2f} over" if stretched
            else "Over budget" if over_budget
            else "Budget unavailable"
        )
        self.budget_status_label.setToolTip(
            "You chose Best value, so the plan may go up to 10% over for better meals."
            if stretched else "")
        self.budget_status_label.setProperty("overBudget", over_budget and not stretched)
        self.budget_status_label.setProperty("stretched", stretched)
        style = self.budget_status_label.style()
        style.unpolish(self.budget_status_label)
        style.polish(self.budget_status_label)

        self._clear_layout(self.results_layout)
        self._clear_layout(self.shopping_list_layout)
        self._save_buttons = []

        found = plan_estimate(meal_plan.meals)
        self.plan_nutrition_card = self._plan_nutrition_card(found) if found else None
        if self.plan_nutrition_card is not None:
            self.results_layout.addWidget(self.plan_nutrition_card)

        for index, meal in enumerate(meal_plan.meals, start=1):
            self.results_layout.addWidget(
                self._create_meal_card(index, meal, meal_plan)
            )

        if not meal_plan.spare_meals:
            empty_swaps = QLabel("No alternative meals are available to swap in.")
            empty_swaps.setObjectName("emptyState")
            self.results_layout.addWidget(empty_swaps)

        notes = get_plan_notes(meal_plan)
        if notes:
            notes_card = QFrame()
            notes_card.setObjectName("planNotesCard")
            notes_layout = QVBoxLayout(notes_card)
            notes_title = QLabel("Plan notes")
            notes_title.setObjectName("sectionTitle")
            notes_layout.addWidget(notes_title)
            for note in notes:
                note_label = QLabel(note)
                note_label.setWordWrap(True)
                notes_layout.addWidget(note_label)
            self.results_layout.addWidget(notes_card)
        self.results_layout.addStretch()
        self._render_shopping_list(meal_plan.shopping_list, total)


    # the plan's nutrition for one person: an average meal, and every meal together
    # (Meals/nutrition.py, worked out on this computer, no AI)
    def _plan_nutrition_card(self, found):
        card = QFrame()
        card.setObjectName("dashboardCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(10)
        title = QLabel("Nutrition · an average meal, per person")
        title.setObjectName("sectionTitle")
        layout.addWidget(title)
        n = found.meals_counted
        layout.addLayout(nutrition_tiles(found.kcal / n, found.protein / n,
                                         found.carbs / n, found.fat / n))
        low, high = MEAL_GUIDE_KCAL
        text = QLabel(found.describe(title_case))
        text.setWordWrap(True)
        layout.addWidget(text)
        guide = QLabel(f"A rough estimate from the ingredients. Most adults need about "
                       f"2,000 kcal a day, so a main meal is often {low}–{high} kcal.")
        guide.setObjectName("questionDescription")
        guide.setWordWrap(True)
        layout.addWidget(guide)
        return card

    def _create_meal_card(self, index, meal, meal_plan):
        card = QFrame()
        card.setObjectName("dashboardCard")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(20, 16, 20, 16)
        card_layout.setSpacing(12)

        number = QLabel(f"MEAL {index}")
        number.setObjectName("mealNumber")
        card_layout.addWidget(number)

        meal_title = QLabel(title_case(meal.name))
        meal_title.setObjectName("mealTitle")
        meal_title.setWordWrap(True)
        card_layout.addWidget(meal_title)
        card_layout.addWidget(RecipeBadgeRow(meal))
        # a family-style spread: its dishes, and any that aren't for everyone
        dishes = getattr(meal, "dishes", None) or []
        if dishes:
            text = QLabel("👪 Rice with " + ", ".join(
                title_case(dish["name"])
                + (f" (not for {', '.join(dish['not_for'])})" if dish.get("not_for") else "")
                for dish in dishes))
            text.setObjectName("mealSpreadDishes")
            text.setWordWrap(True)
            card_layout.addWidget(text)

        ingredients = list(getattr(meal, "ingredients", []))
        ingredient_names = [
            self._ingredient_name(ingredient)
            for ingredient in ingredients
            if self._ingredient_name(ingredient)
        ]
        preview = QLabel(
            ", ".join(title_case(name) for name in ingredient_names)
            if ingredient_names
            else "Ingredient details unavailable"
        )
        preview.setObjectName("mealIngredientPreview")
        preview.setWordWrap(True)
        card_layout.addWidget(preview)

        separator = QFrame()
        separator.setFrameShape(QFrame.Shape.HLine)
        separator.setObjectName("mealCardSeparator")
        card_layout.addWidget(separator)

        details = QWidget()
        details_layout = QVBoxLayout(details)
        details_layout.setContentsMargins(0, 0, 0, 0)
        details_layout.setSpacing(8)
        if ingredients:
            for ingredient in ingredients:
                details_layout.addWidget(self._create_ingredient_row(ingredient))
        else:
            details_layout.addWidget(
                QLabel("Ingredient details are not available for this meal.")
            )
        details.hide()

        actions = QHBoxLayout()
        view_button = QPushButton("View ingredients")
        view_button.setObjectName("linkButton")
        view_button.setCheckable(True)
        view_button.toggled.connect(
            lambda expanded, panel=details, button=view_button:
                self._toggle_ingredient_details(expanded, panel, button)
        )
        actions.addWidget(view_button)
        actions.addStretch()

        if getattr(meal, "has_recipe", False):
            recipe_button = QPushButton("View recipe")
            recipe_button.setObjectName("secondaryButton")
            recipe_button.clicked.connect(
                lambda _checked=False, chosen=meal: self._open_recipe(chosen))
            actions.addWidget(recipe_button)
        if self._recipe_store is not None and getattr(meal, "has_recipe", False):
            saved = self._is_recipe_saved(meal)
            save_button = QPushButton("♥  Favourite" if saved else "♡  Favourite")
            save_button.setObjectName("saveRecipeButton")
            save_button.setCheckable(True)
            save_button.setChecked(saved)
            save_button.setToolTip("Favourites are shown first in My Recipes")
            save_button.clicked.connect(
                lambda _checked=False, chosen=meal: self._toggle_recipe_saved(chosen))
            actions.addWidget(save_button)
            self._save_buttons.append((meal, save_button))

        swap_button = QPushButton("Swap meal")
        swap_button.setObjectName("secondaryButton")
        can_swap = (
            bool(meal_plan.spare_meals)
            and self._meal_swapper is not None
            and not self._plan_saved
            and not getattr(self, "_mock_mode_active", False)
        )
        swap_button.setEnabled(can_swap)
        if not meal_plan.spare_meals:
            swap_button.setToolTip("No alternative meals are available.")
        elif self._meal_swapper is None:
            swap_button.setToolTip("Meal swapping is unavailable.")
        elif self._plan_saved:
            swap_button.setToolTip("The final plan has already been saved.")
        swap_button.clicked.connect(
            lambda _checked=False, meal_index=index - 1:
                self._swap_meal(meal_index)
        )
        actions.addWidget(swap_button)
        card_layout.addLayout(actions)
        card_layout.addWidget(details)
        return card


    # ---------- recipes ----------

    def _open_recipe(self, meal):
        self.recipe_view.show_meal(meal)
        self._stack.setCurrentIndex(self.RECIPE_PAGE)


    def _is_recipe_saved(self, meal):
        try:
            return self._recipe_store.is_saved(meal.name)
        except sqlite3.Error:
            return False


    def _toggle_recipe_saved(self, meal):
        try:
            if self._recipe_store.is_saved(meal.name):
                self._recipe_store.delete(meal.name)
            else:
                self._recipe_store.save(meal)
        except sqlite3.Error as error:
            QMessageBox.warning(self, "Recipe not saved", str(error))
        self.sync_saved_recipes()


    # updates the ♡ buttons in place (re-rendering would untick the shopping list),
    # e.g. after a recipe is saved from the recipe view or removed in My Recipes
    def sync_saved_recipes(self):
        for meal, button in getattr(self, "_save_buttons", []):
            saved = self._is_recipe_saved(meal)
            button.setChecked(saved)
            button.setText("♥  Favourite" if saved else "♡  Favourite")


    def _create_ingredient_row(self, ingredient):
        row = QFrame()
        row.setObjectName("ingredientDetailRow")
        row_layout = QHBoxLayout(row)
        row_layout.setContentsMargins(10, 8, 10, 8)

        name = self._ingredient_name(ingredient)
        product = self._ingredient_value(ingredient, "product")
        price = self._ingredient_value(ingredient, "estimated_price_sgd")

        labels = QVBoxLayout()
        amount = ingredient.amount_text() if hasattr(ingredient, "amount_text") else ""
        name_label = QLabel((title_case(name) if name else "Ingredient")
                            + (f"  ·  {amount}" if amount else ""))
        name_label.setObjectName("ingredientName")
        labels.addWidget(name_label)
        if product:
            product_label = QLabel(product)
            product_label.setObjectName("ingredientProduct")
            product_label.setWordWrap(True)
            labels.addWidget(product_label)
        row_layout.addLayout(labels, 1)

        if isinstance(price, (int, float)):
            price_label = QLabel(f"${price:.2f}")
            price_label.setObjectName("ingredientPrice")
            row_layout.addWidget(price_label)
        return row


    @staticmethod
    def _ingredient_value(ingredient, field):
        if isinstance(ingredient, dict):
            return ingredient.get(field)
        return getattr(ingredient, field, None)


    def _ingredient_name(self, ingredient):
        name = self._ingredient_value(ingredient, "name")
        return name if isinstance(name, str) else ""


    @staticmethod
    def _toggle_ingredient_details(expanded, panel, button):
        panel.setVisible(expanded)
        button.setText("Hide ingredients" if expanded else "View ingredients")


    def _render_shopping_list(self, shopping_items, total):
        self.shopping_total_label.setText(
            f"Estimated total: ${total:.2f}"
        )
        self.shopping_checkboxes = []
        self._shopping_prices = []      # one per checkbox
        self._shopping_cards = []
        self._pantry_tags = []
        self._shared_now = self._shared_prices()
        self.basket_card.setVisible(bool(shopping_items))
        self.copy_list_button.setVisible(bool(shopping_items))

        if not shopping_items:
            empty_state = QLabel(
                "Nothing to buy. Your ingredients are covered by your pantry."
            )
            empty_state.setObjectName("emptyState")
            self.shopping_list_layout.addWidget(empty_state)
            self.shopping_progress_label.setText("0 items to buy")
            self.shopping_list_layout.addStretch()
            return

        # in the order of the shop, under each section's name (Meals/shop_sections.py)
        for section, items in group(shopping_items):
            heading = QLabel(section_name(section))
            heading.setObjectName("shoppingSectionTitle")
            self.shopping_list_layout.addWidget(heading)
            for item in items:
                self._add_shopping_item(item)

        self.shopping_list_layout.addStretch()
        self._update_shopping_progress()

    def _add_shopping_item(self, item):
        card = QFrame()
        card.setObjectName("shoppingItemCard")
        row_layout = QHBoxLayout(card)
        row_layout.setContentsMargins(16, 12, 16, 12)

        checkbox = QCheckBox(title_case(item.name))
        checkbox.setObjectName("shoppingItemCheck")
        checkbox.setAccessibleDescription(item.product)
        checkbox.setToolTip("Tick it when it's in your basket: it goes straight "
                            "into your pantry")
        # still ticked after a swap or save re-draws the list (not added twice)
        checkbox.setChecked(item.name in self._bought)
        checkbox.toggled.connect(
            lambda bought, box=checkbox, chosen=item: self._mark_bought(chosen, box, bought))
        checkbox.toggled.connect(self._update_shopping_progress)
        self.shopping_checkboxes.append(checkbox)
        self._shopping_prices.append(item.estimated_price_sgd or 0)
        self._shopping_cards.append(card)
        row_layout.addWidget(checkbox, 1)

        product = QLabel(item.product)
        product.setObjectName("shoppingProduct")
        product.setWordWrap(True)
        row_layout.addWidget(product, 2)

        mine = self._my_price(item.name)
        if mine is not None:
            tag = QLabel("Your price")
            tag.setObjectName("myPriceTag")
            tag.setToolTip(f"You set this price: {mine.where}"
                           + (", on promotion" if mine.on_promotion else ""))
            row_layout.addWidget(tag)
        else:
            shared = getattr(self, "_shared_now", {}).get(ingredient_key(item.name))
            if shared is not None and abs(shared.price - (item.estimated_price_sgd or 0)) < 0.005:
                tag = QLabel(f"{shared.label} · {shared.people}")
                tag.setObjectName("sharedPriceTag")
                tag.setToolTip(f"What others here paid: {shared.to_json()['text']}. "
                               "Correct it to use your own price.")
                row_layout.addWidget(tag)

        pantry_tag = QLabel("✓ In pantry")
        pantry_tag.setObjectName("atHomeTag")
        pantry_tag.setVisible(checkbox.isChecked())
        self._pantry_tags.append(pantry_tag)
        row_layout.addWidget(pantry_tag)

        price = QLabel(f"${item.estimated_price_sgd:.2f}")
        price.setObjectName("ingredientPrice")
        row_layout.addWidget(price)
        if self._price_store is not None and not getattr(self, "_mock_mode_active", False):
            edit = QPushButton("✎")
            edit.setObjectName("editPriceButton")
            edit.setToolTip("Wrong price? Correct it: your price is used in every plan")
            edit.clicked.connect(lambda _checked=False, chosen=item: self._edit_price(chosen))
            row_layout.addWidget(edit)
        self.shopping_list_layout.addWidget(card)

    # what's left to buy as text, for a family chat or a note
    def _copy_shopping_list(self):
        plan = self._current_meal_plan
        if plan is None:
            return
        count = len(plan.meals)
        text = share_text(plan.shopping_list, self._bought,
                          title=f"Shopping list · {count} meal{'s' if count != 1 else ''}")
        QApplication.clipboard().setText(text)
        self.last_copied = text
        self.save_status_label.setText("Shopping list copied. Paste it into a chat or a note.")


    # ---------- prices the user corrected ----------

    # the shared prices this plan uses (Prices/shared_prices.py), by ingredient key
    def _shared_prices(self):
        if self._price_store is None or getattr(self, "_mock_mode_active", False):
            return {}
        try:
            return self._price_store.shared_in_use()
        except sqlite3.Error:
            return {}

    def _my_price(self, name):
        if self._price_store is None:
            return None
        try:
            return self._price_store.my_price(name)
        except sqlite3.Error:
            return None


    def _edit_price(self, item):
        dialog = PriceDialog(self._price_store, item.name, item.product,
                             item.estimated_price_sgd, self)
        if not dialog.exec():
            return
        if dialog.saved is not None:
            self._reprice_current_plan()
            self.save_status_label.setText(
                f"Saved: {title_case(item.name)} at ${dialog.saved.price:.2f} "
                f"({dialog.saved.where}). Every plan uses your price from now on.")
        elif dialog.reset:
            self.save_status_label.setText(
                f"{title_case(item.name)} goes back to the AI's estimate from your next plan.")
            self._render_current_plan()


    # the open plan, with the user's prices put in, so totals and the budget update now
    def _reprice_current_plan(self):
        plan = self._current_meal_plan
        if plan is None or self._price_store is None:
            return

        def repriced(meals):
            dicts = [meal.to_dict() for meal in meals]
            self._price_store.apply_to_meals(dicts)
            return [Meal.from_dict(meal) for meal in dicts]

        shopping = [{"ingredients": [item.to_dict() for item in plan.shopping_list]}]
        self._price_store.apply_to_meals(shopping)
        self._current_meal_plan = MealPlan(
            repriced(plan.meals),
            [GroceryItem(entry["name"], entry["product"], entry["estimated_price_sgd"])
             for entry in shopping[0]["ingredients"]],
            plan.request, repriced(plan.spare_meals))
        self._render_current_plan()


    # ticked: one pack goes into the pantry now; unticked (a mis-tap): it comes out again
    def _mark_bought(self, item, checkbox, bought):
        pantry = self._pantry_manager
        if getattr(self, "_mock_mode_active", False):
            pantry = None                  # demo plans never touch the real pantry
        try:
            if bought:
                self._bought[item.name] = pantry.add_bought(item.name) if pantry else None
            elif item.name in self._bought:
                if pantry:
                    pantry.remove_bought(item.name, self._bought[item.name])
                del self._bought[item.name]
        except (sqlite3.Error, OSError, ValueError, TypeError) as error:
            with QSignalBlocker(checkbox):
                checkbox.setChecked(not bought)
            QMessageBox.warning(self, "Pantry not updated",
                                f"Could not update {title_case(item.name)} in your pantry: {error}")
        for box, tag in zip(self.shopping_checkboxes, self._pantry_tags):
            tag.setVisible(box.isChecked())
        if self._plan_saved and self._plan_id is not None:
            try:     # so the ticks are still there after a restart
                self._meal_plan_service.remember_bought(self._plan_id, self._bought)
            except sqlite3.Error:
                pass


    def _update_shopping_progress(self):
        total = len(self.shopping_checkboxes)
        checked = sum(item.isChecked() for item in self.shopping_checkboxes)
        self.shopping_progress_label.setText(
            f"{checked} of {total} items checked"
        )
        list_total = sum(getattr(self, "_shopping_prices", []))
        spent = sum(price for box, price in zip(self.shopping_checkboxes, self._shopping_prices)
                    if box.isChecked())
        to_buy = max(list_total - spent, 0)
        self.basket_label.setText(
            f"In your basket: ${spent:.2f}"
            + (f"  ·  ${to_buy:.2f} still to buy" if checked < total else "  ·  All bought!"))
        self.basket_progress.setValue(int(round(spent / list_total * 100)) if list_total else 0)

        plan = self._current_meal_plan
        budget = self._request_budget or getattr(getattr(plan, "request", None), "budget", 0)
        left = (budget or 0) - spent
        self.basket_budget_label.setText(
            "" if not budget
            else f"${left:.2f} of your ${budget:.2f} budget left" if left >= 0
            else f"${-left:.2f} over your ${budget:.2f} budget")
        self.basket_budget_label.setProperty("overBudget", left < 0)
        self._restyle(self.basket_budget_label)
        for box, card in zip(self.shopping_checkboxes, self._shopping_cards):
            card.setProperty("done", box.isChecked())    # ticked items fade out
            self._restyle(card)
        self._show_spending()

    # ---------- what was actually paid ----------

    def _show_spending(self, compared=False):
        plan_id = getattr(self, "_plan_id", None)
        saved = plan_id is not None and self._meal_plan_service is not None \
           and hasattr(self._meal_plan_service, "spending")
        self.spending_button.setVisible(saved)
        if not saved:
            self.spending_label.setText("Save the plan to keep track of what you pay.")
            self.spending_label.setProperty("empty", True)
            self._restyle(self.spending_label)
            return
        if compared is False:
            try:
                _spending, compared = self._meal_plan_service.spending(plan_id)
            except (LookupError, sqlite3.Error):
                compared = None
        self.spending_button.setText("Change what you paid…" if compared
                                     else "Enter what you paid…")
        self.spending_label.setText(
            compared["text"] if compared
            else "Type the receipt total, or what items cost, to see how the estimate did.")
        self.spending_label.setProperty(
            "over", bool(compared) and compared["difference"] > 0.005)
        self.spending_label.setProperty("empty", not compared)
        self._restyle(self.spending_label)

    # Scan a receipt (GUI/dialogs/receipt_dialog.py): also opened from Scan Items, so it
    # works without a plan too (prices and pantry only)
    def scan_receipt(self):
        reader = getattr(self, "_receipt_reader", None)
        if reader is None or not reader.available:
            AppMessageBox.information(self, "Scan a receipt",
                                      "Reading receipts needs an image AI key, e.g. "
                                      "GEMINI_API_KEY in .env (the same one Scan Items uses).")
            return
        demo = getattr(self, "_mock_mode_active", False)
        plan = None if demo else self._current_meal_plan
        pantry = self._pantry_manager
        saved = plan is not None and self._plan_saved and self._plan_id is not None
        paid_before = None
        if saved:
            try:
                paid_before = self._meal_plan_service.spending(self._plan_id)[0].receipt_total
            except (LookupError, sqlite3.Error):
                pass

        def tick(name):
            self._bought[name] = pantry.add_bought(name) if pantry else None

        dialog = ReceiptDialog(
            reader, self._price_store, pantry,
            items=[item.name for item in plan.shopping_list] if plan else (),
            bought=self._bought if plan else (), tick=tick if plan else None,
            add_spending=(lambda paid, total, mode: self._meal_plan_service.add_receipt(
                self._plan_id, paid, total, mode)) if saved else None,
            paid_before=paid_before, parent=self)
        if not dialog.exec():
            return
        done = dialog.outcome
        if done["ticked"] and saved:
            try:     # so the ticks are still there after a restart
                self._meal_plan_service.remember_bought(self._plan_id, self._bought)
            except sqlite3.Error:
                pass
        if plan is not None:
            if done["prices"]:
                self._reprice_current_plan()       # re-shows the plan with the new prices
            else:
                self._render_current_plan()
        self.save_status_label.setText(ReceiptDialog.describe(done))

    def _enter_spending(self):
        plan = self._current_meal_plan
        if plan is None or self._plan_id is None:
            return
        dialog = SpendingDialog(self._meal_plan_service, self._plan_id, plan.shopping_list,
                                self._bought, self)
        if dialog.exec():
            self._show_spending(dialog.compared)


    @staticmethod
    def _restyle(widget):
        widget.style().unpolish(widget)
        widget.style().polish(widget)


    @staticmethod
    def _clear_layout(layout):
        while layout.count():
            item = layout.takeAt(0)
            widget = item.widget()
            if widget:
                widget.hide()          # gone now, even before Qt deletes it
                widget.deleteLater()


    def _swap_meal(self, meal_index):
        if (
            self._current_meal_plan is None
            or self._meal_swapper is None
            or self._plan_saved
        ):
            return

        updated_plan = self._meal_swapper.swap(
            self._current_meal_plan,
            meal_index,
        )
        if updated_plan is None:
            QMessageBox.information(
                self,
                "No suitable replacement",
                "No other meal fits your budget and dietary requirements.",
            )
            return

        self._current_meal_plan = updated_plan
        self._render_current_plan()


    # replaces the current plan with a new one, after asking. The old plan's recipes
    # (planned and spare) are already in the recipe library, so nothing is lost
    def start_new_plan(self):
        if self.is_busy:
            return False
        if self._current_meal_plan is not None:
            keep_note = ("Its recipes, including the spare ones for swapping, stay in "
                         "My Recipes under All recipes.")
            if self._plan_saved:
                answer = AppMessageBox.question(
                    self, "Start a new meal plan?",
                    "Your current plan is saved in your history and will be closed. "
                    + keep_note,
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.Yes,
                    labels={QMessageBox.StandardButton.Yes: "Start new plan", QMessageBox.StandardButton.No: "Keep this plan"})
                if answer != QMessageBox.StandardButton.Yes:
                    return False
                if self._plan_id is not None:
                    try:
                        self._meal_plan_service.replace_plan(self._plan_id)
                    except sqlite3.Error:
                        pass
            else:
                answer = AppMessageBox.question(
                    self, "Start a new meal plan?",
                    "Your current plan hasn't been saved. Save it to your history "
                    "before starting a new one? " + keep_note,
                    QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard
                    | QMessageBox.StandardButton.Cancel,
                    QMessageBox.StandardButton.Save,
                    labels={QMessageBox.StandardButton.Save: "Save, then start new",
                            QMessageBox.StandardButton.Discard: "Start new without saving"})
                if answer == QMessageBox.StandardButton.Cancel:
                    return False
                if answer == QMessageBox.StandardButton.Save and not self.save_current_plan():
                    return False
        self._close_plan()
        return True


    # a saved plan cooked again: a fresh copy becomes the current plan, after the open
    # plan is saved or closed (start_new_plan asks)
    def open_past_plans(self):
        if self.is_busy or self._meal_plan_service is None:
            return False
        dialog = PastPlansDialog(self._meal_plan_service, self)
        if dialog.exec() != PastPlansDialog.DialogCode.Accepted or dialog.chosen_id is None:
            return False
        if self._current_meal_plan is not None and not self.start_new_plan():
            return False
        try:
            self._meal_plan_service.reuse_plan(dialog.chosen_id)
        except (sqlite3.Error, LookupError, RuntimeError, ValueError) as error:
            QMessageBox.critical(self, "Could not use this plan", str(error))
            return False
        return self._restore_current_plan()


    def save_current_plan(self):
        if self._current_meal_plan is None:
            return False
        if self._plan_saved:
            return True
        if getattr(self, "_mock_mode_active", False):
            QMessageBox.information(self, "Demo mode", "Saving is disabled for mock plans.")
            return False
        if self._meal_plan_service is None:
            QMessageBox.critical(
                self,
                "Could not save meal plan",
                "Meal plan saving is unavailable.",
            )
            return False

        try:
            plan_id = self._meal_plan_service.save_plan(self._current_meal_plan, self._bought)
        except (OSError, RuntimeError, ValueError, sqlite3.Error) as error:
            QMessageBox.critical(
                self,
                "Could not save meal plan",
                str(error),
            )
            return False

        self._plan_saved = True
        self._plan_id = plan_id if isinstance(plan_id, int) else None
        self._show_saved_state()
        self._render_current_plan()
        return True


