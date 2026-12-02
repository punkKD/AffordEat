from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QGridLayout,
    QLabel,
    QLineEdit,
    QVBoxLayout,
)

from GUI.components.app_message_box import AppMessageBox
from Meals.meal_plan_validator import MealPlanValidator
from Profile.user_profile import UserProfile


# asks for the diet and allergies saved in the user's profile.
# Shown on first launch and from the sidebar's "Diet & Allergies" button
class ProfileDialog(QDialog):
    GROUPS = [
        ("Main diet (choose up to one)", ["vegetarian", "vegan", "pescatarian"]),
        ("Religious requirements", ["halal", "kosher"]),
        ("Food restrictions", ["gluten_free", "dairy_free", "egg_free"]),
    ]

    def __init__(self, profile=None, first_run=False, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Diet & Allergies")
        self.setMinimumWidth(460)
        self.setObjectName("profileDialog")
        self.__profile = None
        profile = profile or UserProfile()

        layout = QVBoxLayout(self)
        heading = QLabel("Welcome! Tell us about your diet" if first_run
                         else "Your diet and allergies")
        heading.setObjectName("cardTitle")
        layout.addWidget(heading)

        intro = QLabel("These are saved and used for every meal plan, so you only "
                       "need to enter them once. You can change them at any time.")
        intro.setWordWrap(True)
        layout.addWidget(intro)

        self.diet_checkboxes = {}
        grid = QGridLayout()
        row = 0
        for title, codes in self.GROUPS:
            section = QLabel(title)
            section.setStyleSheet("font-weight: 600; margin-top: 8px;")
            grid.addWidget(section, row, 0, 1, 3)
            row += 1
            for column, code in enumerate(codes):
                checkbox = QCheckBox(MealPlanValidator.DIETARY_OPTIONS[code])
                checkbox.setChecked(code in profile.dietary_requirements)
                checkbox.toggled.connect(
                    lambda checked, selected=code: self.__keep_one_main_diet(selected, checked))
                self.diet_checkboxes[code] = checkbox
                grid.addWidget(checkbox, row, column)
            row += 1
        layout.addLayout(grid)

        allergies_label = QLabel("Food allergies")
        allergies_label.setStyleSheet("font-weight: 600; margin-top: 12px;")
        layout.addWidget(allergies_label)
        self.allergies_input = QLineEdit(", ".join(profile.allergies))
        self.allergies_input.setPlaceholderText("e.g. peanuts, shellfish (leave empty for none)")
        layout.addWidget(self.allergies_input)

        note = QLabel("Meals containing your allergens are removed, but always check "
                      "product labels yourself.")
        note.setObjectName("subtitle")
        note.setWordWrap(True)
        layout.addWidget(note)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save
                                   | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.__save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    # the profile entered, once the dialog is accepted
    def profile(self):
        return self.__profile

    def __keep_one_main_diet(self, selected, checked):
        if checked and selected in MealPlanValidator.MAIN_DIETS:
            for code in MealPlanValidator.MAIN_DIETS:
                if code != selected:
                    self.diet_checkboxes[code].setChecked(False)

    def __save(self):
        diets = [code for code, box in self.diet_checkboxes.items() if box.isChecked()]
        try:
            self.__profile = UserProfile(diets,
                                         UserProfile.parse_allergies(self.allergies_input.text()))
        except ValueError as error:
            AppMessageBox.warning(self, "Check your details", str(error))
            return
        self.accept()
