import html
import sqlite3

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget,
)

from GUI.components.flow_layout import FlowLayout
from GUI.components.recipe_badges import RecipeBadgeRow, icon_pixmap
from Meals.family_meals import FAMILY_DISHES
from Meals import cooking_difficulty, nutrition
from Meals.servings import MAX_SERVINGS, MIN_SERVINGS, scale_factor, scaled_amount
from GUI.components.text import title_case


# kcal, protein, carbs and fat as four tiles (the recipe view and the plan's totals)
def nutrition_tiles(kcal, protein, carbs, fat) -> QHBoxLayout:
    row = QHBoxLayout()
    row.setSpacing(10)
    for value, name in ((f"{round(kcal / 10) * 10:,.0f}", "kcal"), (f"{protein:.0f} g", "protein"),
                        (f"{carbs:.0f} g", "carbs"), (f"{fat:.0f} g", "fat")):
        tile = QFrame()
        tile.setObjectName("nutritionTile")
        tile_layout = QVBoxLayout(tile)
        tile_layout.setContentsMargins(12, 8, 12, 8)
        tile_layout.setSpacing(0)
        number = QLabel(value)
        number.setObjectName("nutritionValue")
        label = QLabel(name)
        label.setObjectName("nutritionName")
        tile_layout.addWidget(number)
        tile_layout.addWidget(label)
        row.addWidget(tile, 1)
    return row


def clear_layout(layout):
    while layout.count():
        item = layout.takeAt(0)
        widget = item.widget()
        if widget is not None:
            widget.hide()
            widget.setParent(None)
            widget.deleteLater()
        elif item.layout() is not None:
            clear_layout(item.layout())


# one step of the method. Clicking it ticks it off, so the user can keep their place
# while cooking (a simple "cooking mode")
class StepRow(QFrame):
    toggled = Signal(bool)

    def __init__(self, number, text):
        super().__init__()
        self.setObjectName("stepRow")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Click to tick this step off")
        self.done = False
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 10, 14, 10)
        layout.setSpacing(12)
        self.number = QLabel(str(number))
        self.number.setObjectName("stepNumber")
        self.number.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.number.setFixedSize(30, 30)
        layout.addWidget(self.number, alignment=Qt.AlignmentFlag.AlignTop)
        self._number_text = str(number)
        self.text = QLabel(text)
        self.text.setObjectName("stepText")
        self.text.setWordWrap(True)
        layout.addWidget(self.text, 1)

    def mousePressEvent(self, event):
        self.set_done(not self.done)
        super().mousePressEvent(event)

    def set_done(self, done):
        self.done = done
        self.number.setText("✓" if done else self._number_text)
        for widget in (self, self.number, self.text):
            widget.setProperty("done", done)
            widget.style().unpolish(widget)
            widget.style().polish(widget)
        self.toggled.emit(done)


