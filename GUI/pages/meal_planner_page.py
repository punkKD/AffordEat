import sqlite3

from PySide6.QtCore import QTimer


from PySide6.QtWidgets import (
    QWidget, QVBoxLayout,
    QStackedWidget,
    QMessageBox
)
from GUI.components.app_message_box import AppMessageBox
from GUI.components.loading_panel import (CHEF_SWITCH_MESSAGES, MEAL_PLAN_MESSAGES,
                                          PRESENTING_MESSAGE)
from GUI.workers.meal_plan_worker import MealPlanWorker
from Meals.meal_plan_request import BUDGET_MODES, MealPlanRequest
from Meals.meal_plan_validator import MealPlanValidator


from GUI.pages.planning_mode_page import PlanningModeMixin
from GUI.pages.meal_form_page import MealFormMixin
from GUI.pages.meal_results_page import MealResultsMixin
from GUI.styles.apply_theme import apply_theme
class MealPlannerPage(PlanningModeMixin, MealFormMixin, MealResultsMixin, QWidget):
    DIETARY_OPTIONS = MealPlanValidator.DIETARY_OPTIONS
    MODE_PAGE = 0
    ONE_SENTENCE_PAGE = 1
    FORM_PAGE = 2
    RESULTS_PAGE = 3
    RECIPE_PAGE = 4

    def __init__(
        self,
        meal_plan_service,
        pantry_manager=None,
        data_manager=None,
        prompt_parser=None,
        meal_swapper=None,
        profile_store=None,
        recipe_store=None,
        price_store=None,
        members=None,
        guests=None,
        receipt_reader=None,
    ):
        super().__init__()
        # [(user id, name, is me)] for "Who's eating?"; None when there's no household
        self._members = members
        self._known_eaters = set()
        # the household's saved guests (Profile/guest_store.py), unticked to start with
        self._guests = guests
        self._meal_plan_service = meal_plan_service
        self._pantry_manager = pantry_manager
        self._data_manager = data_manager
        self._prompt_parser = prompt_parser
        self._meal_swapper = meal_swapper
        self._profile_store = profile_store   # saved diet and allergies
        self._recipe_store = recipe_store     # My Recipes
        self._price_store = price_store       # prices the user corrected
        self._receipt_reader = receipt_reader  # receipt photos (Prices/receipts.py)
        self._use_saved_recipes = False       # plan from My Recipes instead of the AI
        self._worker = None
        self._parser_worker = None
        self._current_meal_plan = None
        self._plan_saved = False
        self._request_budget = None
        self._validated_ingredients = None
        self._validated_ingredients_text = None
        self._confirm_one_sentence_request = False
        self._one_sentence_errors = []
        self._sentence_read = False       # the one-sentence reader already deciphered it
        self._presenting = False          # showing "Presenting your dishes…"
        self._bought = {}                 # shopping-list name -> expiry of the pack added
        self._plan_id = None              # the saved plan's id in the history

        self._stack = QStackedWidget()
        self._form_steps = QStackedWidget()
        self._form_steps.setObjectName("formSteps")
        self.dietary_buttons = {}

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(32, 28, 32, 28)
        main_layout.addWidget(self._stack)

        self._build_mode_selection()
        self._build_one_sentence_input()
        self._build_form()
        self._build_results()
        apply_theme(self)
        self._restore_current_plan()


    def generate_meal_plan(self):
        if self.is_generating:
            return
        try:
            budget = self._read_budget()
        except ValueError as error:
            self._stack.setCurrentIndex(self.FORM_PAGE)
            self._go_to_step(0)
            self._show_validation_error(str(error))
            return

        meals = self.meals_input.value()
        try:
            MealPlanValidator.validate_number_of_meals(meals)
        except ValueError as error:
            self._stack.setCurrentIndex(self.FORM_PAGE)
            self._go_to_step(1)
            self._show_validation_error(str(error))
            return

        ingredients = self._get_ingredients()
        if ingredients is None:
            self._stack.setCurrentIndex(self.FORM_PAGE)
            self._form_steps.setCurrentIndex(2)
            return

        ingredients = self._merge_selected_pantry_ingredients(ingredients)

        # the diet and allergies come from the saved profile (Diet & Allergies page);
        # the dietary step is only used when no profile has been saved yet
        profile = self._saved_profile()
        if profile is not None:
            dietary_requirements = profile.dietary_requirements
        else:
            try:
                dietary_requirements = self._get_dietary_requirements()
            except ValueError as error:
                self._stack.setCurrentIndex(self.FORM_PAGE)
                self._go_to_step(3)
                self._show_validation_error(str(error))
                return

        request = MealPlanRequest(budget, meals, ingredients, dietary_requirements,
                                  budget_mode=self._read_budget_mode(),
                                  **self._read_family())
        if self._confirm_one_sentence_request:
            answer = AppMessageBox.question(
                self,
                "Confirm meal plan details",
                self._format_request_summary(request),
                QMessageBox.StandardButton.Yes
                | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.Yes,
                labels={QMessageBox.StandardButton.Yes: "Yes, plan it", QMessageBox.StandardButton.No: "Let me change something"},
            )
            if answer != QMessageBox.StandardButton.Yes:
                self._one_sentence_errors = []
                self.status_label.setText(
                    "Review or update your preferences, then generate the plan."
                )
                return
            self._confirm_one_sentence_request = False

        # no profile yet: the diet chosen here starts one, used for every later plan
        if profile is None:
            self._remember_dietary_requirements(dietary_requirements)
        self._start_generation(request)


    def _format_request_summary(self, request):
        ingredients = ", ".join(request.ingredients_at_home) or "None"
        dietary = ", ".join(
            self.DIETARY_OPTIONS.get(code, code)
            for code in request.dietary_requirements
        ) or "None"
        return (
            "Please confirm these details:\n\n"
            f"Weekly budget: ${request.budget:.2f} SGD "
            f"({BUDGET_MODES[request.budget_mode][0].lower()})\n"
            f"Number of meals: {request.number_of_meals}\n"
            f"Ingredients at home: {ingredients}\n"
            f"Dietary requirements: {dietary}\n"
            f"Allergies: {self._saved_allergies_text()}\n"
            "(Diet and allergies come from Diet & Allergies in the sidebar.)"
            + (
                "\n\nNote: " + " ".join(self._one_sentence_errors)
                if self._one_sentence_errors
                else ""
            )
        )


    # ---------- saved diet and allergies ----------

    def _saved_profile(self):
        if self._profile_store is None:
            return None
        try:
            return self._profile_store.load()
        except sqlite3.Error:
            return None

    def _has_saved_profile(self):
        return self._saved_profile() is not None

    # used to pre-fill the dietary step
    def _saved_dietary_requirements(self):
        profile = self._saved_profile()
        return profile.dietary_requirements if profile is not None else []

    def _saved_allergies_text(self):
        profile = self._saved_profile()
        return profile.describe_allergies() if profile is not None else "No allergies"

    # a person may have joined the household since the page was built
    def showEvent(self, event):
        self._refresh_eaters()
        super().showEvent(event)

    def _remember_dietary_requirements(self, dietary_requirements):
        if self._profile_store is None:
            return
        profile = self._saved_profile()
        if profile is not None and profile.dietary_requirements == dietary_requirements:
            return
        updated = (profile or self._profile_store.load_or_blank()).with_dietary_requirements(
            dietary_requirements)
        try:
            self._profile_store.save(updated)
        except sqlite3.Error as error:
            QMessageBox.warning(self, "Diet not saved",
                                f"Your diet could not be saved for next time: {error}")


    def _start_generation(self, request):
        self._request_budget = request.budget
        self._mock_mode_active = False
        if self._use_saved_recipes:
            self._plan_from_saved_recipes(request)
            return
        self.generate_button.setEnabled(False)
        self.ingredients_next_button.setEnabled(False)
        self.status_label.clear()
        # a one-sentence request was already "deciphered" while it was read
        self.plan_loading.start(MEAL_PLAN_MESSAGES[1:] if self._sentence_read
                                else MEAL_PLAN_MESSAGES)
        self._sentence_read = False

        self._worker = MealPlanWorker(
            self._meal_plan_service,
            request,
            persist=False,
        )
        self._worker.plan_ready.connect(self._present_plan)
        self._worker.switched.connect(
            lambda _failed, _next: self.plan_loading.play(CHEF_SWITCH_MESSAGES))
        self._worker.failed.connect(self._show_error)
        self._worker.finished.connect(self._generation_finished)
        self._worker.start()


    # the AI has replied: a moment for "Presenting your dishes…", then the plan
    def _present_plan(self, meal_plan):
        self._presenting = True
        self.plan_loading.finish(PRESENTING_MESSAGE)
        QTimer.singleShot(900, lambda: self._finish_presenting(meal_plan))


    def _finish_presenting(self, meal_plan):
        self._presenting = False
        self._end_loading()
        self._show_plan(meal_plan)


    def _end_loading(self):
        self.plan_loading.stop()
        self.generate_button.setEnabled(True)
        self.ingredients_next_button.setEnabled(True)


    # no AI: the business rules choose from My Recipes, so this is instant
    def _plan_from_saved_recipes(self, request):
        try:
            recipes = self._all_recipes()
            plan = self._meal_plan_service.generate_plan_from_saved(
                request, recipes, persist=False)
        except (RuntimeError, ValueError, sqlite3.Error) as error:
            self._show_error(str(error))
            return
        self._show_plan(plan)


    # every recipe in the library, favourites first
    def _all_recipes(self):
        if self._recipe_store is None:
            return []
        favourites = self._recipe_store.list()
        names = {recipe.name.lower() for recipe in favourites}
        return favourites + [recipe for recipe in self._recipe_store.library()
                             if recipe.name.lower() not in names]


    def _show_error(self, message):
        self._end_loading()
        self.status_label.setText("Could not generate the meal plan.")
        QMessageBox.critical(self, "Meal Plan Error", message)


    def _generation_finished(self):
        self._worker = None


    @property
    def is_generating(self):
        return (self._worker is not None and self._worker.isRunning()) or self._presenting


    @property
    def is_parsing(self):
        return self._parser_worker is not None and self._parser_worker.isRunning()


    @property
    def is_busy(self):
        return self.is_generating or self.is_parsing


    @property
    def has_unsaved_plan(self):
        return self._current_meal_plan is not None and not self._plan_saved


