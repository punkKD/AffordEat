from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QHBoxLayout,
    QVBoxLayout, QPushButton, QLabel,
    QFrame, QStackedWidget, QMessageBox, QDialog
)
from GUI.dialogs.profile_dialog import ProfileDialog
from GUI.pages.dashboard_page import DashboardPage
from GUI.pages.meal_planner_page import MealPlannerPage
from GUI.pages.pantry_page import PantryPage
from GUI.pages.scan_item_page import ScanItemPage
from app_context import build_app_context


class MainWindow(QMainWindow):
    def __init__(self, context=None):
        super().__init__()

        self.setWindowTitle("Smart-Grocer")
        self.resize(1200, 750)
        self.setMinimumSize(850, 550)

        self.pages = {}
        self.nav_buttons = {}

        # every service is built in app_context.py, shared with the terminal app
        context = context or build_app_context()
        self.pantry_manager = context.pantry_manager
        self.__profile_store = context.profile_store
        self.__meal_plan_service = context.meal_plan_service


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

        logo = QLabel("🛒  Smart-Grocer")
        logo.setObjectName("logo")
        sidebar_layout.addWidget(logo)

        sidebar_layout.addSpacing(30)

        menu_items = [
            ("dashboard", "▦  Dashboard"),
            ("plan_meals", "♜  Plan Meals"),
            ("scan_items", "▣  Scan Items"),
            ("my_pantry", "☷  My Pantry"),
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

        profile_button = QPushButton("♥  Diet & Allergies")
        profile_button.setObjectName("navButton")
        profile_button.setMinimumHeight(50)
        profile_button.clicked.connect(lambda: self.edit_profile())
        sidebar_layout.addWidget(profile_button)

        exit_button = QPushButton("⇥  Exit")
        exit_button.setObjectName("navButton")
        exit_button.setMinimumHeight(50)
        exit_button.clicked.connect(self.close)
        sidebar_layout.addWidget(exit_button)

        main_layout.addWidget(sidebar)

        # Main content area
        self.stack = QStackedWidget()
        self.stack.setObjectName("contentArea")
        main_layout.addWidget(self.stack, 1)

        # Dashboard page
        dashboard = DashboardPage()
        dashboard.navigate.connect(self.show_page)
        self.add_page("dashboard", dashboard)

        self.__meal_planner_page = MealPlannerPage(
            self.__meal_plan_service,
            self.pantry_manager,
            context.data_manager,
            context.prompt_parser,
            context.meal_swapper,
            profile_store=self.__profile_store,
        )
        self.__pantry_page = PantryPage(self.pantry_manager)
        self.__scan_item_page = ScanItemPage(
            self.pantry_manager, context.scanner, context.annotator)
        self.add_page("my_pantry", self.__pantry_page)
        self.add_page("plan_meals", self.__meal_planner_page)
        self.add_page("scan_items", self.__scan_item_page)

        self.apply_styles()
        self.show_page("dashboard")

        # first launch: ask for the diet and allergies once the window is on screen
        if self.__profile_store.load() is None:
            QTimer.singleShot(0, lambda: self.edit_profile(first_run=True))

    # opens the diet & allergies dialog and saves what the user enters.
    # Returns True if a profile was saved
    def edit_profile(self, first_run=False):
        dialog = ProfileDialog(self.__profile_store.load(), first_run=first_run, parent=self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return False
        self.__profile_store.save(dialog.profile())
        return True

    def closeEvent(self, event):
        if self.__scan_item_page.is_busy:
            QMessageBox.information(
                self,
                "Image scan in progress",
                "Please wait for the image scan to finish before closing.",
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
        if isinstance(page, PantryPage):
            page.refresh()

        for name, button in self.nav_buttons.items():
            button.setChecked(name == page_id)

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
