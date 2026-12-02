
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, 
    QLabel, QPushButton, QFrame
)
from PySide6.QtCore import Signal


class DashboardPage(QWidget):
    navigate = Signal(str)

    def __init__(self):
        super().__init__()
        self.setObjectName("dashboard")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(18)

        title = QLabel("Dashboard")
        title.setObjectName("pageTitle")
        layout.addWidget(title)

        subtitle = QLabel("Welcome to AffordEat: good meals you can afford.")
        subtitle.setObjectName("subtitle")
        layout.addWidget(subtitle)

        meal_card = self.create_card(
            "♧",
            "Meal Planner",
            "Create a meal plan based on your budget and pantry.",
            "Start Planning",
            "plan_meals"
        )
        layout.addWidget(meal_card)

        pantry_card = self.create_card(
            "⬡",
            "My Pantry",
            "View, add and manage your ingredients.",
            "View Pantry",
            "my_pantry"
        )
        layout.addWidget(pantry_card)

        profile_card = self.create_card(
            "♥",
            "Diet & Allergies",
            "Set what you can't eat. Every meal plan follows it.",
            "Edit Diet && Allergies",
            "profile"
        )
        layout.addWidget(profile_card)

        layout.addStretch()

    def create_card(self, icon, title, description,
                    button_text, page_name):
        card = QFrame()
        card.setObjectName("dashboardCard")

        layout = QVBoxLayout(card)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)

        icon_label = QLabel(icon)
        icon_label.setObjectName("cardIcon")
        layout.addWidget(icon_label)

        title_label = QLabel(title)
        title_label.setObjectName("cardTitle")
        layout.addWidget(title_label)

        description_label = QLabel(description)
        description_label.setObjectName("cardDescription")
        description_label.setWordWrap(True)
        layout.addWidget(description_label)

        button = QPushButton(button_text)
        button.setObjectName("greenButton")
        button.clicked.connect(
            lambda: self.navigate.emit(page_name)
        )
        layout.addWidget(button)

        return card
