from datetime import date

from PySide6.QtCore import QDate
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDateEdit,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QVBoxLayout,
)

from Pantry.pantry_item import PantryItem
from GUI.components.text import title_case


class PantryItemDialog(QDialog):
    UNITS = [
        "",
        "pcs", "g", "kg", "ml", "l",
        "pack", "packet", "bag", "box",
        "can", "bottle", "jar", "bunch",
        "cup", "dozen", "tsp", "tbsp",
        "oz", "lb",
    ]

    def __init__(self, ingredient_name, item=None, parent=None):
        super().__init__(parent)

        self.ingredient_name = ingredient_name
        self.__existing_item = item
        action = "Edit" if item is not None else "Add"
        self.setWindowTitle(f"{action} {title_case(ingredient_name)} in Pantry")
        self.setMinimumWidth(400)
        self.setObjectName("pantryItemDialog")

        layout = QVBoxLayout(self)

        heading = QLabel(f"{action} details for {title_case(ingredient_name)}")
        heading.setObjectName("cardTitle")
        layout.addWidget(heading)

        form = QFormLayout()

        self.quantity_input = QLineEdit(
            str(item.quantity).removesuffix(".0") if item is not None else "1"
        )
        self.quantity_input.setPlaceholderText("e.g. 3 or 0.5")
        form.addRow("Quantity", self.quantity_input)

        self.unit_input = QComboBox()
        units = list(self.UNITS)
        if item is not None and item.unit and item.unit not in units:
            units.insert(1, item.unit)
        self.unit_input.addItems(units)
        if item is not None:
            self.unit_input.setCurrentText(item.unit)
        form.addRow("Unit", self.unit_input)
        if item is not None:
            unit_note = QLabel("Changing the unit? Change the quantity to match, "
                               "e.g. 1 pack → 500 g.")
            unit_note.setObjectName("questionDescription")
            unit_note.setWordWrap(True)
            form.addRow("", unit_note)

        self.purchase_date_input = QDateEdit()
        self.purchase_date_input.setCalendarPopup(True)
        self.purchase_date_input.setDisplayFormat("yyyy-MM-dd")
        self.purchase_date_input.setMaximumDate(QDate.currentDate())
        purchase_date = item.purchase_date if item is not None else date.today()
        self.purchase_date_input.setDate(
            QDate(purchase_date.year, purchase_date.month, purchase_date.day)
        )
        self.purchase_date_input.setEnabled(item is None)
        form.addRow("Purchase date", self.purchase_date_input)

        self.expiry_date_input = QDateEdit()
        self.expiry_date_input.setCalendarPopup(True)
        self.expiry_date_input.setDisplayFormat("yyyy-MM-dd")
        expiry_date = item.expiry_date if item is not None else None
        if expiry_date is None:
            self.expiry_date_input.setDate(QDate.currentDate().addDays(7))
        else:
            self.expiry_date_input.setDate(
                QDate(expiry_date.year, expiry_date.month, expiry_date.day)
            )
        form.addRow("Expiry date", self.expiry_date_input)

        for date_input in (self.purchase_date_input, self.expiry_date_input):
            calendar = date_input.calendarWidget()
            # The popup uses point-size font operations internally.
            calendar.setStyleSheet("QCalendarWidget { font-size: 10pt; }")

        self.no_expiry_checkbox = QCheckBox("No expiry date")
        self.no_expiry_checkbox.setChecked(
            item is not None and item.expiry_date is None
        )
        self.no_expiry_checkbox.toggled.connect(
            self.expiry_date_input.setDisabled
        )
        self.expiry_date_input.setDisabled(self.no_expiry_checkbox.isChecked())
        form.addRow("", self.no_expiry_checkbox)

        layout.addLayout(form)

        self.buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save
            | QDialogButtonBox.StandardButton.Cancel
        )

        self.buttons.accepted.connect(self.__validate_and_accept)
        self.buttons.rejected.connect(self.reject)
        layout.addWidget(self.buttons)

    def __validate_and_accept(self):
        try:
            self.__read_quantity()
        except ValueError as error:
            QMessageBox.warning(self, "Invalid quantity", str(error))
            self.quantity_input.setFocus()
            return

        purchase_date = self.purchase_date_input.date().toPython()

        expiry_date = (
            None
            if self.no_expiry_checkbox.isChecked()
            else self.expiry_date_input.date().toPython()
        )

        if expiry_date is not None and expiry_date < purchase_date:
            QMessageBox.warning(
                self,
                "Invalid expiry date",
                "Expiry date cannot be before the purchase date.",
            )
            return

        self.accept()

    # Read the decimal as typed.
    def __read_quantity(self) -> float:
        text = self.quantity_input.text().strip()
        decimal_point = self.quantity_input.locale().decimalPoint()
        try:
            quantity = float(text.replace(decimal_point, "."))
        except ValueError:
            raise ValueError("Enter a number such as 3 or 0.5.") from None
        if not 0.01 <= quantity <= 10000:
            raise ValueError("Quantity must be between 0.01 and 10,000.")
        return PantryItem.validate_quantity(quantity, self.unit_input.currentText())

    def get_item(self):
        return PantryItem(
            name=self.ingredient_name,
            quantity=self.__read_quantity(),
            unit=self.unit_input.currentText(),
            purchase_date=(
                self.__existing_item.purchase_date
                if self.__existing_item is not None
                else self.purchase_date_input.date().toPython()
            ),
            expiry_date=(
                None
                if self.no_expiry_checkbox.isChecked()
                else self.expiry_date_input.date().toPython()
            ),
        )
