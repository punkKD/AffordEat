from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout,
                               QWidget)

from GUI.styles.apply_theme import apply_theme

# (page, icon, title, what it's for, button)
STEPS = [
    ("profile", "♥", "Diet & Allergies",
     "Tell us what you can't eat. Every meal plan follows it, so this one matters most.",
     "Set my diet"),
    ("kitchen", "⌂", "My Kitchen",
     "Pick the appliances you have and how confident you are cooking, so recipes only "
     "use what's in your kitchen.", "Set up my kitchen"),
    ("my_pantry", "☷", "My Pantry",
     "Add what's already at home. Plans use it first, so you buy less.",
     "Add pantry items"),
]


# first run: three cards that walk a new user through setting up the app. Each card
# opens its page; MainWindow shows a "Back to getting started" bar there and ticks the
# card off when the user comes back
class WelcomePage(QWidget):
    navigate = Signal(str)     # a setup page, e.g. "kitchen"
    finished = Signal()        # "Start using AffordEat", or skip the rest

    def __init__(self):
        super().__init__()
        self.setObjectName("welcomePage")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 28, 32, 28)
        layout.setSpacing(16)

        title = QLabel("Welcome to AffordEat!")
        title.setObjectName("pageTitle")
        layout.addWidget(title)
        subtitle = QLabel("Three quick steps so your meal plans fit you and your budget. "
                          "Each takes about a minute, and you can change them any time "
                          "from the sidebar.")
        subtitle.setObjectName("subtitle")
        subtitle.setWordWrap(True)
        layout.addWidget(subtitle)

        self.progress_label = QLabel()
        self.progress_label.setObjectName("setupProgress")
        layout.addWidget(self.progress_label)

        cards = QHBoxLayout()
        cards.setSpacing(16)
        self._cards = {}
        for number, (page, icon, name, text, button_text) in enumerate(STEPS, start=1):
            card = self._card(number, page, icon, name, text, button_text)
            cards.addWidget(card, 1)
        layout.addLayout(cards)

        footer = QHBoxLayout()
        footer.addStretch()
        self.start_button = QPushButton()
        self.start_button.clicked.connect(self.finished.emit)
        footer.addWidget(self.start_button)
        layout.addLayout(footer)
        layout.addStretch()

        apply_theme(self)
        self.set_done({})

    def _card(self, number, page, icon, name, text, button_text):
        card = QFrame()
        card.setObjectName("setupCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(22, 20, 22, 20)
        layout.setSpacing(10)

        top = QHBoxLayout()
        badge = QLabel(str(number))
        badge.setObjectName("setupNumber")
        badge.setFixedSize(30, 30)
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        top.addWidget(badge)
        top.addStretch()
        status = QLabel()
        status.setObjectName("setupStatus")
        top.addWidget(status)
        layout.addLayout(top)

        icon_label = QLabel(icon)
        icon_label.setObjectName("setupIcon")
        layout.addWidget(icon_label)
        title = QLabel(name)
        title.setObjectName("setupTitle")
        layout.addWidget(title)
        description = QLabel(text)
        description.setObjectName("setupText")
        description.setWordWrap(True)
        layout.addWidget(description, 1, Qt.AlignmentFlag.AlignTop)

        button = QPushButton(button_text)
        button.setObjectName("greenButton")
        button.clicked.connect(lambda: self.navigate.emit(page))
        layout.addWidget(button)
        self._cards[page] = (card, badge, status, button, button_text)
        return card

    # done: {page: True} for the steps already set up
    def set_done(self, done):
        for page, (card, badge, status, button, button_text) in self._cards.items():
            finished = bool(done.get(page))
            status.setText("✓ Done" if finished else "Not yet")
            button.setText("Change" if finished else button_text)
            button.setObjectName("secondaryButton" if finished else "greenButton")
            for widget in (card, badge, status, button):
                widget.setProperty("done", finished)
                widget.style().unpolish(widget)
                widget.style().polish(widget)
        count = sum(bool(done.get(page)) for page in self._cards)
        self.progress_label.setText(f"{count} of {len(self._cards)} steps done")
        all_done = count == len(self._cards)
        self.start_button.setText("Start using AffordEat" if all_done
                                  else "Skip the rest for now" if count else "Skip for now")
        self.start_button.setObjectName("greenButton" if all_done else "secondaryButton")
        self.start_button.style().unpolish(self.start_button)
        self.start_button.style().polish(self.start_button)
