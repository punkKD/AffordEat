import sqlite3

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QMessageBox, QLabel, QLineEdit, QPushButton, QScrollArea,
    QStackedWidget, QVBoxLayout, QWidget,
)

from GUI.components.recipe_badges import RecipeBadgeRow
from GUI.components.recipe_editor import RecipeEditor
from GUI.components.recipe_view import RecipeView, clear_layout
from GUI.styles.apply_theme import apply_theme
from GUI.components.text import title_case


# My Recipes, in two tabs: "Favourites & mine" (favourites and the recipes the user
# wrote) and "All recipes" (every recipe ever generated, including the spares for
# swapping, the favourites and the user's own). Search, open the full recipe, favourite it;
# "Plan from my recipes" goes to the planner, which plans from all of them without AI.
# "+ New recipe" and "✎ Edit" open the editor: editing an AI recipe saves the user's own
# copy; their own recipes ("Mine") are edited in place and can be deleted.
# check(meal) -> why plans would skip a recipe, shown before saving
class MyRecipesPage(QWidget):
    navigate = Signal(str)
    LIST_PAGE, RECIPE_PAGE, EDITOR_PAGE = 0, 1, 2

    def __init__(self, recipe_store, check=None):
        super().__init__()
        self.setObjectName("myRecipesPage")
        self._store = recipe_store
        self._favourites = []
        self._others = []
        self._own = set()
        self._show_all = False          # the All recipes tab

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
        self.new_button = QPushButton("+ New recipe")
        self.new_button.setObjectName("secondaryButton")
        self.new_button.setToolTip("Write down a recipe of your own")
        self.new_button.clicked.connect(lambda: self.open_editor(None))
        header.addWidget(self.new_button, alignment=Qt.AlignmentFlag.AlignVCenter)
        self.plan_button = QPushButton("Plan from my recipes")
        self.plan_button.setObjectName("greenButton")
        self.plan_button.setToolTip("Make a meal plan from these recipes, without the AI")
        self.plan_button.clicked.connect(lambda: self.navigate.emit("plan_meals"))
        header.addWidget(self.plan_button, alignment=Qt.AlignmentFlag.AlignVCenter)
        layout.addLayout(header)

        tabs = QHBoxLayout()
        tabs.setSpacing(8)
        self.mine_tab = QPushButton()
        self.all_tab = QPushButton()
        for button, show_all in ((self.mine_tab, False), (self.all_tab, True)):
            button.setObjectName("choiceChip")
            button.setCheckable(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda _checked, value=show_all: self._set_tab(value))
            tabs.addWidget(button)
        tabs.addStretch()
        layout.addLayout(tabs)

        self.search_input = QLineEdit()
        self.search_input.setObjectName("allergySearch")
        self.search_input.setPlaceholderText(
            "Search by name or ingredient, e.g. chicken, congee, tofu")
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
        self.recipe_view = RecipeView(recipe_store, back_text="← Back to My Recipes",
                                      editable=True)
        self.recipe_view.back_requested.connect(self._back_to_list)
        self.recipe_view.saved_changed.connect(lambda *_: self.refresh(keep_page=True))
        self.recipe_view.edit_requested.connect(self.open_editor)
        self._stack.addWidget(self.recipe_view)

        # ----- editor -----
        self.editor = RecipeEditor(recipe_store, check)
        self.editor.saved.connect(self._editor_saved)
        self.editor.cancelled.connect(self._editor_cancelled)
        self._stack.addWidget(self.editor)
        self._edit_from_view = False

        apply_theme(self)
        self.refresh()

    def refresh(self, keep_page=False):
        try:
            self._favourites = self._store.list()
            names = {recipe.name.lower() for recipe in self._favourites}
            self._others = [recipe for recipe in self._store.library()
                            if recipe.name.lower() not in names]
            self._own = self._store.own_names()
        except sqlite3.Error:
            self._favourites, self._others, self._own = [], [], set()
        if not keep_page:
            self._stack.setCurrentIndex(self.LIST_PAGE)
        self._render()

    def _back_to_list(self):
        self.refresh()

    def _set_tab(self, show_all):
        self._show_all = show_all
        self._render()

    # favourites first, then the user's own recipes that aren't favourites
    def _mine(self):
        names = {recipe.name.lower() for recipe in self._favourites}
        return self._favourites + [recipe for recipe in self._others
                                   if recipe.name.lower() in self._own
                                   and recipe.name.lower() not in names]

    def _render(self, *_):
        clear_layout(self._list)
        query = self.search_input.text().strip().lower()
        mine = self._mine()
        everything = sorted(self._favourites + self._others, key=lambda r: r.name.lower())
        total = len(everything)
        self.mine_tab.setText(f"♥  Favourites && mine ({len(mine)})")
        self.all_tab.setText(f"All recipes ({total})")
        self.mine_tab.setChecked(not self._show_all)
        self.all_tab.setChecked(self._show_all)
        self.count_label.setText(
            f"{total} recipe{'s' if total != 1 else ''} in all. Plan from them any time, "
            "even without the AI.")
        self.plan_button.setEnabled(bool(total))

        recipes = everything if self._show_all else mine
        shown = [recipe for recipe in recipes if self._matches(recipe, query)]
        favourites = {recipe.name.lower() for recipe in self._favourites}
        if not recipes:
            self._list.addWidget(self._empty(
                "No recipes yet. Every recipe from your meal plans will appear here."
                if self._show_all else
                "No favourites yet. Tap ♡ Favourite on a recipe you like, or write your "
                "own with + New recipe."))
        elif not shown:
            self._list.addWidget(self._empty(f"No recipe matches “{query}”."))
        for recipe in shown:
            self._list.addWidget(self._recipe_card(recipe,
                                                   recipe.name.lower() in favourites))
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

    def _recipe_card(self, recipe, favourite):
        card = QFrame()
        card.setObjectName("dashboardCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(10)
        own = recipe.name.lower() in self._own
        title = QHBoxLayout()
        name = QLabel(title_case(recipe.name))
        name.setObjectName("mealTitle")
        name.setWordWrap(True)
        title.addWidget(name, 1)
        if own:
            mine = QLabel("Mine")
            mine.setObjectName("mineTag")
            mine.setToolTip("A recipe you wrote or edited")
            title.addWidget(mine, alignment=Qt.AlignmentFlag.AlignTop)
        layout.addLayout(title)
        layout.addWidget(RecipeBadgeRow(recipe))
        preview = QLabel(", ".join(title_case(n) for n in recipe.ingredient_names()))
        preview.setObjectName("mealIngredientPreview")
        preview.setWordWrap(True)
        layout.addWidget(preview)

        actions = QHBoxLayout()
        if favourite:
            remove = QPushButton("♥  Favourite")
            remove.setObjectName("saveRecipeButton")
            remove.setCheckable(True)
            remove.setChecked(True)
            remove.setToolTip("Remove from favourites (the recipe stays in your list)")
            remove.clicked.connect(lambda _checked=False, r=recipe: self._remove(r))
            actions.addWidget(remove)
        else:
            save = QPushButton("♡  Favourite")
            save.setToolTip("Add to favourites: shown at the top")
            save.setObjectName("saveRecipeButton")
            save.clicked.connect(lambda _checked=False, r=recipe: self._save(r))
            actions.addWidget(save)
        actions.addStretch()
        if own:
            delete = QPushButton("Delete")
            delete.setObjectName("removeButton")
            delete.clicked.connect(lambda _checked=False, r=recipe: self._delete_own(r))
            actions.addWidget(delete)
        edit = QPushButton("✎  Edit")
        edit.setObjectName("secondaryButton")
        edit.setToolTip("Edit your recipe" if own else
                        "Make your own version (the original stays as it was)")
        edit.clicked.connect(lambda _checked=False, r=recipe: self.open_editor(r))
        actions.addWidget(edit)
        view = QPushButton("View recipe")
        view.setObjectName("secondaryButton")
        view.clicked.connect(lambda _checked=False, r=recipe: self.open_recipe(r))
        actions.addWidget(view)
        layout.addLayout(actions)
        return card

    def open_recipe(self, recipe):
        self.recipe_view.show_meal(recipe)
        self._stack.setCurrentIndex(self.RECIPE_PAGE)

    # ---------- editor ----------

    def open_editor(self, recipe=None):
        self._edit_from_view = self._stack.currentIndex() == self.RECIPE_PAGE
        own = recipe is not None and recipe.name.lower() in self._own
        self.editor.edit(recipe, own=own)
        self._stack.setCurrentIndex(self.EDITOR_PAGE)

    def _editor_cancelled(self):
        if self._edit_from_view:
            self._stack.setCurrentIndex(self.RECIPE_PAGE)
        else:
            self.refresh()

    def _editor_saved(self, name):
        self.refresh(keep_page=True)
        recipe = next((r for r in self._favourites + self._others
                       if r.name.lower() == name.lower()), None)
        if recipe is None:
            self._stack.setCurrentIndex(self.LIST_PAGE)
        else:
            self.open_recipe(recipe)

    def _delete_own(self, recipe):
        answer = QMessageBox.question(
            self, "Delete recipe",
            f"Delete “{title_case(recipe.name)}” for good? Meal plans that used it keep "
            "their copy.")
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self._store.delete_own(recipe.name)
        except sqlite3.Error:
            pass
        self.refresh()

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
