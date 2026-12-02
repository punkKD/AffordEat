from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QWidget
)

from GUI.styles.tokens import Spacing

class QuantityControl(QWidget):
    def __init__(self, value, ingredient_name):
        super().__init__()
        self._value = value
        self.setObjectName("quantityControl")
        self.setAccessibleName(f"Quantity for {ingredient_name.title()}")

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(Spacing.SM)

        self.decrement_button = QPushButton("-")
        self.decrement_button.setObjectName("quantityStepButton")
        self.decrement_button.setAccessibleName(
            f"Decrease {ingredient_name.title()} quantity"
        )
        self.decrement_button.clicked.connect(lambda: self.setValue(self._value - 1))
        layout.addWidget(self.decrement_button)

        self.value_label = QLabel()
        self.value_label.setObjectName("scanQuantityValue")
        self.value_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.value_label.setMinimumWidth(36)
        layout.addWidget(self.value_label)

        self.increment_button = QPushButton("+")
        self.increment_button.setObjectName("quantityStepButton")
        self.increment_button.setAccessibleName(
            f"Increase {ingredient_name.title()} quantity"
        )
        self.increment_button.clicked.connect(lambda: self.setValue(self._value + 1))
        layout.addWidget(self.increment_button)

        self.setValue(value)

    def value(self):
        return self._value

    def setValue(self, value):
        self._value = min(max(int(value), 1), 10000)
        self.value_label.setText(str(self._value))
