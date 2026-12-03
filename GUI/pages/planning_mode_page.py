import sqlite3

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QFrame,
    QMessageBox, QTextEdit
)

from GUI.components.loading_panel import LoadingPanel, READ_REQUEST_MESSAGES
from GUI.workers.prompt_parser_worker import PromptParserWorker
from GUI.components.app_message_box import AppMessageBox


class PlanningModeMixin:
    def _build_mode_selection(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setSpacing(18)

        title = QLabel("Plan Your Meals")
        title.setObjectName("pageTitle")
        layout.addWidget(title)

        subtitle = QLabel(
            "Choose how you would like to provide your meal-planning preferences."
        )
        subtitle.setObjectName("subtitle")
        subtitle.setWordWrap(True)
        layout.addWidget(subtitle)

        card = QFrame()
        card.setObjectName("dashboardCard")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(30, 30, 30, 30)
        card_layout.setSpacing(16)

        self.step_by_step_button = QPushButton("Plan step by step")
        self.step_by_step_button.setObjectName("greenButton")
        self.step_by_step_button.setMinimumHeight(52)
        self.step_by_step_button.clicked.connect(lambda: self._choose_source(False))
        card_layout.addWidget(self.step_by_step_button)

        self.one_sentence_button = QPushButton("Describe your plan in one sentence")
        self.one_sentence_button.setObjectName("secondaryButton")
        self.one_sentence_button.setMinimumHeight(52)
        self.one_sentence_button.clicked.connect(self._choose_one_sentence)
        card_layout.addWidget(self.one_sentence_button)

        self.saved_recipes_button = QPushButton("Plan from My Recipes (no AI)")
        self.saved_recipes_button.setObjectName("secondaryButton")
        self.saved_recipes_button.setMinimumHeight(52)
        self.saved_recipes_button.setToolTip(
            "Instant and works offline: picks the cheapest of all your recipes "
            "that fit your budget, diet, allergies and kitchen.")
        self.saved_recipes_button.clicked.connect(lambda: self._choose_source(True))
        card_layout.addWidget(self.saved_recipes_button)

        self.past_plan_button = QPushButton("Cook a past plan again")
        self.past_plan_button.setObjectName("linkButton")
        self.past_plan_button.setToolTip("Pick a plan you saved before; it comes back with "
                                         "your latest prices")
        self.past_plan_button.clicked.connect(self.open_past_plans)
        card_layout.addWidget(self.past_plan_button, alignment=Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(card)
        layout.addStretch()
        self._stack.addWidget(page)


    # step-by-step form, either for the AI or for planning from My Recipes
    def _choose_source(self, use_saved_recipes):
        if use_saved_recipes:
            try:
                count = self._recipe_store.library_count() if self._recipe_store else 0
            except sqlite3.Error:
                count = 0
            if not count:
                QMessageBox.information(
                    self, "No recipes yet",
                    "Make a meal plan with the AI first. Its recipes are kept in "
                    "My Recipes, and then you can plan from them without the AI.")
                return
        self._use_saved_recipes = use_saved_recipes
        self._show_plan_source()
        self._choose_step_by_step()

    # the form says where the meals will come from
    def _show_plan_source(self):
        if self._use_saved_recipes:
            self.form_subtitle.setText("Planning from My Recipes: no AI needed. The cheapest "
                                       "of all your recipes that fit you are chosen.")
            self.generate_button.setText("Plan From My Recipes")
        else:
            self.form_subtitle.setText(
                "Tell us your preferences to create your personalized meal plan.")
            self.generate_button.setText("Generate Meal Plan")
        self._sync_diet_step()


    def _choose_one_sentence(self):
        self._use_saved_recipes = False
        self._show_plan_source()
        self._offer_last_plan_sentence()
        self._stack.setCurrentIndex(self.ONE_SENTENCE_PAGE)

    # the latest plan's inputs written as one sentence the app can read without the AI,
    # e.g. "$50 for 4 meals. I have rice, eggs, garlic."
    @staticmethod
    def _plan_sentence(request):
        meals = "meal" if request.number_of_meals == 1 else "meals"
        sentence = f"${request.budget:g} for {request.number_of_meals} {meals}."
        if request.ingredients_at_home:
            sentence += " I have " + ", ".join(request.ingredients_at_home) + "."
        return sentence

    # one-sentence planning can reuse the latest plan too: a button fills in its inputs,
    # which the user can still edit before reviewing
    def _offer_last_plan_sentence(self):
        self._last_plan_sentence = None
        self.reuse_sentence_button.hide()
        if self._data_manager is None:
            return
        try:
            past_data = self._data_manager.get_past_data()
            if past_data is not None:
                self._last_plan_sentence = self._plan_sentence(past_data.to_request())
        except (OSError, RuntimeError, ValueError, KeyError, TypeError, sqlite3.Error):
            return
        if self._last_plan_sentence:
            self.reuse_sentence_button.setText(
                f"↺  Reuse my latest plan: {self._last_plan_sentence}")
            self.reuse_sentence_button.show()

    def _use_last_plan_sentence(self):
        if self._last_plan_sentence:
            self.one_sentence_input.setPlainText(self._last_plan_sentence)
            self.one_sentence_input.setFocus()
            self.one_sentence_status.clear()


    def _build_one_sentence_input(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setSpacing(16)

        title = QLabel("Describe Your Meal Plan")
        title.setObjectName("pageTitle")
        layout.addWidget(title)

        description = QLabel(
            "Include your weekly budget and how many meals you need. "
            "You can also mention ingredients at home. Your diet and allergies "
            "come from Diet & Allergies, so you don't need to repeat them."
        )
        description.setObjectName("subtitle")
        description.setWordWrap(True)
        layout.addWidget(description)

        self.one_sentence_input = QTextEdit()
        self.one_sentence_input.setPlaceholderText(
            "For example: I have $40 for 5 dinners and I already have eggs and rice."
        )
        self.one_sentence_input.setMinimumHeight(140)
        layout.addWidget(self.one_sentence_input)

        self._last_plan_sentence = None
        self.reuse_sentence_button = QPushButton()
        self.reuse_sentence_button.setObjectName("linkButton")
        self.reuse_sentence_button.setToolTip("Fills in the budget, number of meals and "
                                              "ingredients of your latest saved plan")
        self.reuse_sentence_button.clicked.connect(self._use_last_plan_sentence)
        self.reuse_sentence_button.hide()
        layout.addWidget(self.reuse_sentence_button, alignment=Qt.AlignmentFlag.AlignLeft)

        self.one_sentence_status = QLabel()
        self.one_sentence_status.setObjectName("formError")
        self.one_sentence_status.setWordWrap(True)
        layout.addWidget(self.one_sentence_status)
        self.read_loading = LoadingPanel()
        layout.addWidget(self.read_loading)

        navigation = QHBoxLayout()
        back_button = QPushButton("Back")
        back_button.setObjectName("secondaryButton")
        back_button.clicked.connect(
            lambda: self._stack.setCurrentIndex(self.MODE_PAGE)
        )
        navigation.addWidget(back_button)
        navigation.addStretch()

        self.parse_message_button = QPushButton("Review Message")
        self.parse_message_button.setObjectName("greenButton")
        self.parse_message_button.clicked.connect(self._parse_one_sentence)
        navigation.addWidget(self.parse_message_button)
        layout.addLayout(navigation)
        layout.addStretch()
        self._stack.addWidget(page)


    def _choose_step_by_step(self):
        self._clear_form()
        if self._data_manager is not None:
            try:
                past_data = self._data_manager.get_past_data()
            except (OSError, RuntimeError, ValueError, sqlite3.Error) as error:
                AppMessageBox.warning(
                    self,
                    "Previous plan unavailable",
                    f"The latest saved plan could not be loaded:\n{error}\n\n"
                    "You can continue with new inputs.",
                )
                past_data = None

            if past_data is not None:
                answer = AppMessageBox.question(
                    self,
                    "Reuse latest plan?",
                    "A previous meal plan is available. Would you like to reuse "
                    "its budget, number of meals and ingredients?",
                    QMessageBox.StandardButton.Yes
                    | QMessageBox.StandardButton.No
                    | QMessageBox.StandardButton.Cancel,
                    QMessageBox.StandardButton.Yes,
                )
                if answer == QMessageBox.StandardButton.Cancel:
                    return
                if answer == QMessageBox.StandardButton.Yes:
                    try:
                        self._fill_form(past_data.to_request())
                    except (KeyError, TypeError, ValueError) as error:
                        QMessageBox.warning(
                            self,
                            "Previous plan unavailable",
                            f"The saved inputs could not be reused:\n{error}",
                        )
                        self._clear_form()

        self._confirm_one_sentence_request = False
        self._stack.setCurrentIndex(self.FORM_PAGE)
        self._go_to_step(0)


    def _parse_one_sentence(self):
        if self.is_parsing:
            return
        if self._prompt_parser is None:
            self.one_sentence_status.setText(
                "One-sentence planning is not available right now."
            )
            return
        message = self.one_sentence_input.toPlainText().strip()
        if not message:
            self.one_sentence_status.setText("Enter a description to continue.")
            return

        self.parse_message_button.setEnabled(False)
        self.one_sentence_status.clear()
        self.read_loading.start(READ_REQUEST_MESSAGES)
        self._sentence_read = True
        self._parser_worker = PromptParserWorker(self._prompt_parser, message)
        self._parser_worker.parsed.connect(self._handle_parsed_message)
        self._parser_worker.failed.connect(self._handle_parse_error)
        self._parser_worker.finished.connect(self._parsing_finished)
        self._parser_worker.start()


    def _handle_parsed_message(self, draft, missing_fields, errors):
        self.one_sentence_status.clear()
        try:
            request_values = {
                "budget": draft.get("budget"),
                "number_of_meals": draft.get("number_of_meals"),
                "ingredients_at_home": draft.get("ingredients_at_home") or [],
                # always the saved diet; a diet in the message is only used to pre-fill
                # the dietary step when no profile has been saved yet
                "dietary_requirements": (self._saved_dietary_requirements()
                                         if self._has_saved_profile()
                                         else draft.get("dietary_requirements") or []),
            }
            self._fill_form_values(request_values)
        except (TypeError, ValueError) as error:
            self._handle_parse_error(str(error))
            return

        self._confirm_one_sentence_request = True
        self._one_sentence_errors = list(errors.values())
        self._stack.setCurrentIndex(self.FORM_PAGE)

        if missing_fields:
            first_missing = (
                0 if "budget" in missing_fields
                else 1 if "number_of_meals" in missing_fields
                else 0
            )
            self._go_to_step(first_missing)
            messages = list(self._one_sentence_errors)
            messages.append(
                "Please complete the missing required details, then review your plan."
            )
            self.status_label.setText(" ".join(messages))
            return

        self._go_to_step(self._last_step())
        self.generate_meal_plan()


    def _handle_parse_error(self, message):
        self.one_sentence_status.setText(
            f"Could not read your request: {message}"
        )
        QMessageBox.warning(
            self,
            "Could not read request",
            message,
        )


    def _parsing_finished(self):
        self.read_loading.stop()
        self.parse_message_button.setEnabled(True)
        self._parser_worker = None


