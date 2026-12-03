import html
import sqlite3

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QComboBox, QFormLayout, QFrame, QHBoxLayout, QLabel,
                               QLineEdit, QMessageBox, QPlainTextEdit, QPushButton,
                               QScrollArea, QSpinBox, QVBoxLayout, QWidget)

from GUI.components.background_task import BackgroundTask
from GUI.components.flow_layout import FlowLayout
from GUI.components.recipe_view import clear_layout
from Meals.ingredient import Ingredient
from Meals.meal import Meal
from Meals.servings import MAX_SERVINGS, MIN_SERVINGS, format_number, parse_amount
from Profile.cooking_preferences import APPLIANCES, COOKWARE
from GUI.components.text import title_case
from Recipes.recipe_edit import UNITS, equipment_needs, heat_source, join_equipment

SPICE = ["Not spicy", "Mild", "Medium", "Hot"]
DIFFICULTY = ["Work it out for me", "Easy", "Medium", "Hard"]


def _mark(widget, invalid):
    widget.setProperty("invalid", invalid)
    widget.style().unpolish(widget)
    widget.style().polish(widget)


class IngredientRow(QFrame):
    remove_requested = Signal(object)

    # ingredient: an Ingredient; fields: an imported row (Recipes/recipe_import.py) with
    # its original words, what to check and where its price came from, shown under it
    def __init__(self, ingredient=None, fields=None):
        super().__init__()
        self.setObjectName("editorRow")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(8, 6, 8, 6)
        outer.setSpacing(4)
        layout = QHBoxLayout()
        layout.setSpacing(8)
        outer.addLayout(layout)
        self.hint = QLabel()
        self.hint.setObjectName("importHint")
        self.hint.setWordWrap(True)
        self.hint.setTextFormat(Qt.TextFormat.RichText)
        self.hint.hide()
        outer.addWidget(self.hint)
        self.price_basis = ""       # where an imported price came from; "typed" once edited
        self.name = QLineEdit()
        self.name.setPlaceholderText("Ingredient, e.g. rice")
        self.amount = QLineEdit()
        self.amount.setPlaceholderText("Amount")
        self.amount.setFixedWidth(80)
        self.unit = QComboBox()
        self.unit.setEditable(True)
        self.unit.addItems(UNITS)
        self.unit.setFixedWidth(92)
        self.product = QLineEdit()
        self.product.setPlaceholderText("What to buy (optional)")
        self.price = QLineEdit()
        self.price.setPlaceholderText("Price $")
        self.price.setFixedWidth(84)
        self.price.setToolTip("The pack price, used for your budget")
        remove = QPushButton("✕")
        remove.setObjectName("rowRemoveButton")
        remove.setToolTip("Remove this ingredient")
        remove.clicked.connect(lambda: self.remove_requested.emit(self))
        layout.addWidget(self.name, 2)
        layout.addWidget(self.amount)
        layout.addWidget(self.unit)
        layout.addWidget(self.product, 2)
        layout.addWidget(self.price)
        layout.addWidget(remove)
        if ingredient is not None:
            self.name.setText(ingredient.name)
            if ingredient.quantity is not None:
                self.amount.setText(format_number(ingredient.quantity))
            self.unit.setCurrentText(ingredient.unit or "pcs")
            self.product.setText(ingredient.product or "")
            if ingredient.estimated_price_sgd:
                self.price.setText(f"{ingredient.estimated_price_sgd:.2f}")
            self._agar_agar = ingredient.agar_agar
        else:
            self._agar_agar = False
        if fields is not None:
            self.set_fields(fields)
        self.price.textEdited.connect(lambda _text: setattr(self, "price_basis", "typed"))

    def set_fields(self, fields):
        self.name.setText(fields.get("name", ""))
        self.amount.setText(fields.get("amount", ""))
        self.unit.setCurrentText(fields.get("unit", "") or ("pcs" if fields.get("amount") else ""))
        self.product.setText(fields.get("product", ""))
        self.price.setText(fields.get("price", ""))
        self._agar_agar = bool(fields.get("agar_agar"))
        self.price_basis = fields.get("price_basis", "")
        self._line = fields.get("line", "")
        self._check = fields.get("check", "")
        self.show_hint(fields.get("price_note", ""))

    def show_hint(self, price_note):
        parts = []
        check, line = getattr(self, "_check", ""), getattr(self, "_line", "")
        if check:
            parts.append(f"<b style='color:#B45309'>Check:</b> {html.escape(check)}")
        if line:
            parts.append(f"“{html.escape(line)}”")
        text = " · ".join(parts)
        if price_note:
            text += ("<br>" if text else "") + html.escape(price_note)
        self.hint.setText(text)
        self.hint.setVisible(bool(text))

    # the row as an imported row, e.g. for the AI to price
    def fields(self):
        return {"name": " ".join(self.name.text().split()).lower(),
                "amount": self.amount.text().strip(), "unit": self.unit.currentText().strip(),
                "product": self.product.text().strip(), "price": self.price.text().strip(),
                "agar_agar": self._agar_agar, "price_basis": self.price_basis}

    def is_empty(self):
        return not any(box.text().strip() for box in (self.name, self.amount, self.product,
                                                      self.price))

    # the Ingredient, or None after outlining what's wrong in red
    def read(self):
        name = " ".join(self.name.text().split()).lower()
        try:
            quantity = parse_amount(self.amount.text())
            amount_ok = True
        except ValueError:
            quantity, amount_ok = None, False
        try:
            price = float(self.price.text().replace("$", "").strip())
            price_ok = 0 < price <= 500
        except ValueError:
            price, price_ok = 0, False
        _mark(self.name, not name)
        _mark(self.amount, not amount_ok)
        _mark(self.price, not price_ok)
        if not (name and amount_ok and price_ok):
            return None
        unit = self.unit.currentText().strip() if quantity is not None else ""
        return Ingredient(name, " ".join(self.product.text().split()), round(price, 2),
                          quantity=quantity, unit=unit, agar_agar=self._agar_agar)


