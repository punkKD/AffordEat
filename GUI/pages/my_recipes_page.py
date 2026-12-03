import sqlite3
from datetime import datetime

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox, QFrame, QHBoxLayout, QMessageBox, QLabel, QLineEdit, QPushButton, QScrollArea,
    QStackedWidget, QVBoxLayout, QWidget,
)

from GUI.components.flow_layout import FlowLayout
from GUI.components.recipe_badges import RecipeBadgeRow
from GUI.components.recipe_editor import RecipeEditor
from GUI.components.recipe_view import RecipeView, clear_layout
from GUI.styles.apply_theme import apply_theme
from Recipes.recipe_facts import work_out_facts

# filter menus: (label, test on the recipe's facts); the first is "any"
DIFFICULTY_FILTERS = [("Any difficulty", None), ("Easy only", lambda f: f["level"] <= 1),
                      ("Easy or medium", lambda f: f["level"] <= 2)]
TIME_FILTERS = [("Any time", None), ("15 min or less", lambda f: f["minutes"] <= 15),
                ("30 min or less", lambda f: f["minutes"] <= 30),
                ("1 hour or less", lambda f: f["minutes"] <= 60)]
SPICE_FILTERS = [("Any spice", None), ("Not spicy", lambda f: f["spice"] == 0),
                 ("Mild or less", lambda f: f["spice"] <= 1),
                 ("Medium or less", lambda f: f["spice"] <= 2)]
