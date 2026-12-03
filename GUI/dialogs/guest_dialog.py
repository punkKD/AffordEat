import re
import sqlite3

from PySide6.QtWidgets import (QComboBox, QDialog, QFormLayout, QHBoxLayout, QLabel,
                               QLineEdit, QMessageBox, QPushButton, QVBoxLayout)

from GUI.components.flow_layout import FlowLayout
from GUI.styles.apply_theme import apply_theme
from Meals.meal_plan_validator import MealPlanValidator
from Meals.recipe_levels import SPICE_NAMES
from Profile.guest_store import MAX_NAME


# add or change a saved guest (Profile/guest_store.py): someone the household cooks for
# who doesn't use AffordEat. After exec(): .saved is the Guest, or .removed is True
class GuestDialog(QDialog):
    def __init__(self, guest_store, guest=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Edit {guest.name}" if guest else "Add a guest")
        self.setMinimumWidth(460)
        self._store = guest_store
        self._guest = guest
        self.saved = None
        self.removed = False

        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        heading = QLabel(f"Edit {guest.name}" if guest else "Add a guest")
        heading.setObjectName("sectionTitle")
        layout.addWidget(heading)
        note = QLabel("Someone you cook for who doesn't use AffordEat, e.g. Grandma. "
                      "Tick them under \"Who's eating?\" when they come.")
        note.setObjectName("questionDescription")
        note.setWordWrap(True)
        layout.addWidget(note)

        form = QFormLayout()
        form.setSpacing(10)
        self.name_input = QLineEdit(guest.name if guest else "")
        self.name_input.setMaxLength(MAX_NAME)
        self.name_input.setPlaceholderText("e.g. Grandma")
        form.addRow("Name *", self.name_input)
        self.allergies_input = QLineEdit(", ".join(guest.allergies) if guest else "")
        self.allergies_input.setPlaceholderText("e.g. peanuts, shellfish")
        form.addRow("Allergies", self.allergies_input)
        self.spice_input = QComboBox()
        for level, name in SPICE_NAMES.items():
            self.spice_input.addItem(name, level)
        self.spice_input.setCurrentIndex(self.spice_input.findData(
            guest.spice_tolerance if guest else 3))
        form.addRow("Spice", self.spice_input)
        layout.addLayout(form)

        diet_title = QLabel("Diet")
        diet_title.setObjectName("groupLabel")
        layout.addWidget(diet_title)
        diets = FlowLayout(spacing=8)
        self.diet_buttons = {}
        for key, label in MealPlanValidator.DIETARY_OPTIONS.items():
            button = QPushButton(label)
            button.setObjectName("choiceChip")
            button.setCheckable(True)
            button.setChecked(bool(guest) and key in guest.dietary_requirements)
            self.diet_buttons[key] = button
            diets.addWidget(button)
        layout.addLayout(diets)

        buttons = QHBoxLayout()
        if guest:
            remove = QPushButton("Remove guest")
            remove.setObjectName("linkButton")
            remove.clicked.connect(self._remove)
            buttons.addWidget(remove)
        buttons.addStretch()
        cancel = QPushButton("Cancel")
        cancel.setObjectName("secondaryButton")
        cancel.clicked.connect(self.reject)
        buttons.addWidget(cancel)
        save = QPushButton("Save guest")
        save.setObjectName("primaryButton")
        save.setDefault(True)
        save.clicked.connect(self._save)
        buttons.addWidget(save)
        layout.addLayout(buttons)
        apply_theme(self)

    def values(self):
        return {"name": self.name_input.text(),
                "dietary_requirements": [k for k, b in self.diet_buttons.items()
                                         if b.isChecked()],
                "allergies": [a.strip() for a in re.split(r"[,;]", self.allergies_input.text())
                              if a.strip()],
                "spice_tolerance": self.spice_input.currentData()}

    def _save(self):
        try:
            self.saved = (self._store.update(self._guest.id, **self.values()) if self._guest
                          else self._store.add(**self.values()))
        except (ValueError, LookupError, sqlite3.Error) as error:
            QMessageBox.warning(self, "Guest", str(error))
            return
        self.accept()

    def _remove(self):
        answer = QMessageBox.question(self, "Remove guest", f"Remove {self._guest.name}?")
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self._store.remove(self._guest.id)
        except sqlite3.Error as error:
            QMessageBox.warning(self, "Guest", str(error))
            return
        self.removed = True
        self.accept()