# what a recipe needs, as pills: Appliances (the stove and machines) and Cookware (pots,
# pans and trays), the same ones My Kitchen lists so plans can check them, plus anything
# else, added with "+ Add other equipment". The recipe's own words are kept: "wok" stays
# "wok" while Stovetop and Wok are ticked
class EquipmentPicker(QWidget):
    GROUPS = (("appliance", "Appliances", APPLIANCES), ("cookware", "Cookware", COOKWARE))

    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        self._buttons = {}                     # (group, key) -> pill
        for group, title, items in self.GROUPS:
            label = QLabel(title)
            label.setObjectName("groupLabel")
            layout.addWidget(label)
            row = FlowLayout(spacing=10)
            for key, (name, _words) in items.items():
                button = self._chip(name)
                if group == "cookware":
                    button.clicked.connect(
                        lambda checked, k=key: checked and self._tick_heat_source(k))
                self._buttons[(group, key)] = button
                row.addWidget(button)
            layout.addLayout(row)

        label = QLabel("Other")
        label.setObjectName("groupLabel")
        layout.addWidget(label)
        self._row = FlowLayout(spacing=10)
        self._others = []                      # chips for other equipment
        self.add_button = QPushButton("+ Add other equipment")
        self.add_button.setObjectName("addChip")
        self.add_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.add_button.setToolTip("e.g. knife, mixing bowl, mortar and pestle")
        self.add_button.clicked.connect(self._open_form)
        self._row.addWidget(self.add_button)
        layout.addLayout(self._row)

        self.form = QFrame()
        self.form.setObjectName("customForm")
        form = QHBoxLayout(self.form)
        form.setContentsMargins(14, 10, 14, 10)
        self.other_input = QLineEdit()
        self.other_input.setPlaceholderText("e.g. mixing bowl, mortar and pestle")
        self.other_input.setMaxLength(40)
        self.other_input.returnPressed.connect(self._add_other)
        form.addWidget(self.other_input, 1)
        add = QPushButton("Add")
        add.setObjectName("secondaryButton")
        add.clicked.connect(self._add_other)
        form.addWidget(add)
        self.form.hide()
        layout.addWidget(self.form)
        self.note = QLabel()
        self.note.setObjectName("questionDescription")
        self.note.setWordWrap(True)
        self.note.hide()
        layout.addWidget(self.note)
        self._words = []           # (the recipe's word, the pills it needs)

    @staticmethod
    def _chip(text):
        button = QPushButton(text)
        button.setObjectName("choiceChip")
        button.setCheckable(True)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        return button

    # the pills a piece of equipment needs, e.g. "wok" -> Stovetop and Wok
    @staticmethod
    def _needs(item):
        return equipment_needs(item)

    # a wok needs a stove, a baking tray an oven
    def _tick_heat_source(self, key):
        for need in heat_source(key):
            self._buttons[need].setChecked(True)

    def set_equipment(self, equipment):
        for button in self._buttons.values():
            button.setChecked(False)
            button.setToolTip("")
        for chip in self._others:
            self._row.removeWidget(chip)
            chip.deleteLater()
        self._others, self._words = [], []
        self.form.hide()
        self.note.hide()
        for item in equipment:
            self._add(item)

    # known equipment ticks its pills; anything else becomes its own pill
    def _add(self, item):
        item = " ".join(str(item).split())
        if not item:
            return None
        needs = self._needs(item)
        if needs:
            self._words.append((item, needs))
            for need in needs:
                button = self._buttons[need]
                button.setChecked(True)
                words = [word for word, wanted in self._words if need in wanted]
                button.setToolTip("In this recipe: " + ", ".join(words))
            return needs
        same = [chip for chip in self._others if chip.text().lower() == item.lower()]
        if same:
            same[0].setChecked(True)
            return set()
        chip = self._chip(item[:1].upper() + item[1:])
        chip.setChecked(True)
        chip.setToolTip("Untick to remove")
        self._others.append(chip)
        self._row.insertWidget(self._row.count() - 1, chip)
        return set()

    def _open_form(self):
        self.form.show()
        self.other_input.setFocus()

    def _add_other(self):
        name = " ".join(self.other_input.text().split())
        if not name:
            return
        needs = self._add(name)
        self.other_input.clear()
        self.form.hide()
        if needs:
            names = " and ".join(self._buttons[need].text() for need in sorted(needs))
            self.note.setText(f"{name[:1].upper() + name[1:]} counts as {names}, "
                              "so those pills are ticked.")
            self.note.show()
        else:
            self.note.hide()

    # the recipe's equipment: its own words where their pills are still ticked, the usual
    # name for a pill ticked here (cookware first, as a wok already says "stove"), then
    # the other equipment ticked
    def equipment(self):
        ticked = {need for need, button in self._buttons.items() if button.isChecked()}
        return join_equipment(self._words, ticked,
                              [chip.text() for chip in self._others if chip.isChecked()])


