from PySide6.QtCore import Qt

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel,
    QSlider, QPushButton, QLineEdit, QFrame,
    QScrollArea, QProgressBar, QMessageBox, QCheckBox, QDialog, QSpinBox
)

from Accounts import session
from GUI.components.flow_layout import FlowLayout
from GUI.components.recipe_view import clear_layout
from Meals.family_meals import (DEFAULT_DISHES, FAMILY, FAMILY_DISHES, MAX_DISHES,
                                MAX_PEOPLE, MEAL_STYLES, SINGLE, describe_dishes)

from GUI.components.loading_panel import LoadingPanel
from GUI.dialogs.pantry_item_dialog import PantryItemDialog
from IO.ingredient_input import parse_ingredients
from Meals.meal_plan_request import BUDGET_MODES, STRICT
from Meals.meal_plan_validator import MealPlanValidator
from Meals.servings import format_amount
from Pantry.ingredient_name_matcher import IngredientNameMatcher
from GUI.components.text import title_case



class MealFormMixin:
    def _clear_form(self):
        self.budget_input.clear()
        self.meals_input.setValue(0)
        self.ingredients_input.clear()
        self._invalidate_ingredients("")
        self._set_dietary_buttons(self._saved_dietary_requirements())
        for _, checkbox in self.pantry_checkboxes:
            checkbox.setChecked(True)
        self.status_label.clear()
        self._one_sentence_errors = []
        self._sentence_read = False
        self._sync_diet_step()


    # reusing a past plan: its budget, meals and ingredients, but the diet saved now
    def _fill_form(self, request):
        self._set_budget_mode(getattr(request, "budget_mode", STRICT))
        self._fill_form_values({
            "budget": request.budget,
            "number_of_meals": request.number_of_meals,
            "ingredients_at_home": request.ingredients_at_home,
            "dietary_requirements": self._saved_dietary_requirements(),
        })


    def _fill_form_values(self, values):
        budget = values["budget"]
        self.budget_input.setText("" if budget is None else str(budget))

        meals = values["number_of_meals"]
        self.meals_input.setValue(
            meals if isinstance(meals, int) and 1 <= meals <= 21 else 0
        )

        ingredients = values["ingredients_at_home"]
        self.ingredients_input.setText(", ".join(ingredients) or "none")
        for _, checkbox in self.pantry_checkboxes:
            checkbox.setChecked(True)

        self._set_dietary_buttons(values["dietary_requirements"])
        self._invalidate_ingredients(self.ingredients_input.text())


    def _set_dietary_buttons(self, dietary_requirements):
        for code, button in self.dietary_buttons.items():
            button.setChecked(code in dietary_requirements)
        self.no_restrictions_button.setChecked(not dietary_requirements)


    def _build_form(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setSpacing(18)

        title = QLabel("Plan Your Meals")
        title.setObjectName("pageTitle")
        layout.addWidget(title)

        self.form_subtitle = QLabel("Tell us your preferences to create your personalized meal plan.")
        self.form_subtitle.setObjectName("subtitle")
        self.form_subtitle.setWordWrap(True)
        layout.addWidget(self.form_subtitle)

        self.step_label = QLabel("Step 1 of 4")
        self.step_label.setObjectName("stepLabel")
        layout.addWidget(self.step_label)

        self.step_progress = QProgressBar()
        self.step_progress.setRange(0, 4)
        self.step_progress.setValue(1)
        self.step_progress.setTextVisible(False)
        layout.addWidget(self.step_progress)

        card = QFrame()
        card.setObjectName("dashboardCard")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(30, 30, 30, 30)
        card_layout.setSpacing(18)
        card_layout.addWidget(self._form_steps)
        layout.addWidget(card)

        self.plan_loading = LoadingPanel()
        layout.addWidget(self.plan_loading)
        self.status_label = QLabel()
        self.status_label.setWordWrap(True)
        self.status_label.setObjectName("formError")
        layout.addWidget(self.status_label)
        layout.addStretch()

        self._build_budget_step()
        self._build_meals_step()
        self._build_ingredients_step()
        self._build_dietary_step()
        self._form_steps.currentChanged.connect(self._update_progress)
        self._stack.addWidget(page)


    def _create_step(self, question, description):
        page = QWidget()
        layout = QVBoxLayout(page)

        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        layout.setAlignment(Qt.AlignmentFlag.AlignTop)

        question_label = QLabel(question)
        question_label.setObjectName("questionTitle")
        question_label.setWordWrap(True)
        layout.addWidget(question_label)

        description_label = QLabel(description)
        description_label.setObjectName("questionDescription")
        description_label.setWordWrap(True)
        layout.addWidget(description_label)

        return page, layout


    def _add_navigation(self, layout, next_text, next_callback,
                         previous_step=None, next_button=None,
                         back_to_mode=False):
        navigation = QHBoxLayout()
        navigation.setSpacing(12)
        if previous_step is not None:
            back_button = QPushButton("Back")
            back_button.setObjectName("secondaryButton")
            back_button.clicked.connect(
                lambda checked=False, index=previous_step: self._go_to_step(index)
            )
            navigation.addWidget(back_button)
        elif back_to_mode:
            back_button = QPushButton("Change planning method")
            back_button.setObjectName("secondaryButton")
            back_button.clicked.connect(
                lambda: self._stack.setCurrentIndex(self.MODE_PAGE)
            )
            navigation.addWidget(back_button)
        navigation.addStretch()

        if next_button is None:
            next_button = QPushButton(next_text)
        next_button.setObjectName("greenButton")
        next_button.clicked.connect(next_callback)
        navigation.addWidget(next_button)
        layout.addLayout(navigation)
        return next_button


    def _build_budget_step(self):
        page, layout = self._create_step(
            "What is your weekly grocery budget?",
            "Enter the amount you would like to spend on groceries this week. Minimum $5 SGD.",
        )
        self.budget_input = QLineEdit()
        self.budget_input.setPlaceholderText("e.g. 50.00")
        self.budget_input.setMinimumHeight(48)
        layout.addWidget(self.budget_input)

        mode_title = QLabel("How should the plan use it?")
        mode_title.setObjectName("groupLabel")
        layout.addWidget(mode_title)
        modes = QHBoxLayout()
        modes.setSpacing(10)
        self.budget_mode_buttons = {}
        for mode, (label, _description) in BUDGET_MODES.items():
            button = QPushButton(label)
            button.setObjectName("choiceChip")
            button.setCheckable(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda _checked, m=mode: self._set_budget_mode(m))
            self.budget_mode_buttons[mode] = button
            modes.addWidget(button)
        modes.addStretch()
        layout.addLayout(modes)
        self.budget_mode_description = QLabel()
        self.budget_mode_description.setObjectName("questionDescription")
        self.budget_mode_description.setWordWrap(True)
        layout.addWidget(self.budget_mode_description)
        self._set_budget_mode(STRICT)

        self._add_navigation(
            layout,
            "Continue",
            self._advance_from_budget,
            back_to_mode=True,
        )
        self._form_steps.addWidget(page)


    # stays as chosen for the next plan, until the user changes it
    def _set_budget_mode(self, mode):
        mode = mode if mode in BUDGET_MODES else STRICT
        for value, button in self.budget_mode_buttons.items():
            button.setChecked(value == mode)
        self.budget_mode_description.setText(BUDGET_MODES[mode][1])

    def _read_budget_mode(self):
        return next((mode for mode, button in self.budget_mode_buttons.items()
                     if button.isChecked()), STRICT)


    def _read_budget(self):
        text = self.budget_input.text().strip()
        try:
            budget = float(text)
        except ValueError:
            raise ValueError("Enter a valid budget, e.g. 50 or 50.25.") from None
        MealPlanValidator.validate_budget(budget)
        return budget


    def _advance_from_budget(self):
        try:
            self._read_budget()
        except ValueError as error:
            self._show_validation_error(str(error))
            return
        self._go_to_step(1)


    def _build_meals_step(self):
        page, layout = self._create_step(
            "How many meals would you like?",
            "Choose the number of meals to include in your meal plan (1–21).",
        )
        self.meals_value_label = QLabel("Choose number of meals")
        self.meals_value_label.setObjectName("summaryValue")
        self.meals_value_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.meals_value_label)

        self.meals_input = QSlider(Qt.Orientation.Horizontal)
        self.meals_input.setRange(0, 21)
        self.meals_input.setValue(0)
        self.meals_input.setSingleStep(1)
        self.meals_input.setPageStep(3)
        self.meals_input.setTickPosition(QSlider.TickPosition.TicksBelow)
        self.meals_input.setTickInterval(5)
        self.meals_input.setMinimumHeight(40)
        self.meals_input.valueChanged.connect(self._update_meal_count_label)
        layout.addWidget(self.meals_input)

        range_labels = QHBoxLayout()
        range_labels.addWidget(QLabel("1 meal"))
        range_labels.addStretch()
        range_labels.addWidget(QLabel("21 meals"))
        layout.addLayout(range_labels)

        self._build_family_section(layout)
        self._add_navigation(layout, "Continue", self._advance_from_meals, previous_step=0)
        # who's eating and the meal style make this step tall: it scrolls on small windows
        scroll = QScrollArea()
        scroll.setObjectName("formStepScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setStyleSheet("QScrollArea#formStepScroll, QScrollArea#formStepScroll > QWidget"
                             " > QWidget { background: transparent; }")
        scroll.setWidget(page)
        self._form_steps.addWidget(scroll)


    # ---------- who's eating, and the meal style (Meals/family_meals.py) ----------

    def _build_family_section(self, layout):
        self.eaters_title = QLabel("Who's eating?")
        self.eaters_title.setObjectName("groupLabel")
        layout.addWidget(self.eaters_title)
        self.eaters_hint = QLabel("Their diets and spice levels count too. The household's "
                                  "allergies always do; a guest's when they're ticked.")
        self.eaters_hint.setObjectName("questionDescription")
        layout.addWidget(self.eaters_hint)
        self.eater_boxes = {}
        self.guest_boxes = {}
        self._eaters_row = FlowLayout(spacing=10)
        layout.addLayout(self._eaters_row)

        people_row = QHBoxLayout()
        people_label = QLabel("Cooking for")
        people_label.setObjectName("groupLabel")
        people_row.addWidget(people_label)
        self.people_input = QSpinBox()
        self.people_input.setRange(1, MAX_PEOPLE)
        self.people_input.setSuffix(" people")
        self.people_input.setMinimumHeight(36)
        self.people_input.valueChanged.connect(
            lambda value: self.people_input.setSuffix(" person" if value == 1 else " people"))
        people_row.addWidget(self.people_input)
        people_row.addStretch()
        layout.addLayout(people_row)

        style_title = QLabel("Meal style")
        style_title.setObjectName("groupLabel")
        layout.addWidget(style_title)
        styles = QHBoxLayout()
        styles.setSpacing(10)
        self.meal_style_buttons = {}
        for style, (label, _description) in MEAL_STYLES.items():
            button = QPushButton(label)
            button.setObjectName("choiceChip")
            button.setCheckable(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda _checked, s=style: self._set_meal_style(s))
            self.meal_style_buttons[style] = button
            styles.addWidget(button)
        styles.addStretch()
        layout.addLayout(styles)
        self.meal_style_description = QLabel()
        self.meal_style_description.setObjectName("questionDescription")
        self.meal_style_description.setWordWrap(True)
        layout.addWidget(self.meal_style_description)

        self.dishes_box = QWidget()
        dishes_layout = QVBoxLayout(self.dishes_box)
        dishes_layout.setContentsMargins(0, 0, 0, 0)
        dishes_title = QLabel(f"Dishes with the rice · up to {MAX_DISHES}")
        dishes_title.setObjectName("groupLabel")
        dishes_layout.addWidget(dishes_title)
        row = FlowLayout(spacing=10)
        self.dish_buttons = {}
        for dish, (label, _ai) in FAMILY_DISHES.items():
            button = QPushButton(label)
            button.setObjectName("choiceChip")
            button.setCheckable(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda _checked, d=dish: self._toggle_dish(d))
            self.dish_buttons[dish] = button
            row.addWidget(button)
        dishes_layout.addLayout(row)
        self.dishes_hint = QLabel()
        self.dishes_hint.setObjectName("questionDescription")
        dishes_layout.addWidget(self.dishes_hint)
        self._build_skips(dishes_layout)
        layout.addWidget(self.dishes_box)
        self._set_meal_style(SINGLE)
        self._refresh_eaters()

    # ---------- dishes that don't have to suit everyone (Meals/family_meals.py) ----------

    def _build_skips(self, layout):
        self._skips = {}              # {dish: set of "user:2" / "guest:5"}
        self.skip_boxes = {}          # {(dish, person): QCheckBox}
        self.skips_toggle = QPushButton("Some dishes don't have to suit everyone  ▸")
        self.skips_toggle.setObjectName("linkButton")
        self.skips_toggle.setCheckable(True)
        self.skips_toggle.setCursor(Qt.CursorShape.PointingHandCursor)
        self.skips_toggle.toggled.connect(lambda _on: self._show_skips())
        layout.addWidget(self.skips_toggle, alignment=Qt.AlignmentFlag.AlignLeft)
        self.skips_box = QWidget()
        box_layout = QVBoxLayout(self.skips_box)
        box_layout.setContentsMargins(0, 0, 0, 0)
        box_layout.setSpacing(6)
        hint = QLabel("Tick who skips a dish. That dish then only has to suit the others, "
                      "e.g. a pork dish when Mum is vegetarian. Everyone's allergies still "
                      "count, and the rest of the spread suits everyone.")
        hint.setObjectName("questionDescription")
        hint.setWordWrap(True)
        box_layout.addWidget(hint)
        self._skip_rows = QVBoxLayout()
        self._skip_rows.setSpacing(4)
        box_layout.addLayout(self._skip_rows)
        layout.addWidget(self.skips_box)

    # everyone eating: [(key, name)], the household members ticked and the guests ticked
    def _eating(self):
        names = {user_id: ("You" if me else name)
                 for user_id, name, me in self._household_members()}
        if len(self.eater_boxes) > 1:
            people = [(f"user:{user_id}", names.get(user_id, ""))
                      for user_id, box in self.eater_boxes.items() if box.isChecked()]
        else:
            people = [(f"user:{session.user_id()}", "You")]
        guests = {guest.id: guest.name for guest in self._saved_guests()}
        return people + [(f"guest:{guest_id}", guests.get(guest_id, "Guest"))
                         for guest_id, box in self.guest_boxes.items() if box.isChecked()]

    def _spread_dishes(self):
        chosen = [d for d, button in self.dish_buttons.items() if button.isChecked()]
        return chosen or list(DEFAULT_DISHES)

    # only the skips that still make sense: dishes in the spread, people eating
    def _current_skips(self):
        keys = {key for key, _name in self._eating()}
        skips = {dish: sorted(self._skips.get(dish, set()) & keys)
                 for dish in self._spread_dishes()}
        return {dish: people for dish, people in skips.items() if people}

    def _show_skips(self):
        if not hasattr(self, "skips_toggle"):
            return
        people = self._eating()
        shown = self._style() == FAMILY and len(people) >= 2
        self.skips_toggle.setVisible(shown)
        self.skips_box.setVisible(shown and self.skips_toggle.isChecked())
        chosen = self._current_skips()
        self.skips_toggle.setText("Some dishes don't have to suit everyone"
                                  + (f" · {len(chosen)} chosen" if chosen else "")
                                  + ("  ▾" if self.skips_toggle.isChecked() else "  ▸"))
        clear_layout(self._skip_rows)
        self.skip_boxes = {}
        if not shown:
            return
        for dish in self._spread_dishes():
            skipping = chosen.get(dish, [])
            row = QWidget()
            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(0, 2, 0, 2)
            label = QLabel(f"<b>{FAMILY_DISHES[dish][0]}</b> · " + (
                "not for " + ", ".join(name for key, name in people if key in skipping)
                if skipping else "for everyone"))
            label.setMinimumWidth(220)
            row_layout.addWidget(label)
            for key, name in people:
                box = QCheckBox("You skip" if name == "You" else f"{name} skips")
                box.setChecked(key in skipping)
                box.toggled.connect(
                    lambda checked, d=dish, k=key, b=box: self._skip_toggled(d, k, b, checked))
                self.skip_boxes[(dish, key)] = box
                row_layout.addWidget(box)
            row_layout.addStretch()
            self._skip_rows.addWidget(row)

    def _skip_toggled(self, dish, key, box, checked):
        skips = self._current_skips()
        if checked:
            problem = ("Someone has to eat it."
                       if len(skips.get(dish, [])) + 1 >= len(self._eating())
                       else "Leave them at least one dish."
                       if all(d == dish or key in skips.get(d, [])
                              for d in self._spread_dishes()) else "")
            if problem:
                box.blockSignals(True)
                box.setChecked(False)
                box.blockSignals(False)
                self._show_validation_error(problem)
                return
            self._skips.setdefault(dish, set()).add(key)
        else:
            self._skips.get(dish, set()).discard(key)
        self._show_skips()

    def _style(self):
        return next((s for s, button in self.meal_style_buttons.items()
                     if button.isChecked()), SINGLE)

    # the household's members, ticked to start with; hidden when it's just you
    def _refresh_eaters(self):
        members = self._household_members()
        ticked = {user_id for user_id, box in self.eater_boxes.items() if box.isChecked()}
        first = not self.eater_boxes
        guests_ticked = {g for g, box in self.guest_boxes.items() if box.isChecked()}
        clear_layout(self._eaters_row)
        self.eater_boxes, self.guest_boxes = {}, {}
        for user_id, name, me in members:
            box = QCheckBox(f"{name} (you)" if me else name)
            box.setChecked(first or me or user_id in ticked
                           or user_id not in self._known_eaters)
            box.toggled.connect(lambda checked, b=box: self._eater_toggled(b, checked))
            self.eater_boxes[user_id] = box
            self._eaters_row.addWidget(box)
        self._known_eaters = {user_id for user_id, _name, _me in members}
        guests = self._saved_guests()
        for guest in guests:
            box = QCheckBox(f"{guest.name} · guest")
            box.setToolTip(" · ".join(text for text in (
                guest.to_json()["diet_text"],
                f"Allergies: {guest.to_json()['allergy_text']}" if guest.allergies else "",
                guest.to_json()["spice_text"]) if text))
            box.setChecked(guest.id in guests_ticked)
            box.toggled.connect(self._guest_toggled)
            self.guest_boxes[guest.id] = box
            self._eaters_row.addWidget(box)
        shown = len(members) > 1 or bool(guests)
        self._show_skips()
        for widget in (self.eaters_title, self.eaters_hint):
            widget.setVisible(shown)
        self._fit_people()

    def _household_members(self):
        try:
            return self._members() if self._members else []
        except Exception:
            return []

    def _saved_guests(self):
        try:
            return self._guests() if self._guests else []
        except Exception:
            return []

    def _guest_toggled(self, checked):
        self._count_eater(checked)
        self._show_skips()

    # one more or one fewer eating; raising the minimum first would count them twice
    def _count_eater(self, checked):
        before = self.people_input.value()
        self._fit_people()
        self.people_input.setValue(before + (1 if checked else -1))

    def _eater_toggled(self, box, checked):
        if not checked and not any(b.isChecked() for b in self.eater_boxes.values()):
            box.blockSignals(True)         # someone has to eat
            box.setChecked(True)
            box.blockSignals(False)
            return
        self._count_eater(checked)
        self._show_skips()

    # at least the people ticked; more for guests
    def _fit_people(self):
        ticked = sum(box.isChecked() for box in self.eater_boxes.values()) or 1
        ticked += sum(box.isChecked() for box in self.guest_boxes.values())
        self.people_input.setMinimum(min(ticked, MAX_PEOPLE))

    def _set_meal_style(self, style):
        style = style if style in MEAL_STYLES else SINGLE
        for value, button in self.meal_style_buttons.items():
            button.setChecked(value == style)
        self.meal_style_description.setText(MEAL_STYLES[style][1])
        self.dishes_box.setVisible(style == FAMILY)
        self._show_dishes_hint()
        self._show_skips()

    def _toggle_dish(self, dish):
        chosen = [d for d, button in self.dish_buttons.items() if button.isChecked()]
        if len(chosen) > MAX_DISHES:
            self.dish_buttons[dish].setChecked(False)
            self._show_validation_error(f"Choose up to {MAX_DISHES} dishes.")
        self._show_dishes_hint()
        self._show_skips()

    def _show_dishes_hint(self):
        chosen = [d for d, button in self.dish_buttons.items() if button.isChecked()]
        self.dishes_hint.setText("" if chosen else
                                 f"None picked: {describe_dishes(DEFAULT_DISHES)}.")

    # what MealPlanRequest needs: people, eaters, meal_style and family_dishes
    def _read_family(self):
        style = self._style()
        eaters = [user_id for user_id, box in self.eater_boxes.items() if box.isChecked()]
        return {
            "people": self.people_input.value(),
            "eaters": eaters if len(self.eater_boxes) > 1 else [],
            "guests": [g for g, box in self.guest_boxes.items() if box.isChecked()],
            "meal_style": style,
            "family_dishes": [d for d, button in self.dish_buttons.items()
                              if button.isChecked()] if style == FAMILY else [],
            "dish_skips": self._current_skips() if style == FAMILY else {},
        }


    def _update_meal_count_label(self, value):
        if value == 0:
            self.meals_value_label.setText("Choose number of meals")
        elif value == 1:
            self.meals_value_label.setText("1 meal")
        else:
            self.meals_value_label.setText(f"{value} meals")


    def _advance_from_meals(self):
        try:
            MealPlanValidator.validate_number_of_meals(self.meals_input.value())
        except ValueError as error:
            self._show_validation_error(str(error))
            return
        self._go_to_step(2)


    def _build_ingredients_step(self):
        page, layout = self._create_step(
            "What ingredients do you have at home?",
            "Enter ingredients separated by commas, or type 'none' if you don't have any.",
        )
        self.ingredients_input = QLineEdit()
        self.ingredients_input.setPlaceholderText("e.g. rice, eggs, garlic or none")
        self.ingredients_input.setMinimumHeight(48)
        self.ingredients_input.textChanged.connect(self._invalidate_ingredients)
        layout.addWidget(self.ingredients_input)

        hint = QLabel("Use letters, spaces, hyphens, and apostrophes in ingredient names.")
        hint.setObjectName("questionDescription")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        self._form_steps.addWidget(page)

        pantry_label = QLabel("Select ingredients from My Pantry to include:")
        pantry_label.setObjectName("questionDescription")
        layout.addWidget(pantry_label)

        self.pantry_checklist_area = QScrollArea()
        self.pantry_checklist_area.setObjectName("pantryChecklistArea")
        self.pantry_checklist_area.setWidgetResizable(True)
        self.pantry_checklist_area.setFrameShape(QFrame.Shape.NoFrame)
        self.pantry_checklist_area.setMaximumHeight(180)

        self.pantry_checklist_widget = QWidget()
        self.pantry_checklist_widget.setObjectName("pantryChecklistContent")
        self.pantry_checklist_layout = QVBoxLayout(self.pantry_checklist_widget)
        self.pantry_checklist_layout.setContentsMargins(0, 0, 0, 0)
        self.pantry_checklist_layout.setSpacing(6)
        self.pantry_checklist_area.setWidget(self.pantry_checklist_widget)
        layout.addWidget(self.pantry_checklist_area)

        self.pantry_checkboxes = []

        self._refresh_pantry_checklist()
        # becomes the generate button when the diet comes from the saved profile
        self.ingredients_next_button = self._add_navigation(
            layout, "Continue", self._advance_from_ingredients, previous_step=1)


    def _invalidate_ingredients(self, _text):
        self._validated_ingredients = None
        self._validated_ingredients_text = None


    def _get_ingredients(self):
        text = self.ingredients_input.text().strip()
        if self._validated_ingredients is not None and text == self._validated_ingredients_text:
            return list(self._validated_ingredients)

        # The original CLI uses this same parser. Keep its recognition rules.
        try:
            ingredients, unrecognized = parse_ingredients(text or "none")
        except ValueError as error:
            self._show_validation_error(str(error))
            return None

        for item in unrecognized:
            answer = QMessageBox.question(
                self,
                "Unrecognized Ingredient",
                f"'{item}' is not an ingredient we recognize. Keep it anyway?",
                QMessageBox.StandardButton.Yes
                | QMessageBox.StandardButton.No
                | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Yes,
            )
            if answer == QMessageBox.StandardButton.Cancel:
                return None
            if answer == QMessageBox.StandardButton.No:
                self._show_validation_error(
                    f"'{item}' was not kept. Please update your ingredient list and try again."
                )
                return None

        self._validated_ingredients = list(ingredients)
        self._validated_ingredients_text = text
        return list(ingredients)


    def _refresh_pantry_checklist(self):
        previous_selection = {
            self._pantry_item_selection_key(item): checkbox.isChecked()
            for item, checkbox in self.pantry_checkboxes
        }
        self._clear_pantry_checklist()

        if self._pantry_manager is None:
            self._show_pantry_checklist_status("Pantry is unavailable.")
            return

        try:
            self._pantry_manager.load()

            items = [
                item
                for item in self._pantry_manager.items
                if not item.is_expired()
            ]

        except Exception as error:
            self._show_pantry_checklist_status(f"Unable to load pantry: {error}")
            return

        if not items:
            self._show_pantry_checklist_status(
                "Your pantry has no usable ingredients."
            )
            return

        for item in items:
            amount = format_amount(item.quantity, item.unit)
            expiry = (
                item.expiry_date.isoformat()
                if item.expiry_date
                else "No expiry date"
            )
            checkbox = QCheckBox(
                f"{title_case(item.name)} ({amount}) - {expiry}"
            )
            checkbox.setObjectName("pantryIngredientCheck")
            checkbox.setChecked(
                previous_selection.get(
                    self._pantry_item_selection_key(item), True
                )
            )
            self.pantry_checklist_layout.addWidget(checkbox)
            self.pantry_checkboxes.append((item, checkbox))


    def _clear_pantry_checklist(self):
        while self.pantry_checklist_layout.count():
            layout_item = self.pantry_checklist_layout.takeAt(0)
            widget = layout_item.widget()
            if widget is not None:
                widget.deleteLater()
        self.pantry_checkboxes = []


    def _show_pantry_checklist_status(self, message):
        status = QLabel(message)
        status.setObjectName("pantryChecklistStatus")
        status.setWordWrap(True)
        self.pantry_checklist_layout.addWidget(status)


    @staticmethod
    def _pantry_item_selection_key(item):
        if item.item_id is not None:
            return ("id", item.item_id)
        return (
            "item",
            IngredientNameMatcher.normalise(item.name),
            item.unit,
            item.expiry_date,
        )


    def _merge_selected_pantry_ingredients(self, ingredients):
        merged = list(ingredients)
        included = {
            IngredientNameMatcher.normalise(name)
            for name in merged
        }
        for item, checkbox in self.pantry_checkboxes:
            name_key = IngredientNameMatcher.normalise(item.name)
            if checkbox.isChecked() and name_key not in included:
                merged.append(item.name)
                included.add(name_key)
        return merged


    def _save_new_ingredients(self, ingredient_names):
        if self._pantry_manager is None:
            return True
        try:
            self._pantry_manager.load()
        except Exception as error:
            QMessageBox.warning(
                self,
                "Pantry error",
                f"Could not load pantry:\n{error}",
            )
            return False

        for name in ingredient_names:
            name = name.strip()

            if not name:
                continue

            dialog = PantryItemDialog(name, parent=self)

            if dialog.exec() != QDialog.DialogCode.Accepted:
                return False

            try:
                item = dialog.get_item()
                self._pantry_manager.add_item(item)
            except (ValueError, TypeError, OSError) as error:
                QMessageBox.warning(
                    self,
                    "Could not save ingredient",
                    f"Could not save {name}:\n{error}",
                )
                return False

        self._refresh_pantry_checklist()
        return True


    def _advance_from_ingredients(self):
        # Existing ingredient parsing and validation
        ingredients = self._get_ingredients()

        if ingredients is None:
            return

        # NEW: Prompt for details and save new ingredients
        if not self._save_new_ingredients(ingredients):
            return

        # the diet and allergies come from the saved profile, so plan straight away;
        # the dietary step is only shown when no profile has been saved yet
        if self._has_saved_profile():
            self.generate_meal_plan()
        else:
            self._form_steps.setCurrentIndex(3)


    def _build_dietary_step(self):
        page, layout = self._create_step(
            "Any dietary requirements?",
            "Select all that apply. Choose at most one main diet: "
            "Vegetarian, Vegan or Pescatarian. Asked only because no diet is saved yet: "
            "your choice is saved and used for every plan. Allergies are set under "
            "Diet & Allergies in the sidebar.",
        )

        groups = [
            ("1. Main Diet — Choose up to one", ["vegetarian", "vegan", "pescatarian"]),
            ("2. Religious Dietary Requirements", ["halal", "kosher"]),
            ("3. Food Restrictions", ["gluten_free", "dairy_free", "egg_free"]),
        ]

        # QFrame + a separate heading avoids QGroupBox title/border overlap.
        # A scroll area prevents the last step from being clipped on smaller screens.
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        sections_widget = QWidget()
        sections_layout = QVBoxLayout(sections_widget)
        sections_layout.setContentsMargins(0, 4, 0, 4)
        sections_layout.setSpacing(16)

        for title, options in groups:
            section = QFrame()
            section.setObjectName("dietarySection")
            section.setStyleSheet("""
                QFrame#dietarySection {
                    background-color: #FFFDF7;
                    border: 2px solid #EFE3BF;
                    border-radius: 10px;
                }
                QFrame#dietarySection QLabel {
                    border: none;
                    background: transparent;
                }
            """)
            section_layout = QVBoxLayout(section)
            section_layout.setContentsMargins(16, 16, 16, 16)
            section_layout.setSpacing(12)

            heading = QLabel(title)
            heading.setObjectName("dietarySectionTitle")
            heading.setStyleSheet("font-size: 15px; font-weight: 600; color: #1F2937;")
            section_layout.addWidget(heading)

            grid = QGridLayout()
            grid.setContentsMargins(0, 0, 0, 0)
            grid.setHorizontalSpacing(12)
            grid.setVerticalSpacing(12)

            columns = len(options)
            for index, code in enumerate(options):
                button = QPushButton(self.DIETARY_OPTIONS[code])
                button.setCheckable(True)
                button.setObjectName("dietaryCard")
                button.setMinimumHeight(60)
                button.setStyleSheet("""
                    QPushButton#dietaryCard {
                        background-color: #FFFDF7;
                        color: #1F2937;
                        border: 2px solid #EFE3BF;
                        border-radius: 8px;
                        padding: 10px;
                        font-size: 14px;
                    }
                    QPushButton#dietaryCard:hover {
                        background-color: #FFF7ED;
                        border: 2px solid #EA580C;
                    }
                    QPushButton#dietaryCard:checked {
                        background-color: #FFEDD5;
                        color: #9A3412;
                        border: 2px solid #EA580C;
                        font-weight: 600;
                    }
                """)
                grid.addWidget(button, index // columns, index % columns)
                grid.setColumnStretch(index % columns, 1)
                self.dietary_buttons[code] = button
                # Capture the code; QPushButton.clicked otherwise supplies a bool.
                button.clicked.connect(
                    lambda checked=False, selected_code=code:
                        self._update_dietary_selection(selected_code)
                )

            section_layout.addLayout(grid)
            sections_layout.addWidget(section)

        sections_layout.addStretch()
        scroll.setWidget(sections_widget)
        layout.addWidget(scroll, 1)

        self.no_restrictions_button = QPushButton("No dietary restrictions")
        self.no_restrictions_button.setObjectName("dietaryCard")
        self.no_restrictions_button.setCheckable(True)
        self.no_restrictions_button.setChecked(True)
        self.no_restrictions_button.setMinimumHeight(48)
        self.no_restrictions_button.setStyleSheet("""
            QPushButton#dietaryCard {
                background-color: #FFFDF7;
                color: #1F2937;
                border: 2px solid #EFE3BF;
                border-radius: 8px;
                padding: 10px;
            }
            QPushButton#dietaryCard:checked {
                background-color: #FFEDD5;
                color: #9A3412;
                border: 2px solid #EA580C;
                font-weight: 600;
            }
        """)
        self.no_restrictions_button.clicked.connect(self._select_no_restrictions)
        layout.addWidget(self.no_restrictions_button)

        self.generate_button = QPushButton("Generate Meal Plan")
        self._add_navigation(
            layout, "Generate Meal Plan", self.generate_meal_plan,
            previous_step=2, next_button=self.generate_button,
        )
        self._form_steps.addWidget(page)


    def _select_no_restrictions(self):
        self.no_restrictions_button.setChecked(True)
        for button in self.dietary_buttons.values():
            button.setChecked(False)
        self.status_label.clear()


    def _update_dietary_selection(self, selected_code):
        if (selected_code in MealPlanValidator.MAIN_DIETS
                and self.dietary_buttons[selected_code].isChecked()):
            for code in MealPlanValidator.MAIN_DIETS:
                if code != selected_code and code in self.dietary_buttons:
                    self.dietary_buttons[code].setChecked(False)

        has_selection = any(
            button.isChecked() for button in self.dietary_buttons.values()
        )
        self.no_restrictions_button.setChecked(not has_selection)
        self.status_label.clear()


    def _get_dietary_requirements(self):
        selected = [
            code for code, button in self.dietary_buttons.items()
            if button.isChecked()
        ]
        MealPlanValidator.validate_dietary_requirements(selected)
        return selected


    def _go_to_step(self, index):
        self.status_label.clear()
        self._form_steps.setCurrentIndex(index)


    def _update_progress(self, index):
        total = getattr(self, "_total_steps", 4)
        self.step_label.setText(f"Step {index + 1} of {total}")
        self.step_progress.setValue(index + 1)


    # with a saved profile the form has 3 steps (budget, meals, ingredients) and the
    # ingredients step plans straight away; without one, a 4th step asks for the diet
    def _sync_diet_step(self):
        has_profile = self._has_saved_profile()
        self._total_steps = 3 if has_profile else 4
        self.step_progress.setRange(0, self._total_steps)
        self.ingredients_next_button.setText(
            self.generate_button.text() if has_profile else "Continue")
        self._update_progress(self._form_steps.currentIndex())


    # the last form step: generating happens from here
    def _last_step(self):
        return 2 if self._has_saved_profile() else 3


    def _show_validation_error(self, message):
        self.status_label.setText(message)


