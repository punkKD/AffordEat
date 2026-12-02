import sqlite3

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QButtonGroup, QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton, QScrollArea,
    QStackedWidget, QVBoxLayout, QWidget,
)

from GUI.components.recipe_badges import RecipeBadgeRow
from GUI.components.recipe_view import RecipeView, clear_layout
from GUI.styles.apply_theme import apply_theme


# My Recipes: the recipes the user saved, or every recipe ever generated (All recipes,
# including the spares for swapping). Search, open the full recipe, save or remove it;
# "Plan from my recipes" goes to the planner, which plans from the saved ones without AI
class MyRecipesPage(QWidget):
    navigate = Signal(str)
    LIST_PAGE, RECIPE_PAGE = 0, 1

    def __init__(self, recipe_store):
        super().__init__()
        self.setObjectName("myRecipesPage")
        self._store = recipe_store
        self._recipes = []
        self._show_all = False      # All recipes instead of Saved

        self._stack = QStackedWidget()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(32, 28, 32, 28)
        outer.addWidget(self._stack)

        # ----- list -----
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)
        header = QHBoxLayout()
        heading = QVBoxLayout()
        title = QLabel("My Recipes")
        title.setObjectName("pageTitle")
        heading.addWidget(title)
        self.count_label = QLabel()
        self.count_label.setObjectName("subtitle")
        heading.addWidget(self.count_label)
        header.addLayout(heading)
        header.addStretch()
        self.plan_button = QPushButton("Plan from my recipes")
        self.plan_button.setObjectName("greenButton")
        self.plan_button.setToolTip("Make a meal plan from these recipes, without the AI")
        self.plan_button.clicked.connect(lambda: self.navigate.emit("plan_meals"))
        header.addWidget(self.plan_button, alignment=Qt.AlignmentFlag.AlignTop)
        layout.addLayout(header)

        tabs = QHBoxLayout()
        tabs.setSpacing(8)
        self.saved_tab = QPushButton("♥  Saved")
        self.all_tab = QPushButton("All recipes")
        group = QButtonGroup(self)
        for button, show_all in ((self.saved_tab, False), (self.all_tab, True)):
            button.setObjectName("choiceChip")
            button.setCheckable(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda _checked, value=show_all: self._set_view(value))
            group.addButton(button)
            tabs.addWidget(button)
        self.saved_tab.setChecked(True)
        tabs.addStretch()
        layout.addLayout(tabs)

        self.search_input = QLineEdit()
        self.search_input.setObjectName("allergySearch")
        self.search_input.setPlaceholderText("Search your recipes, e.g. chicken, curry, tofu")
        self.search_input.setClearButtonEnabled(True)
        self.search_input.textChanged.connect(self._render)
        layout.addWidget(self.search_input)

        scroll = QScrollArea()
        scroll.setObjectName("recipeScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        content = QWidget()
        content.setObjectName("recipeContent")
        self._list = QVBoxLayout(content)
        self._list.setContentsMargins(0, 0, 8, 8)
        self._list.setSpacing(12)
        scroll.setWidget(content)
        layout.addWidget(scroll, 1)
        self._stack.addWidget(page)

        # ----- one recipe -----
        self.recipe_view = RecipeView(recipe_store, back_text="← Back to My Recipes")
        self.recipe_view.back_requested.connect(self._back_to_list)
        self.recipe_view.saved_changed.connect(lambda *_: self.refresh(keep_page=True))
        self._stack.addWidget(self.recipe_view)

        apply_theme(self)
        self.refresh()

    def refresh(self, keep_page=False):
        try:
            self._recipes = self._store.library() if self._show_all else self._store.list()
            saved, total = self._store.count(), self._store.library_count()
        except sqlite3.Error:
            self._recipes, saved, total = [], 0, 0
        self._saved_count = saved
        self.saved_tab.setText(f"♥  Saved ({saved})")
        self.all_tab.setText(f"All recipes ({total})")
        if not keep_page:
            self._stack.setCurrentIndex(self.LIST_PAGE)
        self._render()

    def _set_view(self, show_all):
        self._show_all = show_all
        self.all_tab.setChecked(show_all)
        self.saved_tab.setChecked(not show_all)
        self.refresh()

    def _back_to_list(self):
        self.refresh()

    def _render(self, *_):
        clear_layout(self._list)
        query = self.search_input.text().strip().lower()
        shown = [recipe for recipe in self._recipes if self._matches(recipe, query)]
        total = len(self._recipes)
        self.count_label.setText(
            "Every recipe from your meal plans, including the spares for swapping."
            if self._show_all else
            "Recipes you saved. Plan from them any time, even without the AI.")
        self.plan_button.setEnabled(bool(self._saved_count))

        if not total:
            self._list.addWidget(self._empty(
                "No recipes yet. Every recipe from your meal plans will appear here."
                if self._show_all else
                "No saved recipes yet. Open a meal plan and tap ♡ Save on the meals you "
                "like, or save one from All recipes."))
        elif not shown:
            self._list.addWidget(self._empty(f"No saved recipe matches “{query}”."))
        for recipe in shown:
            self._list.addWidget(self._recipe_card(recipe))
        self._list.addStretch()

    @staticmethod
    def _matches(recipe, query):
        if not query:
            return True
        text = " ".join([recipe.name] + recipe.ingredient_names() + recipe.techniques).lower()
        return all(word in text for word in query.split())

    @staticmethod
    def _empty(text):
        label = QLabel(text)
        label.setObjectName("emptyState")
        label.setWordWrap(True)
        return label

    def _recipe_card(self, recipe):
        card = QFrame()
        card.setObjectName("dashboardCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(10)
        name = QLabel(recipe.name.title())
        name.setObjectName("mealTitle")
        name.setWordWrap(True)
        layout.addWidget(name)
        layout.addWidget(RecipeBadgeRow(recipe))
        preview = QLabel(", ".join(n.title() for n in recipe.ingredient_names()))
        preview.setObjectName("mealIngredientPreview")
        preview.setWordWrap(True)
        layout.addWidget(preview)

        actions = QHBoxLayout()
        if self._is_saved(recipe):
            remove = QPushButton("Remove from saved" if self._show_all else "Remove")
            remove.setObjectName("removeButton")
            remove.clicked.connect(lambda _checked=False, r=recipe: self._remove(r))
            actions.addWidget(remove)
        else:
            save = QPushButton("♡  Save")
            save.setObjectName("saveRecipeButton")
            save.clicked.connect(lambda _checked=False, r=recipe: self._save(r))
            actions.addWidget(save)
        actions.addStretch()
        view = QPushButton("View recipe")
        view.setObjectName("secondaryButton")
        view.clicked.connect(lambda _checked=False, r=recipe: self.open_recipe(r))
        actions.addWidget(view)
        layout.addLayout(actions)
        return card

    def open_recipe(self, recipe):
        self.recipe_view.show_meal(recipe)
        self._stack.setCurrentIndex(self.RECIPE_PAGE)

    def _is_saved(self, recipe):
        if not self._show_all:
            return True
        try:
            return self._store.is_saved(recipe.name)
        except sqlite3.Error:
            return False

    def _save(self, recipe):
        try:
            self._store.save(recipe)
        except sqlite3.Error:
            pass
        self.refresh()

    def _remove(self, recipe):
        try:
            self._store.delete(recipe.name)
        except sqlite3.Error:
            pass
        self.refresh()
