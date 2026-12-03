from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QHBoxLayout,
    QVBoxLayout, QPushButton, QLabel,
    QFrame, QStackedWidget, QMessageBox
)
from GUI.components.app_message_box import AppMessageBox
from GUI.pages.dashboard_page import DashboardPage
from GUI.pages.household_page import HouseholdPage
from GUI.pages.kitchen_page import KitchenPage
from GUI.pages.meal_planner_page import MealPlannerPage
from GUI.pages.my_recipes_page import MyRecipesPage
from GUI.pages.pantry_page import PantryPage
from GUI.pages.profile_page import ProfilePage
from GUI.pages.scan_item_page import ScanItemPage
from GUI.pages.welcome_page import STEPS as SETUP_STEPS, WelcomePage
from Profile.first_run import finish_setup, steps_with_data
from Accounts import session
from Data.backups import Backups
from app_context import build_app_context, use_desktop_person
from Meals.servings import format_amount
from GUI.components.text import title_case


class MainWindow(QMainWindow):
    def __init__(self, context=None):
        super().__init__()

        self.setWindowTitle("AffordEat")
        self.resize(1200, 750)
        self.setMinimumSize(850, 550)

        self.pages = {}
        self.nav_buttons = {}

        # every service is built in app_context.py
        context = context or build_app_context()
        use_desktop_person(context)     # everything is for the person using this computer
        self.__context = context
        self.context = context
        self.__reloading = False        # closing only to reopen for another person
        self.next_window = None
        self.pantry_manager = context.pantry_manager
        self.__profile_store = context.profile_store
        self.__meal_plan_service = context.meal_plan_service
        self.__appliance_store = context.appliance_store
        self.__onboarding = False       # first run: the Getting started page is open
        self.__visited = set()          # setup pages opened during it


        central = QWidget()
        self.setCentralWidget(central)

        main_layout = QHBoxLayout(central)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # Sidebar
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(280)

        sidebar_layout = QVBoxLayout(sidebar)
        sidebar_layout.setContentsMargins(16, 24, 16, 24)
        sidebar_layout.setSpacing(10)

        logo = QLabel("🛒  AffordEat")
        logo.setObjectName("logo")
        sidebar_layout.addWidget(logo)

        sidebar_layout.addSpacing(30)

        menu_items = [
            ("dashboard", "▦  Dashboard"),
            ("plan_meals", "♜  Plan Meals"),
            ("scan_items", "▣  Scan Items"),
            ("my_pantry", "☷  My Pantry"),
            ("my_recipes", "♨  My Recipes"),
            ("kitchen", "⌂  My Kitchen"),
            ("profile", "♥  Diet && Allergies"),
            ("household", "☺  Household"),
        ]

        for page_id, label in menu_items:
            button = QPushButton(label)
            button.setObjectName("navButton")
            button.setCheckable(True)
            button.setMinimumHeight(50)

            button.clicked.connect(
                lambda checked=False, p=page_id:
                self.show_page(p)
            )

            sidebar_layout.addWidget(button)
            self.nav_buttons[page_id] = button

        sidebar_layout.addStretch()

        exit_button = QPushButton("⇥  Exit")
        exit_button.setObjectName("navButton")
        exit_button.setMinimumHeight(50)
        exit_button.clicked.connect(self.close)
        sidebar_layout.addWidget(exit_button)

        main_layout.addWidget(sidebar)

        # Main content area, with a bar back to Getting started on the first run
        content = QWidget()
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(0)
        content_layout.addWidget(self.__build_setup_bar())
        self.stack = QStackedWidget()
        self.stack.setObjectName("contentArea")
        content_layout.addWidget(self.stack, 1)
        main_layout.addWidget(content, 1)

        # Dashboard page
        dashboard = DashboardPage(self.pantry_manager, context.recipe_store,
                                  context.data_manager)
        dashboard.navigate.connect(self.show_page)
        self.add_page("dashboard", dashboard)

        self.__meal_planner_page = MealPlannerPage(
            self.__meal_plan_service,
            self.pantry_manager,
            context.data_manager,
            context.prompt_parser,
            context.meal_swapper,
            profile_store=self.__profile_store,
            recipe_store=context.recipe_store,
            price_store=context.price_store,
            members=lambda: [(m.id, m.name, m.id == session.user_id())
                             for m in context.account_store.members(session.household_id())],
            guests=context.guest_store.list,
            receipt_reader=context.receipt_reader,
        )
        self.__pantry_page = PantryPage(self.pantry_manager)
        self.__scan_item_page = ScanItemPage(
            self.pantry_manager, context.scanner, context.annotator,
            barcode_store=context.barcode_store,
            open_receipt=self.__meal_planner_page.scan_receipt)
        self.add_page("my_pantry", self.__pantry_page)
        self.add_page("plan_meals", self.__meal_planner_page)
        self.add_page("scan_items", self.__scan_item_page)
        self.__my_recipes_page = MyRecipesPage(context.recipe_store,
                                               check=self.__meal_plan_service.warnings_for,
                                               pantry_manager=self.pantry_manager,
                                               price_store=context.price_store,
                                               importer=context.recipe_importer)
        self.__my_recipes_page.navigate.connect(self.__plan_from_saved_recipes)
        self.add_page("my_recipes", self.__my_recipes_page)
        self.__profile_page = ProfilePage(self.__profile_store, self.pantry_manager)
        self.__profile_page.navigate.connect(self.show_page)
        self.add_page("profile", self.__profile_page)
        self.__kitchen_page = KitchenPage(
            self.__profile_store, context.appliance_store, context.appliance_lookup)
        self.__kitchen_page.navigate.connect(self.show_page)
        self.add_page("kitchen", self.__kitchen_page)
        self.__household_page = HouseholdPage(
            context.account_store, context.recipe_store, self.__profile_store,
            can_change=self.__why_not_switch, backups=Backups(context.paths.data_dir),
            price_store=context.price_store, catalogue=context.catalogue)
        self.__household_page.person_changed.connect(self.__reload_for_person)
        self.add_page("household", self.__household_page)
        self.__welcome_page = WelcomePage()
        self.__welcome_page.navigate.connect(self.show_page)
        self.__welcome_page.finished.connect(self.__finish_onboarding)
        self.add_page("welcome", self.__welcome_page)

        self.apply_styles()
        self.show_page("dashboard")

        # first launch: three Getting started cards (diet, kitchen, pantry)
        if self.__profile_store.load() is None:
            self.__onboarding = True
            self.show_page("welcome")
        else:
            # rule 13: once the window is open, ask once about items that have expired
            QTimer.singleShot(0, self.check_expired_items)

    # asks once about each pantry item that expired since the last check: remove it,
    # or keep it and never be reminded about it again. Closing the box asks next time
    def check_expired_items(self):
        try:
            expired = self.pantry_manager.get_newly_expired()
        except Exception:
            return
        for item in expired:
            quantity = format_amount(item.quantity, item.unit)
            answer = AppMessageBox.question(
                self, "Expired pantry item",
                f"{title_case(item.name)} ({quantity}) expired on "
                f"{item.expiry_date.strftime('%d %b %Y')}. Remove it from your pantry?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
                | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Yes,
                labels={QMessageBox.StandardButton.Yes: "Remove it",
                        QMessageBox.StandardButton.No: "Keep it",
                        QMessageBox.StandardButton.Cancel: "Ask me later"})
            if answer == QMessageBox.StandardButton.Yes:
                self.pantry_manager.remove_item_by_id(item.item_id)
            elif answer == QMessageBox.StandardButton.No:
                self.pantry_manager.mark_notified(item)
            else:
                break
        if expired and self.stack.currentWidget() is self.__pantry_page:
            self.__pantry_page.refresh()

    # ---------- another person or household ----------

    # "" when every page can be reloaded for someone else, else what to finish first
    def __why_not_switch(self):
        if (self.__scan_item_page.is_busy or self.__kitchen_page.is_busy
                or self.__meal_planner_page.is_busy):
            return "Please wait for the scan, lookup or meal plan to finish first."
        if self.__meal_planner_page.has_unsaved_plan:
            return ("Save or discard the meal plan you're making first (Plan Meals), so it "
                    "isn't lost.")
        return ""

    # every page shows the new person's or household's things: a fresh window
    def __reload_for_person(self):
        window = MainWindow(self.__context)
        window.setGeometry(self.geometry())
        if self.isMaximized():
            window.showMaximized()
        else:
            window.show()
        if not window.is_onboarding:
            window.show_page("household")
        self.next_window = window
        self.__reloading = True
        self.close()

    @property
    def is_onboarding(self):
        return self.__onboarding

    def closeEvent(self, event):
        if self.__reloading:            # the AI and stores carry on in the new window
            super().closeEvent(event)
            return
        if self.__scan_item_page.is_busy:
            QMessageBox.information(
                self,
                "Image scan in progress",
                "Please wait for the image scan to finish before closing.",
            )
            event.ignore()
            return
        if self.__kitchen_page.is_busy:
            QMessageBox.information(
                self,
                "Appliance lookup in progress",
                "Please wait for the appliance lookup to finish before closing.",
            )
            event.ignore()
            return
        if self.__meal_planner_page.is_busy:
            QMessageBox.information(
                self,
                "Planning request in progress",
                "Please wait for the current planning task to finish before closing.",
            )
            event.ignore()
            return
        if self.__meal_planner_page.has_unsaved_plan:
            answer = QMessageBox.question(
                self,
                "Unsaved meal plan",
                "Would you like to save your final meal plan before closing?",
                QMessageBox.StandardButton.Yes
                | QMessageBox.StandardButton.No
                | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Yes,
            )
            if answer == QMessageBox.StandardButton.Cancel:
                event.ignore()
                return
            if (
                answer == QMessageBox.StandardButton.Yes
                and not self.__meal_planner_page.save_current_plan()
            ):
                event.ignore()
                return
        self.__meal_plan_service.close()
        super().closeEvent(event)

    def add_page(self, page_id, widget):
        self.pages[page_id] = widget
        self.stack.addWidget(widget)

    def show_page(self, page_id):
        if page_id not in self.pages:
            return

        self.stack.setCurrentWidget(self.pages[page_id])
        page = self.pages[page_id]
        if isinstance(page, (DashboardPage, PantryPage, ProfilePage, MyRecipesPage,
                             KitchenPage, HouseholdPage)):
            page.refresh()
        elif page is self.__meal_planner_page:
            page.sync_saved_recipes()

        for name, button in self.nav_buttons.items():
            button.setChecked(name == page_id)

        if self.__onboarding:
            self.__visited.add(page_id)
            if page is self.__welcome_page:
                page.set_done(self.__setup_done())
        self.setup_bar.setVisible(self.__onboarding and page is not self.__welcome_page)

    # ---------- first run ----------

    def __build_setup_bar(self):
        self.setup_bar = QFrame()
        self.setup_bar.setObjectName("setupBar")
        layout = QHBoxLayout(self.setup_bar)
        layout.setContentsMargins(24, 10, 24, 10)
        text = QLabel("Getting started: set this up, then go back for the next step.")
        text.setObjectName("setupBarText")
        layout.addWidget(text, 1)
        back = QPushButton("←  Back to getting started")
        back.setObjectName("setupBarButton")
        back.clicked.connect(lambda: self.show_page("welcome"))
        layout.addWidget(back)
        self.setup_bar.hide()
        return self.setup_bar

    # a step is done once its page was opened (no restrictions is a valid answer),
    # or when it already holds something
    def __setup_done(self):
        has_data = steps_with_data(self.__profile_store, self.__appliance_store,
                                   self.pantry_manager)
        return {page: page in self.__visited or has_data[page]
                for page, *_ in SETUP_STEPS}

    # saves a profile (even an empty one), so Getting started isn't shown again
    def __finish_onboarding(self):
        try:
            finish_setup(self.__profile_store)
        except Exception as error:
            QMessageBox.warning(self, "Setup not saved",
                                f"Your setup could not be saved: {error}")
        self.__onboarding = False
        self.show_page("dashboard")

    # "Plan from my recipes" on My Recipes: the planner's form, planning without the AI
    def __plan_from_saved_recipes(self, _page_id=None):
        if self.__meal_planner_page.is_busy:
            self.show_page("plan_meals")
            return
        self.show_page("plan_meals")
        self.__meal_planner_page._choose_source(True)

    def apply_styles(self):
        stylesheet_path = (
            Path(__file__).resolve().parent
            / "styles"
            / "main.qss"
        )

        if not stylesheet_path.exists():
            raise FileNotFoundError(
                f"Stylesheet not found: {stylesheet_path}"
            )

        stylesheet = stylesheet_path.read_text(
            encoding="utf-8"
        )

        self.setStyleSheet(stylesheet)
