import sqlite3

from PySide6.QtWidgets import (QDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
                               QMessageBox, QPushButton, QScrollArea, QVBoxLayout, QWidget)

from GUI.components.text import title_case
from GUI.styles.apply_theme import apply_theme


# "What you paid" for a saved plan (Meals/spending.py): the receipt total and/or what
# each item cost, any left blank. Items already ticked as bought come first.
# After exec(): .compared is the comparison (or None when everything was cleared)
class SpendingDialog(QDialog):
    def __init__(self, service, plan_id, items, bought=(), parent=None):
        super().__init__(parent)
        self.setWindowTitle("What you paid")
        self.setMinimumSize(520, 560)
        self._service = service
        self._plan_id = plan_id
        self.compared = None
        try:
            spending, _compared = service.spending(plan_id)
        except (LookupError, sqlite3.Error):
            spending = None
        paid = spending.paid if spending else {}
        bought = set(bought)
        self._items = sorted(items, key=lambda item: item.name not in bought)

        layout = QVBoxLayout(self)
        layout.setSpacing(10)
        heading = QLabel("What you paid")
        heading.setObjectName("sectionTitle")
        layout.addWidget(heading)
        note = QLabel("Either is enough. The receipt total is compared with the whole plan; "
                      "item prices only with those items' estimates.")
        note.setObjectName("questionDescription")
        note.setWordWrap(True)
        layout.addWidget(note)

        total_row = QHBoxLayout()
        total_row.addWidget(QLabel("Receipt total  $"))
        self.total_input = QLineEdit(
            f"{spending.receipt_total:.2f}" if spending and spending.receipt_total else "")
        self.total_input.setPlaceholderText(
            f"{sum(item.estimated_price_sgd or 0 for item in items):.2f}")
        total_row.addWidget(self.total_input)
        total_row.addStretch()
        layout.addLayout(total_row)

        items_title = QLabel("Or what items cost")
        items_title.setObjectName("groupLabel")
        layout.addWidget(items_title)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        holder = QWidget()
        grid = QGridLayout(holder)
        grid.setColumnStretch(0, 1)
        self.item_inputs = {}
        for row, item in enumerate(self._items):
            name = QLabel(("✓ " if item.name in bought else "") + title_case(item.name))
            grid.addWidget(name, row, 0)
            estimate = QLabel(f"estimated ${item.estimated_price_sgd:.2f}")
            estimate.setObjectName("questionDescription")
            grid.addWidget(estimate, row, 1)
            box = QLineEdit(f"{paid[item.name]:.2f}" if item.name in paid else "")
            box.setPlaceholderText("$")
            box.setMaximumWidth(110)
            grid.addWidget(box, row, 2)
            self.item_inputs[item.name] = box
        scroll.setWidget(holder)
        layout.addWidget(scroll, 1)

        buttons = QHBoxLayout()
        if spending is not None and not spending.empty:
            clear = QPushButton("Clear what you paid")
            clear.setObjectName("linkButton")
            clear.clicked.connect(lambda: self._save({}, None))
            buttons.addWidget(clear)
        buttons.addStretch()
        cancel = QPushButton("Cancel")
        cancel.setObjectName("secondaryButton")
        cancel.clicked.connect(self.reject)
        buttons.addWidget(cancel)
        save = QPushButton("Save")
        save.setObjectName("primaryButton")
        save.setDefault(True)
        save.clicked.connect(lambda: self._save(
            {name: box.text().strip().lstrip("$") or None
             for name, box in self.item_inputs.items()},
            self.total_input.text().strip().lstrip("$") or None))
        buttons.addWidget(save)
        layout.addLayout(buttons)
        apply_theme(self)

    def _save(self, paid, receipt_total):
        try:
            _spending, self.compared = self._service.remember_spending(
                self._plan_id, paid, receipt_total)
        except (ValueError, LookupError, sqlite3.Error) as error:
            QMessageBox.warning(self, "What you paid", str(error))
            return
        self.accept()