# a full recipe shown inside the page (not a popup): badges, why it is that difficulty,
# advance prep, ingredients with amounts, equipment and the method.
# Used by the meal plan results and by My Recipes
class RecipeView(QWidget):
    back_requested = Signal()
    saved_changed = Signal(str, bool)     # recipe name, saved now?
    rating_changed = Signal(str, int)     # recipe name, 1 liked / -1 not for me / 0
    edit_requested = Signal(object)       # the meal; only when editable

    def __init__(self, recipe_store=None, back_text="← Back to meal plan", editable=False):
        super().__init__()
        self.setObjectName("recipeView")
        self._store = recipe_store
        self._meal = None
        self._steps = []
        self._servings = 1          # what the user is cooking for; amounts scale to it

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(12)

        top = QHBoxLayout()
        self.back_button = QPushButton(back_text)
        self.back_button.setObjectName("linkButton")
        self.back_button.clicked.connect(self.back_requested.emit)
        top.addWidget(self.back_button)
        top.addStretch()
        self.edit_button = QPushButton("✎  Edit")
        self.edit_button.setObjectName("secondaryButton")
        self.edit_button.setToolTip("Change this recipe (other people's recipes are copied "
                                    "first, so the original stays as it was)")
        self.edit_button.clicked.connect(lambda: self.edit_requested.emit(self._meal))
        self.edit_button.setVisible(editable)
        top.addWidget(self.edit_button)
        # cooked it? a thumbs up makes plans pick it more often, a thumbs down last
        self.like_button = self._rate_button("👍", "Liked it: meal plans pick it more often", 1)
        top.addWidget(self.like_button)
        self.dislike_button = self._rate_button(
            "👎", "Not for me: meal plans pick it last, and the AI avoids meals like it", -1)
        top.addWidget(self.dislike_button)
        self.save_button = QPushButton()
        self.save_button.setObjectName("saveRecipeButton")
        self.save_button.setCheckable(True)
        self.save_button.clicked.connect(self._toggle_saved)
        top.addWidget(self.save_button)
        outer.addLayout(top)

        scroll = QScrollArea()
        scroll.setObjectName("recipeScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll = scroll
        content = QWidget()
        content.setObjectName("recipeContent")
        scroll.setWidget(content)
        self._layout = QVBoxLayout(content)
        self._layout.setContentsMargins(0, 0, 8, 12)
        self._layout.setSpacing(14)
        outer.addWidget(scroll, 1)

    @property
    def meal(self):
        return self._meal

    def show_meal(self, meal):
        self._meal = meal
        self._steps = []
        self._servings = self._remembered_servings(meal)
        clear_layout(self._layout)
        layout = self._layout

        sheet = QFrame()
        sheet.setObjectName("recipeSheet")
        sheet_layout = QVBoxLayout(sheet)
        sheet_layout.setContentsMargins(24, 22, 24, 22)
        sheet_layout.setSpacing(12)
        title = QLabel(title_case(meal.name))
        title.setObjectName("recipeTitle")
        title.setWordWrap(True)
        sheet_layout.addWidget(title)
        self.summary_label = QLabel()
        self.summary_label.setObjectName("subtitle")
        sheet_layout.addWidget(self.summary_label)
        sheet_layout.addWidget(RecipeBadgeRow(meal, icon_size=22))

        if meal.has_recipe:
            level, reasons = meal.difficulty_rating()
            why = QLabel(f"<b>{cooking_difficulty.LEVEL_NAMES[level]} for a beginner.</b> "
                         + html.escape(" ".join(reasons[:2]
                                                or [cooking_difficulty.LEVEL_DESCRIPTIONS[level]])))
            why.setObjectName("difficultyNote")
            why.setWordWrap(True)
            why.setTextFormat(Qt.TextFormat.RichText)
            sheet_layout.addWidget(why)
        layout.addWidget(sheet)

        if meal.advance_prep_minutes >= 180:
            layout.addWidget(self._prep_banner(meal))
        notes = self._notes(meal)
        if notes:
            layout.addWidget(self._notes_card(notes))
        if meal.is_spread:
            layout.addWidget(self._spread_card(meal))

        layout.addWidget(self._ingredients_card(meal))
        found = nutrition.estimate(meal)
        if found is not None:
            layout.addWidget(self._nutrition_card(found))
        if meal.equipment:
            layout.addWidget(self._equipment_card(meal))
        layout.addWidget(self._method_card(meal))
        layout.addStretch()
        self._update_save_button()
        self._update_rating()
        self._scroll.verticalScrollBar().setValue(0)

    # ---------- sections ----------

    def _notes(self, meal):
        if self._store is None:
            return ""
        try:
            return self._store.notes_for(meal.name)
        except sqlite3.Error:
            return ""

    def _notes_card(self, notes):
        card, card_layout = self._section("Your notes")
        text = QLabel(notes)
        text.setObjectName("notesText")
        text.setWordWrap(True)
        text.setTextFormat(Qt.TextFormat.PlainText)
        text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        card_layout.addWidget(text)
        return card

    # a family-style spread: what goes on the table, cooked together
    def _spread_card(self, meal):
        card, card_layout = self._section("On the table")
        rows = ["Plain rice"] + [
            f"{html.escape(title_case(dish['name']))}"
            + (f" <span style='color:#6B7280'>· {html.escape(FAMILY_DISHES[dish['kind']][0])}</span>"
               if dish.get("kind") in FAMILY_DISHES else "")
            + (f" <span style='color:#B45309'>· not for "
               f"{html.escape(', '.join(dish['not_for']))}</span>" if dish.get("not_for") else "")
            for dish in meal.dishes]
        text = QLabel("<br>".join(f"• {row}" for row in rows))
        text.setTextFormat(Qt.TextFormat.RichText)
        text.setWordWrap(True)
        card_layout.addWidget(text)
        hint = QLabel(f"A family-style spread for {meal.servings}. It's cooked together: each "
                      "step says which dish it's for.")
        hint.setObjectName("questionDescription")
        hint.setWordWrap(True)
        card_layout.addWidget(hint)
        return card

    @staticmethod
    def _section(title):
        card = QFrame()
        card.setObjectName("dashboardCard")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(22, 18, 22, 18)
        card_layout.setSpacing(10)
        heading = QLabel(title)
        heading.setObjectName("sectionTitle")
        card_layout.addWidget(heading)
        return card, card_layout

    @staticmethod
    def _prep_banner(meal):
        banner = QFrame()
        banner.setObjectName("prepBanner")
        row = QHBoxLayout(banner)
        row.setContentsMargins(16, 12, 16, 12)
        row.setSpacing(12)
        icon = QLabel()
        icon.setPixmap(icon_pixmap("prep", 28))
        row.addWidget(icon, alignment=Qt.AlignmentFlag.AlignTop)
        hours = meal.advance_prep_minutes / 60
        when = "the night before" if meal.advance_prep_minutes >= 480 else f"{hours:g} hours ahead"
        text = QLabel(f"<b>Start {when}.</b> "
                      + html.escape(meal.advance_prep_note or "This recipe needs advance prep."))
        text.setObjectName("prepText")
        text.setWordWrap(True)
        text.setTextFormat(Qt.TextFormat.RichText)
        row.addWidget(text, 1)
        return banner

    def _ingredients_card(self, meal):
        card, layout = self._section("Ingredients")
        heading = layout.itemAt(0).widget()
        layout.removeWidget(heading)
        top = QHBoxLayout()
        top.addWidget(heading)
        top.addStretch()
        top.addWidget(self._servings_stepper())
        layout.insertLayout(0, top)
        self.servings_note = QLabel()
        self.servings_note.setObjectName("servingsNote")
        self.servings_note.setWordWrap(True)
        layout.addWidget(self.servings_note)
        if meal.agar_agar_ingredients():
            hint = QLabel("Amounts tagged Agar-agar don't need measuring: "
                          "just eyeball them to your taste.")
            hint.setObjectName("questionDescription")
            hint.setWordWrap(True)
            layout.addWidget(hint)
        self._amount_labels = []
        for item in meal.ingredients:
            row = QHBoxLayout()
            row.setSpacing(12)
            amount = QLabel()
            amount.setObjectName("ingredientAmount")
            amount.setFixedWidth(84)
            self._amount_labels.append((item, amount))
            row.addWidget(amount)
            name = QLabel(html.escape(title_case(self._value(item, "name")))
                          + (f"<br><span style='color:#7C6F57'>"
                             f"{html.escape(self._value(item, 'product'))}</span>"
                             if self._value(item, "product") else ""))
            name.setTextFormat(Qt.TextFormat.RichText)
            name.setWordWrap(True)
            row.addWidget(name, 1)
            if self._value(item, "agar_agar"):
                agar = QLabel("Agar-agar")
                agar.setObjectName("agarAgarTag")
                agar.setToolTip("No need to measure exactly: eyeball it to your taste.")
                row.addWidget(agar, alignment=Qt.AlignmentFlag.AlignTop)
            if self._value(item, "already_at_home"):
                home = QLabel("At home")
                home.setObjectName("atHomeTag")
                row.addWidget(home, alignment=Qt.AlignmentFlag.AlignTop)
            layout.addLayout(row)
        self._show_servings()
        return card

    # ---------- servings ----------

    def _servings_stepper(self):
        stepper = QFrame()
        stepper.setObjectName("servingsStepper")
        row = QHBoxLayout(stepper)
        row.setContentsMargins(4, 2, 4, 2)
        row.setSpacing(6)
        self.fewer_button = QPushButton("−")
        self.fewer_button.setObjectName("servingsButton")
        self.fewer_button.setToolTip("Fewer servings")
        self.fewer_button.clicked.connect(lambda: self.set_servings(self._servings - 1))
        self.servings_label = QLabel()
        self.servings_label.setObjectName("servingsValue")
        self.servings_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.servings_label.setMinimumWidth(92)
        self.more_button = QPushButton("+")
        self.more_button.setObjectName("servingsButton")
        self.more_button.setToolTip("More servings")
        self.more_button.clicked.connect(lambda: self.set_servings(self._servings + 1))
        for widget in (self.fewer_button, self.servings_label, self.more_button):
            row.addWidget(widget)
        return stepper

    # changes the amounts shown and remembers the choice for this user; the saved
    # recipe keeps its own servings
    def set_servings(self, servings):
        servings = max(MIN_SERVINGS, min(MAX_SERVINGS, servings))
        if self._meal is None or servings == self._servings:
            return
        self._servings = servings
        self._show_servings()
        if self._store is not None:
            try:
                self._store.set_servings(self._meal.name, servings)
            except (sqlite3.Error, ValueError):
                pass        # still shown, just not remembered

    def _remembered_servings(self, meal):
        if self._store is not None:
            try:
                remembered = self._store.servings_for(meal.name)
            except sqlite3.Error:
                remembered = None
            if remembered:
                return max(MIN_SERVINGS, min(MAX_SERVINGS, remembered))
        return max(MIN_SERVINGS, meal.servings or 1)

    def _show_servings(self):
        meal, servings = self._meal, self._servings
        factor = scale_factor(meal.servings, servings)
        for item, label in self._amount_labels:
            label.setText(scaled_amount(getattr(item, "quantity", None),
                                        getattr(item, "unit", ""), factor) or "–")
        self.servings_label.setText(f"{servings} serving{'s' if servings != 1 else ''}")
        self.fewer_button.setEnabled(servings > MIN_SERVINGS)
        self.more_button.setEnabled(servings < MAX_SERVINGS)
        original = meal.servings or 1
        self.servings_note.setVisible(servings != original)
        self.servings_note.setText(
            f"Amounts are for {servings}. The recipe is written for {original}, so any "
            "numbers inside the steps are still for "
            f"{original} serving{'s' if original != 1 else ''}.")
        count = len(meal.ingredients)
        serves = f"Serves {servings}" if meal.has_recipe else "Recipe details unavailable"
        self.summary_label.setText(f"{serves}  ·  {count} ingredient{'s' if count != 1 else ''}")

    # calories, protein, carbs and fat per serving, worked out from the ingredients;
    # per serving, so it doesn't change with the servings stepper
    @staticmethod
    def _nutrition_card(found):
        card, layout = RecipeView._section("Nutrition per serving")
        layout.addLayout(nutrition_tiles(found.kcal, found.protein, found.carbs, found.fat))
        note = ("A rough estimate from the ingredients, for one serving."
                + (f" Leaves out {', '.join(title_case(n) for n in found.missing)}."
                   if found.missing else ""))
        text = QLabel(note)
        text.setObjectName("questionDescription")
        text.setWordWrap(True)
        layout.addWidget(text)
        return card

    @staticmethod
    def _equipment_card(meal):
        card, layout = RecipeView._section("Equipment")
        chips = FlowLayout(spacing=8)
        for item in meal.equipment:
            chip = QLabel(item[:1].upper() + item[1:])
            chip.setObjectName("equipmentChip")
            chips.addWidget(chip)
        layout.addLayout(chips)
        return card

    def _method_card(self, meal):
        card, layout = self._section("Method")
        if not meal.steps:
            empty = QLabel("This meal was planned before recipes were added, so it has no "
                           "method. Plan again to get the full recipe.")
            empty.setObjectName("emptyState")
            empty.setWordWrap(True)
            layout.addWidget(empty)
            return card
        hint = QLabel("Tap a step to tick it off while you cook.")
        hint.setObjectName("questionDescription")
        layout.addWidget(hint)
        self.progress_label = QLabel()
        self.progress_label.setObjectName("stepProgress")
        for number, text in enumerate(meal.steps, start=1):
            step = StepRow(number, text)
            step.toggled.connect(lambda _done: self._update_progress())
            self._steps.append(step)
            layout.addWidget(step)
        layout.addWidget(self.progress_label)
        self._update_progress()
        return card

    def _update_progress(self):
        done = sum(step.done for step in self._steps)
        total = len(self._steps)
        self.progress_label.setText("All done, enjoy your meal!" if done == total
                                    else f"{done} of {total} steps done")

    # ---------- saving ----------

    def _is_saved(self):
        if self._store is None or self._meal is None:
            return False
        try:
            return self._store.is_saved(self._meal.name)
        except sqlite3.Error:
            return False

    def _update_save_button(self):
        saved = self._is_saved()
        self.save_button.setVisible(self._store is not None)
        self.save_button.setChecked(saved)
        self.save_button.setText("♥  Favourite" if saved else "♡  Add to favourites")

    def _toggle_saved(self):
        if self._store is None or self._meal is None:
            return
        try:
            if self._is_saved():
                self._store.delete(self._meal.name)
                saved = False
            else:
                self._store.save(self._meal)
                saved = True
        except sqlite3.Error:
            self._update_save_button()
            return
        self._update_save_button()
        self.saved_changed.emit(self._meal.name, saved)

    # ---------- rating ----------

    def _rate_button(self, text, tip, value):
        button = QPushButton(text)
        button.setObjectName("rateButton")
        button.setCheckable(True)
        button.setToolTip(tip)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.clicked.connect(lambda _checked=False: self._rate(value))
        return button

    def _rating(self):
        if self._store is None or self._meal is None:
            return 0
        try:
            return self._store.rating_for(self._meal.name)
        except sqlite3.Error:
            return 0

    def _update_rating(self):
        rating = self._rating()
        for button, value in ((self.like_button, 1), (self.dislike_button, -1)):
            button.setVisible(self._store is not None)
            button.setChecked(rating == value)

    # tapping the chosen thumb again clears it
    def _rate(self, value):
        if self._store is None or self._meal is None:
            return
        rating = 0 if self._rating() == value else value
        try:
            self._store.set_rating(self._meal, rating)
        except (sqlite3.Error, ValueError):
            pass
        self._update_rating()
        self.rating_changed.emit(self._meal.name, rating)

    # ---------- helpers ----------

    @staticmethod
    def _value(item, field):
        value = item.get(field) if isinstance(item, dict) else getattr(item, field, None)
        return value if value is not None else ""