class StepEditRow(QFrame):
    remove_requested = Signal(object)
    move_requested = Signal(object, int)      # row, -1 up / +1 down

    def __init__(self, text=""):
        super().__init__()
        self.setObjectName("editorRow")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 6, 8, 6)
        layout.setSpacing(8)
        self.number = QLabel()
        self.number.setObjectName("stepNumber")
        self.number.setFixedSize(30, 30)
        self.number.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.number, alignment=Qt.AlignmentFlag.AlignTop)
        self.text = QPlainTextEdit(text)
        self.text.setPlaceholderText("What to do, e.g. Rinse the rice and cook it in the "
                                     "rice cooker.")
        self.text.setFixedHeight(58)
        layout.addWidget(self.text, 1)
        for label, tip, handler in (("↑", "Move up", lambda: self.move_requested.emit(self, -1)),
                                    ("↓", "Move down", lambda: self.move_requested.emit(self, 1)),
                                    ("✕", "Remove this step",
                                     lambda: self.remove_requested.emit(self))):
            button = QPushButton(label)
            button.setObjectName("rowRemoveButton")
            button.setToolTip(tip)
            button.clicked.connect(handler)
            layout.addWidget(button, alignment=Qt.AlignmentFlag.AlignTop)

    def value(self):
        return " ".join(self.text.toPlainText().split())


