from datetime import date
import sqlite3

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QDialog,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
    QHeaderView,
)

from GUI.dialogs.pantry_item_dialog import PantryItemDialog
from GUI.styles.apply_theme import apply_theme
from Meals.servings import format_number
from Pantry.ingredient_name_matcher import IngredientNameMatcher
from GUI.components.text import title_case


class PantryPage(QWidget):
    def __init__(self, pantry_manager):
        super().__init__()
        self._pantry = pantry_manager
        self.setObjectName("pantryPage")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 28, 32, 28)
        layout.setSpacing(14)

        title = QLabel("My Pantry")
        title.setObjectName("pageTitle")
        layout.addWidget(title)

        subtitle = QLabel("Keep track of ingredients, quantities, and expiry dates.")
        subtitle.setObjectName("subtitle")
        layout.addWidget(subtitle)

        self.summary_label = QLabel()
        self.summary_label.setObjectName("subtitle")
        layout.addWidget(self.summary_label)

        add_frame = QFrame()
        add_frame.setObjectName("dashboardCard")
        add_layout = QVBoxLayout(add_frame)
        add_layout.setContentsMargins(20, 16, 20, 16)
        add_layout.setSpacing(12)

        add_title = QLabel("Add an item")
        add_title.setObjectName("cardTitle")
        add_layout.addWidget(add_title)

        form = QFormLayout()
        self.name_input = QLineEdit()
        self.name_input.setPlaceholderText("e.g. rice")
        form.addRow("Item name", self.name_input)
        add_layout.addLayout(form)

        details_hint = QLabel(
            "After entering a name, you can add its quantity, unit, and expiry details."
        )
        details_hint.setObjectName("subtitle")
        details_hint.setWordWrap(True)
        add_layout.addWidget(details_hint)

        add_button = QPushButton("Add to Pantry")
        add_button.setObjectName("greenButton")
        add_button.clicked.connect(self._add_item)
        add_layout.addWidget(add_button, alignment=Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(add_frame)

        controls = QHBoxLayout()
        controls.addStretch()
        self.edit_button = QPushButton("Edit Selected")
        self.edit_button.setObjectName("secondaryButton")
        self.edit_button.clicked.connect(self._edit_selected)
        self.edit_button.setEnabled(False)
        self.delete_button = QPushButton("Remove Selected")
        self.delete_button.setObjectName("dangerButton")
        self.delete_button.clicked.connect(self._remove_selected)
        self.delete_button.setEnabled(False)
        refresh_button = QPushButton("Refresh")
        refresh_button.setObjectName("secondaryButton")
        refresh_button.clicked.connect(self.refresh)
        controls.addWidget(self.edit_button)
        controls.addWidget(self.delete_button)
        controls.addWidget(refresh_button)
        layout.addLayout(controls)

        items_card = QFrame()
        items_card.setObjectName("dashboardCard")
        items_layout = QVBoxLayout(items_card)
        items_layout.setContentsMargins(8, 8, 8, 8)

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(
            ["Ingredient", "Quantity", "Unit", "Expires", "Status"]
        )
        self.table.setObjectName("pantryTable")
        self.table.setFrameShape(QFrame.Shape.NoFrame)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(44)
        self.table.itemSelectionChanged.connect(self._update_selection_actions)
        self.table.horizontalHeader().setFixedHeight(40)
        self.table.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.ResizeMode.Stretch
        )
        for column in (1, 2, 3):
            self.table.horizontalHeader().setSectionResizeMode(
                column, QHeaderView.ResizeMode.ResizeToContents
            )
        self.table.horizontalHeader().setSectionResizeMode(
            4, QHeaderView.ResizeMode.Stretch
        )
        items_layout.addWidget(self.table, 1)

        self.empty_state_label = QLabel(
            "Your pantry is empty. Add an item above to get started."
        )
        self.empty_state_label.setObjectName("emptyState")
        self.empty_state_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        items_layout.addWidget(self.empty_state_label, 1)
        layout.addWidget(items_card, 1)

        self.refresh()
        apply_theme(self)

    def refresh(self):
        try:
            self._pantry.load()
        except (sqlite3.Error, KeyError, TypeError, ValueError) as error:
            QMessageBox.warning(self, "Could not load pantry", str(error))
            return

        items = sorted(
            self._pantry.items,
            key=lambda item: (
                item.expiry_date is None,
                item.expiry_date or date.max,
                item.name,
            ),
        )
        self.table.setRowCount(len(items))

        for row, item in enumerate(items):
            quantity = format_number(item.quantity)
            values = (
                title_case(item.name),
                quantity,
                item.unit or "—",
                item.expiry_date.isoformat() if item.expiry_date else "—",
                self._get_status(item),
            )
            for column, value in enumerate(values):
                cell = QTableWidgetItem(value)
                if column == 1:
                    cell.setTextAlignment(
                        Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
                    )
                self.table.setItem(row, column, cell)
            self.table.item(row, 0).setData(Qt.ItemDataRole.UserRole, item.item_id)

        self.summary_label.setText(
            f"{len(items)} item{'s' if len(items) != 1 else ''} in your pantry"
        )
        self.table.setVisible(bool(items))
        self.empty_state_label.setVisible(not items)
        self._update_selection_actions()

    def _update_selection_actions(self):
        has_selection = self.table.currentRow() >= 0
        self.edit_button.setEnabled(has_selection)
        self.delete_button.setEnabled(has_selection)

    @staticmethod
    def _get_status(item):
        days_left = item.days_until_expiry()
        if days_left is None:
            return "No expiry date"
        if days_left < 0:
            return "Expired"
        if days_left == 0:
            return "Expires today"
        else:
            return f"{days_left} day{'s' if days_left > 1 else ''} left"
        

    def _selected_item_name(self):
        row = self.table.currentRow()
        if row < 0:
            QMessageBox.information(self, "Select an item", "Select a pantry item first.")
            return None
        name_item = self.table.item(row, 0)
        return name_item.data(Qt.ItemDataRole.UserRole), name_item.text().lower()

    def _add_item(self):
        name = self.name_input.text().strip()
        if not IngredientNameMatcher.is_valid_name(name):
            QMessageBox.warning(
                self,
                "Invalid item name",
                "Use letters only (spaces, hyphens, and apostrophes are fine), "
                "up to 40 characters.",
            )
            self.name_input.setFocus()
            return

        name = self.__resolve_item_name(name)
        dialog = PantryItemDialog(name, parent=self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return

        try:
            self._pantry.add_item(dialog.get_item())
        except (sqlite3.Error, TypeError, ValueError, OSError) as error:
            QMessageBox.warning(self, "Could not add item", str(error))
            return

        self.name_input.clear()
        self.refresh()

    def __resolve_item_name(self, name):
        name = IngredientNameMatcher.clean(name)
        pantry_names = [item.name for item in self._pantry.items]
        match = IngredientNameMatcher.closest(name, pantry_names)

        if match is not None:
            if IngredientNameMatcher.same_ingredient(match, name):
                return match
            answer = QMessageBox.question(
                self,
                "Possible pantry match",
                f"Did you mean '{title_case(match)}' (already in your pantry)?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer == QMessageBox.StandardButton.Yes:
                return match

        suggestion = IngredientNameMatcher.correct_words(
            name,
            IngredientNameMatcher.known_words(),
        )
        if suggestion != name:
            answer = QMessageBox.question(
                self,
                "Did you mean this ingredient?",
                f"Did you mean '{title_case(suggestion)}'?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer == QMessageBox.StandardButton.Yes:
                return suggestion

        return name

    def _edit_selected(self):
        selection = self._selected_item_name()
        if selection is None:
            return
        item_id, name = selection
        item = self._pantry.find_item(name, item_id=item_id)
        if item is None:
            self.refresh()
            return

        dialog = PantryItemDialog(item.name, item=item, parent=self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return

        updated_item = dialog.get_item()
        try:
            if updated_item.unit != item.unit:
                self._pantry.update_amount(
                    name,
                    updated_item.quantity,
                    updated_item.unit,
                    item_id=item_id,
                )
            elif updated_item.quantity != item.quantity:
                self._pantry.update_quantity(
                    name,
                    updated_item.quantity,
                    item_id=item_id,
                )
            if updated_item.expiry_date != item.expiry_date:
                self._pantry.update_expiry(
                    name,
                    updated_item.expiry_date,
                    item_id=item_id,
                )
        except (sqlite3.Error, TypeError, ValueError, OSError) as error:
            QMessageBox.warning(self, "Could not update item", str(error))
        self.refresh()

    def _remove_selected(self):
        selection = self._selected_item_name()
        if selection is None:
            return
        item_id, name = selection
        answer = QMessageBox.question(
            self,
            "Remove pantry item",
            f"Remove {title_case(name)} from your pantry?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return

        try:
            self._pantry.remove_item_by_id(item_id)
        except (sqlite3.Error, TypeError, ValueError, OSError) as error:
            QMessageBox.warning(self, "Could not remove item", str(error))
        self.refresh()