SORTS = [("Sort: A–Z", lambda f: f["name"]),
         ("Cheapest first", lambda f: (f["cost"], f["name"])),
         ("Quickest first", lambda f: (f["minutes"], f["name"])),
         ("Most from my pantry", lambda f: (-f["pantry"], f["cost"], f["name"]))]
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

    def __init__(self, recipe_store, check=None, pantry_manager=None, price_store=None,
                 importer=None):
        super().__init__()
        self.setObjectName("myRecipesPage")
        self._store = recipe_store
        self._check = check              # why plans would skip a recipe (diet, kitchen)
        self._pantry = pantry_manager    # for "Uses my pantry"
        self._prices = price_store       # the user's own prices, for the cost
        self._importer = importer        # websites and pasted text (RecipeImporter)
        self._facts = {}                 # recipe name -> cost, time, pantry matches, ...
        self._fits = {}                  # recipe name -> fits diet and kitchen (cached)
        self._favourites = []
        self._others = []
        self._own = set()
        self._show_all = False          # the All recipes tab
        self._show_archived = False     # the Archived tab (deleted own recipes)
        self._archived = []             # [(meal, archived_at), ...]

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
        self.import_button = QPushButton("Import")
        self.import_button.setObjectName("secondaryButton")
        self.import_button.setToolTip("From a recipe website, or text you copied")
        self.import_button.clicked.connect(self.open_import)
        self.import_button.setVisible(importer is not None)
        header.addWidget(self.import_button, alignment=Qt.AlignmentFlag.AlignVCenter)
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
        self.archived_tab = QPushButton()
        self.archived_tab.setObjectName("choiceChip")
        self.archived_tab.setCheckable(True)
        self.archived_tab.setCursor(Qt.CursorShape.PointingHandCursor)
        self.archived_tab.setToolTip("Recipes of yours you deleted: restore them, or delete "
                                     "them for good")
        self.archived_tab.clicked.connect(lambda _checked: self._set_tab(None))
        tabs.addWidget(self.archived_tab)
        tabs.addStretch()
        layout.addLayout(tabs)

        self.search_input = QLineEdit()
        self.search_input.setObjectName("allergySearch")
        self.search_input.setPlaceholderText(
            "Search by name or ingredient, e.g. chicken, congee, tofu")
        self.search_input.setClearButtonEnabled(True)
        self.search_input.textChanged.connect(self._render)
        layout.addWidget(self.search_input)

        filters = FlowLayout(spacing=8)      # wraps onto a second line when narrow
        self.difficulty_filter = self._menu(DIFFICULTY_FILTERS)
        self.time_filter = self._menu(TIME_FILTERS)
        self.spice_filter = self._menu(SPICE_FILTERS)
        self.sort_menu = self._menu(SORTS)
        for menu in (self.difficulty_filter, self.time_filter, self.spice_filter,
                     self.sort_menu):
            filters.addWidget(menu)
        self.prep_chip = self._toggle("No advance prep",
                                      "Hide recipes that need marinating or soaking first")
        self.fits_chip = self._toggle("Fits my diet && kitchen",
                                      "Only recipes your meal plans can use")
        self.pantry_chip = self._toggle("Uses my pantry",
                                        "Only recipes with something already in My Pantry")
        self.fits_chip.setVisible(check is not None)
        self.pantry_chip.setVisible(pantry_manager is not None)
        for chip in (self.prep_chip, self.fits_chip, self.pantry_chip):
            filters.addWidget(chip)
        layout.addLayout(filters)
        status = QHBoxLayout()
        self.filter_status = QLabel()
        self.filter_status.setObjectName("questionDescription")
        status.addWidget(self.filter_status)
        self.clear_filters_button = QPushButton("Clear filters")
        self.clear_filters_button.setObjectName("linkButton")
        self.clear_filters_button.clicked.connect(self.clear_filters)
        status.addWidget(self.clear_filters_button)
        status.addStretch()
        layout.addLayout(status)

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
        self.recipe_view.rating_changed.connect(lambda *_: self.refresh(keep_page=True))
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
            self._ratings = self._store.ratings()
            self._archived = self._store.archived()
        except sqlite3.Error:
            self._favourites, self._others, self._own = [], [], set()
            self._ratings = {}
            self._archived = []
        if not self._archived:
            self._show_archived = False
        self._facts = self._work_out_facts(self._favourites + self._others)
        self._fits = {}
        if not keep_page:
            self._stack.setCurrentIndex(self.LIST_PAGE)
        self._render()

    def _back_to_list(self):
        self.refresh()

    # ---------- filters ----------

    def _menu(self, options):
        menu = QComboBox()
        menu.addItems([label for label, _test in options])
        menu.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
        menu.currentIndexChanged.connect(self._render)
        return menu

    def _toggle(self, text, tip):
        chip = QPushButton(text)
        chip.setObjectName("choiceChip")
        chip.setCheckable(True)
        chip.setCursor(Qt.CursorShape.PointingHandCursor)
        chip.setToolTip(tip)
        chip.toggled.connect(self._render)
        return chip

    def clear_filters(self):
        for menu in (self.difficulty_filter, self.time_filter, self.spice_filter,
                     self.sort_menu):
            menu.blockSignals(True)
            menu.setCurrentIndex(0)
            menu.blockSignals(False)
        for chip in (self.prep_chip, self.fits_chip, self.pantry_chip):
            chip.blockSignals(True)
            chip.setChecked(False)
            chip.blockSignals(False)
        self._render()

    def _filtering(self):
        return any(menu.currentIndex() for menu in (self.difficulty_filter, self.time_filter,
                                                    self.spice_filter)) \
            or any(chip.isChecked() for chip in (self.prep_chip, self.fits_chip,
                                                 self.pantry_chip))

    # what the filters and sorting need, worked out once per refresh
    def _work_out_facts(self, recipes):
        pantry = []
        if self._pantry is not None:
            try:
                pantry = self._pantry.get_ingredient_names()
            except (sqlite3.Error, OSError):
                pantry = []
        return work_out_facts(recipes, pantry, self._prices)

    def _fits_me(self, recipe):
        key = recipe.name.lower()
        if key not in self._fits:
            try:
                self._fits[key] = not self._check(recipe)
            except (sqlite3.Error, RuntimeError, ValueError):
                self._fits[key] = True
        return self._fits[key]

    def _passes(self, recipe):
        facts = self._facts.get(recipe.name.lower())
        if facts is None:
            return True
        for menu, options in ((self.difficulty_filter, DIFFICULTY_FILTERS),
                              (self.time_filter, TIME_FILTERS),
                              (self.spice_filter, SPICE_FILTERS)):
            test = options[menu.currentIndex()][1]
            if test is not None and not test(facts):
                return False
        if self.prep_chip.isChecked() and facts["prep"] > 0:
            return False
        if self.pantry_chip.isChecked() and not facts["pantry"]:
            return False
        if self.fits_chip.isChecked() and self._check is not None \
                and not self._fits_me(recipe):
            return False
        return True

    def _sorted(self, recipes):
        key = SORTS[self.sort_menu.currentIndex()][1]
        empty = {"name": "", "cost": 0, "minutes": 0, "pantry": 0}
        return sorted(recipes, key=lambda r: key(self._facts.get(r.name.lower(), empty)))

    # show_all: True for All recipes, False for Favourites & mine, None for Archived
    def _set_tab(self, show_all):
        self._show_archived = show_all is None
        self._show_all = bool(show_all)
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
        self.mine_tab.setChecked(not self._show_all and not self._show_archived)
        self.all_tab.setChecked(self._show_all and not self._show_archived)
        self.archived_tab.setText(f"Archived ({len(self._archived)})")
        self.archived_tab.setVisible(bool(self._archived))
        self.archived_tab.setChecked(self._show_archived)
        self.count_label.setText(
            f"{total} recipe{'s' if total != 1 else ''} in all. Plan from them any time, "
            "even without the AI.")
        self.plan_button.setEnabled(bool(total))

        for widget in (self.difficulty_filter, self.time_filter, self.spice_filter,
                       self.sort_menu, self.prep_chip):
            widget.setVisible(not self._show_archived)
        self.fits_chip.setVisible(not self._show_archived and self._check is not None)
        self.pantry_chip.setVisible(not self._show_archived and self._pantry is not None)
        if self._show_archived:
            self.clear_filters_button.hide()
            self._render_archived(query)
            return
        recipes = everything if self._show_all else mine
        shown = [recipe for recipe in recipes
                 if self._matches(recipe, query) and self._passes(recipe)]
        if self.sort_menu.currentIndex():
            shown = self._sorted(shown)
        filtering = self._filtering()
        self.clear_filters_button.setVisible(filtering or bool(self.sort_menu.currentIndex()))
        self.filter_status.setText(f"Showing {len(shown)} of {len(recipes)}"
                                   if filtering or query else "")
        favourites = {recipe.name.lower() for recipe in self._favourites}
        if not recipes:
            self._list.addWidget(self._empty(
                "No recipes yet. Every recipe from your meal plans will appear here."
                if self._show_all else
                "No favourites yet. Tap ♡ Favourite on a recipe you like, or write your "
                "own with + New recipe."))
        elif not shown:
            self._list.addWidget(self._empty(
                f"No recipe matches “{query}”." if query and not filtering else
                "No recipe matches these filters. Try Clear filters."))
        for recipe in shown:
            self._list.addWidget(self._recipe_card(recipe,
                                                   recipe.name.lower() in favourites))
        self._list.addStretch()

    # deleted own recipes: Restore or Delete forever (filters don't apply here)
    def _render_archived(self, query):
        self.filter_status.setText("")
        self._list.addWidget(self._empty(
            "Recipes you deleted wait here. Plans don't use them. Restore one to bring it "
            "back with its notes and rating."))
        for meal, archived_at in self._archived:
            if self._matches(meal, query):
                self._list.addWidget(self._archived_card(meal, archived_at))
        self._list.addStretch()

    def _archived_card(self, recipe, archived_at):
        card = QFrame()
        card.setObjectName("dashboardCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(8)
        name = QLabel(title_case(recipe.name))
        name.setObjectName("mealTitle")
        name.setWordWrap(True)
        layout.addWidget(name)
        when = archived_at[:10]
        try:
            when = datetime.fromisoformat(archived_at).strftime("%d %b %Y").lstrip("0")
        except ValueError:
            pass
        info = QLabel(f"Deleted {when}  ·  "
                      + ", ".join(title_case(n) for n in recipe.ingredient_names()))
        info.setObjectName("mealIngredientPreview")
        info.setWordWrap(True)
        layout.addWidget(info)
        actions = QHBoxLayout()
        actions.addStretch()
        forever = QPushButton("Delete forever")
        forever.setObjectName("removeButton")
        forever.clicked.connect(lambda _checked=False, r=recipe: self._delete_forever(r))
        actions.addWidget(forever)
        restore = QPushButton("Restore")
        restore.setObjectName("greenButton")
        restore.clicked.connect(lambda _checked=False, r=recipe: self._restore(r))
        actions.addWidget(restore)
        layout.addLayout(actions)
        return card

    def _restore(self, recipe):
        try:
            self._store.restore(recipe.name)
        except sqlite3.Error:
            pass
        self.refresh()

    def _delete_forever(self, recipe):
        answer = QMessageBox.question(
            self, "Delete forever",
            f"Delete “{title_case(recipe.name)}” for good? This can't be undone. Meal plans "
            "that used it keep their copy.")
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self._store.delete_forever(recipe.name)
        except sqlite3.Error:
            pass
        self.refresh()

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
        rating = self._ratings.get(recipe.name.lower(), 0)
        if rating:
            rated = QLabel("👍 Liked" if rating > 0 else "👎 Not for me")
            rated.setObjectName("likedTag" if rating > 0 else "dislikedTag")
            rated.setToolTip("Plans pick it more often" if rating > 0 else "Plans pick it last")
            title.addWidget(rated, alignment=Qt.AlignmentFlag.AlignTop)
        layout.addLayout(title)
        layout.addWidget(RecipeBadgeRow(recipe))
        preview = QLabel(", ".join(title_case(n) for n in recipe.ingredient_names()))
        preview.setObjectName("mealIngredientPreview")
        preview.setWordWrap(True)
        layout.addWidget(preview)
        facts = self._facts.get(recipe.name.lower())
        if facts is not None:
            parts = [f"About ${facts['cost']:.2f} to buy"]
            if facts["pantry"]:
                parts.append(f"{facts['pantry']} ingredient"
                             f"{'s' if facts['pantry'] != 1 else ''} already in your pantry")
            meta = QLabel("  ·  ".join(parts))
            meta.setObjectName("recipeMeta")
            meta.setToolTip("Pack prices of what you still need to buy, using your own "
                            "prices where you corrected them")
            layout.addWidget(meta)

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

    def open_import(self):
        from GUI.dialogs.import_recipe_dialog import ImportRecipeDialog
        dialog = ImportRecipeDialog(self._importer, self)
        if not dialog.exec() or dialog.draft is None:
            return
        self._edit_from_view = False
        self.editor.edit_import(dialog.draft, self._importer)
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

    # moves it to Archived, where it can be restored or deleted for good
    def _delete_own(self, recipe):
        answer = QMessageBox.question(
            self, "Delete recipe",
            f"Delete “{title_case(recipe.name)}”? It moves to Archived, so you can restore "
            "it any time.")
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self._store.archive_own(recipe.name)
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