# writes a new recipe, or edits one. Editing an AI recipe saves the user's own copy
# (the original is never changed); editing the user's own recipe changes it.
# check(meal) -> reasons it won't fit the user (diet, allergies, kitchen), shown
# as a warning before saving
class RecipeEditor(QWidget):
    saved = Signal(str)          # the recipe's name
    cancelled = Signal()

    def __init__(self, recipe_store, check=None):
        super().__init__()
        self.setObjectName("recipeEditor")
        self._store = recipe_store
        self._check = check
        self._original = None        # the recipe being edited, if any
        self._own = False            # editing the user's own recipe in place
        self._importer = None        # set while checking an imported recipe
        self._task = None

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(12)
        self.title = QLabel()
        self.title.setObjectName("pageTitle")
        outer.addWidget(self.title)
        self.note = QLabel()
        self.note.setObjectName("subtitle")
        self.note.setWordWrap(True)
        outer.addWidget(self.note)

        # importing: what to check, and prices from the AI (1 AI call) if wanted
        self.import_banner = QFrame()
        self.import_banner.setObjectName("importBanner")
        banner = QVBoxLayout(self.import_banner)
        banner.setContentsMargins(16, 12, 16, 12)
        banner.setSpacing(8)
        self.import_checks = QLabel()
        self.import_checks.setObjectName("importChecks")
        self.import_checks.setWordWrap(True)
        self.import_checks.setTextFormat(Qt.TextFormat.RichText)
        banner.addWidget(self.import_checks)
        price_row = QHBoxLayout()
        price_text = QLabel("Prices are rough estimates (where each came from is under it). "
                            "Keep them and correct prices as you shop, or:")
        price_text.setObjectName("importChecks")
        price_text.setWordWrap(True)
        price_row.addWidget(price_text, 1)
        self.ai_prices_button = QPushButton("Get FairPrice prices with AI · 1 AI call")
        self.ai_prices_button.setObjectName("secondaryButton")
        self.ai_prices_button.setToolTip("Uses one AI call. Prices you typed, and ones from "
                                         "your own recipes, are kept")
        self.ai_prices_button.clicked.connect(self._ai_prices)
        price_row.addWidget(self.ai_prices_button)
        banner.addLayout(price_row)
        self.import_banner.hide()
        outer.addWidget(self.import_banner)

        scroll = QScrollArea()
        scroll.setObjectName("recipeScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll = scroll
        content = QWidget()
        content.setObjectName("recipeContent")
        body = QVBoxLayout(content)
        body.setContentsMargins(0, 0, 8, 8)
        body.setSpacing(14)
        scroll.setWidget(content)
        outer.addWidget(scroll, 1)

        # basics
        card, layout = self._card("Basics")
        form = QFormLayout()
        form.setSpacing(10)
        self.name_input = QLineEdit()
        self.name_input.setPlaceholderText("e.g. Mum's Egg Fried Rice")
        form.addRow("Name *", self.name_input)
        self.servings_input = QSpinBox()
        self.servings_input.setRange(MIN_SERVINGS, MAX_SERVINGS)
        self.servings_input.setSuffix(" serving(s)")
        form.addRow("Serves", self.servings_input)
        self.minutes_input = QSpinBox()
        self.minutes_input.setRange(0, 600)
        self.minutes_input.setSingleStep(5)
        self.minutes_input.setSuffix(" min")
        form.addRow("Total time", self.minutes_input)
        self.spice_input = QComboBox()
        self.spice_input.addItems(SPICE)
        form.addRow("Spice", self.spice_input)
        self.difficulty_input = QComboBox()
        self.difficulty_input.addItems(DIFFICULTY)
        form.addRow("Difficulty", self.difficulty_input)
        layout.addLayout(form)
        body.addWidget(card)

        # equipment
        card, layout = self._card("Equipment")
        hint = QLabel("Tap what this recipe needs. Plans skip it if My Kitchen doesn't "
                      "have it (a frying pan can stand in for a wok).")
        hint.setObjectName("questionDescription")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        self.equipment_picker = EquipmentPicker()
        layout.addWidget(self.equipment_picker)
        body.addWidget(card)

        # ingredients
        card, layout = self._card("Ingredients")
        hint = QLabel("Amount takes 2, 0.5, ½ or 1 1/2. Price is the pack price, for "
                      "your budget. Your corrected prices are still used when planning.")
        hint.setObjectName("questionDescription")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        self._ingredients = QVBoxLayout()
        self._ingredients.setSpacing(6)
        layout.addLayout(self._ingredients)
        add = QPushButton("+ Add ingredient")
        add.setObjectName("addChip")
        add.clicked.connect(lambda: self._add_ingredient(focus=True))
        layout.addWidget(add, alignment=Qt.AlignmentFlag.AlignLeft)
        body.addWidget(card)

        # method
        card, layout = self._card("Method")
        self._steps = QVBoxLayout()
        self._steps.setSpacing(6)
        layout.addLayout(self._steps)
        add = QPushButton("+ Add step")
        add.setObjectName("addChip")
        add.clicked.connect(lambda: self._add_step(focus=True))
        layout.addWidget(add, alignment=Qt.AlignmentFlag.AlignLeft)
        body.addWidget(card)

        # notes: optional, just for the user (the AI never sees them)
        card, layout = self._card("Notes (optional)")
        self.notes_input = QPlainTextEdit()
        self.notes_input.setObjectName("notesInput")
        self.notes_input.setPlaceholderText(
            "Anything to remember, e.g. less salt next time, Mum adds a dash of sesame oil, "
            "doubles well for lunch boxes")
        self.notes_input.setFixedHeight(96)
        layout.addWidget(self.notes_input)
        body.addWidget(card)
        body.addStretch()

        self.error_label = QLabel()
        self.error_label.setObjectName("fieldError")
        self.error_label.setWordWrap(True)
        self.error_label.hide()
        outer.addWidget(self.error_label)
        buttons = QHBoxLayout()
        buttons.addStretch()
        cancel = QPushButton("Cancel")
        cancel.setObjectName("secondaryButton")
        cancel.clicked.connect(self.cancelled.emit)
        buttons.addWidget(cancel)
        self.save_button = QPushButton("Save recipe")
        self.save_button.setObjectName("greenButton")
        self.save_button.clicked.connect(self._save)
        buttons.addWidget(self.save_button)
        outer.addLayout(buttons)

    @staticmethod
    def _card(title):
        card = QFrame()
        card.setObjectName("dashboardCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(10)
        heading = QLabel(title)
        heading.setObjectName("sectionTitle")
        layout.addWidget(heading)
        return card, layout

    # ---------- opening ----------

    # meal=None: a new recipe. own=True edits the user's own recipe in place
    def edit(self, meal=None, *, own=False):
        self._original, self._own = meal, own and meal is not None
        self._importer = None
        self.import_banner.hide()
        self.error_label.hide()
        clear_layout(self._ingredients)
        clear_layout(self._steps)
        if meal is None:
            self.title.setText("New recipe")
            self.note.setText("Write down a recipe you cook. It goes into your favourites, "
                              "and plans from My Recipes can pick it.")
            self.name_input.clear()
            self.servings_input.setValue(1)
            self.minutes_input.setValue(0)
            self.spice_input.setCurrentIndex(0)
            self.difficulty_input.setCurrentIndex(0)
            self.equipment_picker.set_equipment([])
            for _ in range(3):
                self._add_ingredient()
            for _ in range(2):
                self._add_step()
            self.notes_input.clear()
        else:
            if self._own:
                self.title.setText(f"Edit {title_case(meal.name)}")
                self.note.setText("This is your own recipe, so your changes replace it.")
                self.name_input.setText(meal.name)
            else:
                self.title.setText(f"Your version of {title_case(meal.name)}")
                self.note.setText("Your changes are saved as your own copy. The original "
                                  "recipe stays as it was.")
                self.name_input.setText(f"{title_case(meal.name)} (my version)")
            self.servings_input.setValue(max(MIN_SERVINGS, min(MAX_SERVINGS, meal.servings or 1)))
            self.minutes_input.setValue(meal.total_minutes or 0)
            self.spice_input.setCurrentIndex(max(0, min(3, meal.spice_level or 0)))
            self.difficulty_input.setCurrentIndex(meal.difficulty or 0)
            self.equipment_picker.set_equipment(meal.equipment)
            for ingredient in meal.ingredients:
                self._add_ingredient(ingredient)
            for step in meal.steps or [""]:
                self._add_step(step)
            try:
                notes = self._store.notes_for(meal.name) if self._own else ""
            except sqlite3.Error:
                notes = ""
            self.notes_input.setPlainText(notes)
        for widget in (self.name_input,):
            _mark(widget, False)
        self._scroll.verticalScrollBar().setValue(0)
        self.name_input.setFocus()

    # an imported recipe to check (Recipes/recipe_import.py), saved as a new own recipe
    def edit_import(self, draft, importer=None):
        self.edit(None)
        self._importer = importer
        self.title.setText("Check the imported recipe")
        self.note.setText("Fix anything read wrongly, then save it to your recipes.")
        self.import_checks.setText("<br>".join(f"• {html.escape(c)}" for c in draft["checks"]))
        self.ai_prices_button.setVisible(importer is not None and importer.ai_available)
        self.ai_prices_button.setEnabled(True)
        self.import_banner.show()
        self.name_input.setText(draft["name"])
        self.servings_input.setValue(max(MIN_SERVINGS, min(MAX_SERVINGS, draft["servings"])))
        self.minutes_input.setValue(draft["total_minutes"])
        self.spice_input.setCurrentIndex(draft["spice_level"])
        self.difficulty_input.setCurrentIndex(draft["difficulty"])
        self.equipment_picker.set_equipment(draft["equipment"])
        clear_layout(self._ingredients)
        clear_layout(self._steps)
        for fields in draft["ingredients"]:
            row = IngredientRow(fields=fields)
            row.remove_requested.connect(self._remove_row)
            self._ingredients.addWidget(row)
        for step in draft["steps"] or [""]:
            self._add_step(step)
        self.notes_input.setPlainText(draft.get("notes", ""))
        self._scroll.verticalScrollBar().setValue(0)

    def _ai_prices(self):
        if self._importer is None:
            return
        rows = [row for row in self._rows(self._ingredients) if not row.is_empty()]
        fields = [row.fields() for row in rows]
        self.ai_prices_button.setEnabled(False)
        self.ai_prices_button.setText("Asking the AI…")
        self._task = BackgroundTask(lambda: (rows, self._importer.ai_prices(fields)), self)
        self._task.done.connect(self._ai_prices_done)
        self._task.failed.connect(self._ai_prices_failed)
        self._task.start()

    def _ai_prices_done(self, result):
        rows, priced = result
        for row, fields in zip(rows, priced):
            if fields.get("price_basis") == "ai":
                row.price.setText(fields["price"])
                if fields.get("product"):
                    row.product.setText(fields["product"])
                row.price_basis = "ai"
                row.show_hint(fields.get("price_note", ""))
        self.ai_prices_button.setText("✓ Prices added: check them")

    def _ai_prices_failed(self, message):
        self.ai_prices_button.setEnabled(True)
        self.ai_prices_button.setText("Get FairPrice prices with AI · 1 AI call")
        self.error_label.setText(html.escape(f"The AI couldn't price them: {message}"))
        self.error_label.show()

    def _add_ingredient(self, ingredient=None, focus=False):
        row = IngredientRow(ingredient)
        row.remove_requested.connect(self._remove_row)
        self._ingredients.addWidget(row)
        if focus:
            row.name.setFocus()

    def _add_step(self, text="", focus=False):
        row = StepEditRow(text)
        row.remove_requested.connect(self._remove_row)
        row.move_requested.connect(self._move_step)
        self._steps.addWidget(row)
        self._number_steps()
        if focus:
            row.text.setFocus()

    def _remove_row(self, row):
        row.hide()
        row.setParent(None)
        row.deleteLater()
        self._number_steps()

    def _move_step(self, row, direction):
        index = self._steps.indexOf(row)
        target = index + direction
        if 0 <= target < self._steps.count():
            self._steps.removeWidget(row)
            self._steps.insertWidget(target, row)
            self._number_steps()

    def _rows(self, layout):
        return [layout.itemAt(i).widget() for i in range(layout.count())
                if layout.itemAt(i).widget() is not None]

    def _number_steps(self):
        for number, row in enumerate(self._rows(self._steps), start=1):
            row.number.setText(str(number))

    # ---------- saving ----------

    def _read(self):
        problems = []
        name = " ".join(self.name_input.text().split())
        _mark(self.name_input, not name)
        if not name:
            problems.append("a name")
        ingredients, bad_row = [], False
        for row in self._rows(self._ingredients):
            if row.is_empty():
                continue
            ingredient = row.read()
            if ingredient is None:
                bad_row = True
            else:
                ingredients.append(ingredient)
        if bad_row:
            problems.append("each ingredient's name, a valid amount and its price")
        elif not ingredients:
            problems.append("at least one ingredient")
        steps = [row.value() for row in self._rows(self._steps) if row.value()]
        if not steps:
            problems.append("at least one step")
        if problems:
            self.error_label.setText("Please add " + ", ".join(problems) + ".")
            self.error_label.show()
            return None
        original = self._original
        equipment = self.equipment_picker.equipment()
        return Meal(
            name, ingredients,
            servings=self.servings_input.value(),
            total_minutes=self.minutes_input.value(),
            advance_prep_minutes=original.advance_prep_minutes if original else 0,
            advance_prep_note=original.advance_prep_note if original else "",
            steps=steps, equipment=equipment,
            techniques=list(original.techniques) if original else [],
            difficulty=self.difficulty_input.currentIndex() or None,
            spice_level=self.spice_input.currentIndex())

    def _save(self):
        meal = self._read()
        if meal is None:
            return
        reasons = self._check(meal) if self._check else []
        if reasons:
            answer = QMessageBox.question(
                self, "Your plans will skip this recipe",
                "Meal plans leave out recipes that:\n\n"
                + "\n".join(f"• {reason}" for reason in reasons)
                + "\n\nSave it anyway?")
            if answer != QMessageBox.StandardButton.Yes:
                return
        try:
            self._store.save_own(
                meal,
                replacing=self._original.name if self._own else None,
                based_on=self._original.name if self._original and not self._own else None,
                notes=self.notes_input.toPlainText())
        except (ValueError, sqlite3.Error) as error:
            _mark(self.name_input, "name" in str(error))
            self.error_label.setText(html.escape(str(error)))
            self.error_label.show()
            return
        self.error_label.hide()
        self.saved.emit(meal.name)
