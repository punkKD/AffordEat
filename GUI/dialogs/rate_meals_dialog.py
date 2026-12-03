import sqlite3

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QButtonGroup, QDialog, QFrame, QHBoxLayout, QLabel,
                               QPushButton, QVBoxLayout)

from GUI.components.text import title_case
from GUI.styles.apply_theme import apply_theme


LIKE, DISLIKE = 1, 2   # button ids (-1 means "no id" to QButtonGroup)
VALUE = {LIKE: 1, DISLIKE: -1}


# after finishing a plan: a thumbs up or down for each meal, all optional.
# Plans then pick liked meals more often and disliked ones last
class RateMealsDialog(QDialog):
    def __init__(self, meals, recipe_store, parent=None):
        super().__init__(parent)
        self.setWindowTitle("How were they?")
        self.resize(520, 120 + 56 * len(meals))
        self._store = recipe_store
        self._meals = list(meals)
        self._groups = []

        layout = QVBoxLayout(self)
        layout.setSpacing(10)
        heading = QLabel("How were they?")
        heading.setObjectName("sectionTitle")
        layout.addWidget(heading)
        intro = QLabel("Rate what you cooked, or skip. Plans pick meals you liked more often, "
                       "and the ones that weren't for you last.")
        intro.setObjectName("questionDescription")
        intro.setWordWrap(True)
        layout.addWidget(intro)

        for meal in self._meals:
            try:
                current = recipe_store.rating_for(meal.name)
            except sqlite3.Error:
                current = 0
            row = QFrame()
            row.setObjectName("abilityRow")
            line = QHBoxLayout(row)
            line.setContentsMargins(12, 6, 8, 6)
            name = QLabel(title_case(meal.name))
            name.setObjectName("itemSummary")
            name.setWordWrap(True)
            line.addWidget(name, 1)
            group = QButtonGroup(self)
            group.setExclusive(False)   # tap again to clear
            for text, button_id, tip in (("👍", LIKE, "Liked it"), ("👎", DISLIKE, "Not for me")):
                button = QPushButton(text)
                button.setObjectName("rateButton")
                button.setCheckable(True)
                button.setChecked(current == VALUE[button_id])
                button.setToolTip(tip)
                button.setCursor(Qt.CursorShape.PointingHandCursor)
                group.addButton(button, button_id)
                line.addWidget(button)
            group.idClicked.connect(lambda button_id, g=group: self._only(g, button_id))
            self._groups.append(group)
            layout.addWidget(row)
        layout.addStretch()

        buttons = QHBoxLayout()
        buttons.addStretch()
        skip = QPushButton("Skip")
        skip.setObjectName("secondaryButton")
        skip.clicked.connect(self.reject)
        buttons.addWidget(skip)
        save = QPushButton("Save ratings")
        save.setObjectName("greenButton")
        save.clicked.connect(self._save)
        buttons.addWidget(save)
        layout.addLayout(buttons)
        apply_theme(self)

    # one thumb at a time per meal
    @staticmethod
    def _only(group, button_id):
        other = group.button(DISLIKE if button_id == LIKE else LIKE)
        if group.button(button_id).isChecked():
            other.setChecked(False)

    # {meal name: 1, -1 or 0}
    def ratings(self):
        result = {}
        for meal, group in zip(self._meals, self._groups):
            checked = [VALUE[i] for i in (LIKE, DISLIKE) if group.button(i).isChecked()]
            result[meal.name] = checked[0] if checked else 0
        return result

    def _save(self):
        try:
            for meal in self._meals:
                self._store.set_rating(meal, self.ratings()[meal.name])
        except (sqlite3.Error, ValueError):
            pass
        self.accept()
