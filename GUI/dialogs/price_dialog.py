import sqlite3

from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QDialog, QFormLayout,
                               QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton,
                               QVBoxLayout)

from GUI.styles.apply_theme import apply_theme
from Prices.price_store import CHANNELS, MAX_PRICE, STORES
from GUI.components.text import title_case

# a price this far from the AI's estimate is double-checked (a typo, e.g. 25 for 2.50)
SURPRISING_RATIO = 3


# "Correct the price": the user's own price, where they bought it, in store or online.
# Saved prices are used first in every plan. After exec(): .saved is the PriceReport,
# or .reset is True when they went back to the AI's estimate
class PriceDialog(QDialog):
    def __init__(self, price_store, ingredient, product, estimate, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Correct the price of {title_case(ingredient)}")
        self.setMinimumWidth(440)
        self._store = price_store
        self._ingredient = ingredient
        self._estimate = estimate or 0
        self.saved = None
        self.reset = False
        try:
            current = price_store.my_price(ingredient)
            stores = price_store.stores()
            shared = price_store.shared_for(ingredient)                 if hasattr(price_store, "shared_for") else []
        except sqlite3.Error:
            current, stores, shared = None, list(STORES), []

        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        heading = QLabel(f"What did {title_case(ingredient)} cost you?")
        heading.setObjectName("sectionTitle")
        layout.addWidget(heading)
        note = QLabel(
            (f"You set ${current.price:.2f} ({current.where})." if current else
             f"Your plan uses the shared price, ${self._estimate:.2f}."
             if shared and abs(shared[0].price - self._estimate) < 0.005 else
             f"The AI estimated ${self._estimate:.2f}, which may be out of date.")
            + " Your price is used in every plan from now on.")
        note.setObjectName("questionDescription")
        note.setWordWrap(True)
        layout.addWidget(note)
        # what others on this server paid (Prices/shared_prices.py)
        self.shared_label = None
        if shared:
            lines = [f"${figure.price:.2f} at {figure.where} · {figure.people} people"
                     + (f", ${figure.low:.2f}–${figure.high:.2f}"
                        if figure.high > figure.low else "")
                     + (" · shared catalogue" if figure.origin == "catalogue" else "")
                     for figure in shared]
            self.shared_label = QLabel(
                "<b>What others here paid</b><br>" + "<br>".join(lines) + "<br><i>"
                + ("Your own price is used instead." if current
                   else "Plans use the cheapest of these until you enter your own.") + "</i>")
            self.shared_label.setObjectName("sharedPrices")
            self.shared_label.setWordWrap(True)
            layout.addWidget(self.shared_label)

        form = QFormLayout()
        form.setSpacing(10)
        self.price_input = QLineEdit(f"{current.price:.2f}" if current else "")
        self.price_input.setPlaceholderText(f"e.g. {self._estimate:.2f}" if self._estimate
                                            else "e.g. 2.50")
        form.addRow("Price ($) *", self.price_input)
        self.product_input = QLineEdit(current.product if current and current.product
                                       else product or "")
        self.product_input.setPlaceholderText("e.g. Songhe Jasmine Rice")
        form.addRow("Product", self.product_input)
        self.pack_input = QLineEdit(current.pack_size if current else "")
        self.pack_input.setPlaceholderText("Optional, e.g. 5 kg or 10 pcs")
        form.addRow("Pack size", self.pack_input)

        self.store_input = QComboBox()
        self.store_input.setEditable(True)
        self.store_input.addItems(stores)
        self.store_input.setCurrentIndex(-1)
        self.store_input.lineEdit().setPlaceholderText("Choose or type a store")
        if current:
            self.store_input.setCurrentText(current.store)
        form.addRow("Store *", self.store_input)

        channel_row = QHBoxLayout()
        self.channel_group = QButtonGroup(self)
        self.channel_buttons = {}
        for key, label in CHANNELS.items():
            button = QPushButton(label)
            button.setObjectName("choiceChip")
            button.setCheckable(True)
            button.setChecked(bool(current) and current.channel == key)
            self.channel_group.addButton(button)
            self.channel_buttons[key] = button
            channel_row.addWidget(button)
        channel_row.addStretch()
        form.addRow("Bought *", channel_row)
        self.promotion_input = QCheckBox("It was on promotion")
        self.promotion_input.setChecked(bool(current) and current.on_promotion)
        form.addRow("", self.promotion_input)
        layout.addLayout(form)

        self.error_label = QLabel()
        self.error_label.setObjectName("fieldError")
        self.error_label.setWordWrap(True)
        self.error_label.hide()
        layout.addWidget(self.error_label)

        buttons = QHBoxLayout()
        if current:
            reset = QPushButton("Use the AI's estimate again")
            reset.setObjectName("linkButton")
            reset.clicked.connect(self._reset)
            buttons.addWidget(reset)
        buttons.addStretch()
        cancel = QPushButton("Cancel")
        cancel.setObjectName("secondaryButton")
        cancel.clicked.connect(self.reject)
        buttons.addWidget(cancel)
        save = QPushButton("Save my price")
        save.setObjectName("greenButton")
        save.setDefault(True)
        save.clicked.connect(self._save)
        buttons.addWidget(save)
        layout.addLayout(buttons)
        apply_theme(self)

    def _channel(self):
        return next((key for key, button in self.channel_buttons.items()
                     if button.isChecked()), None)

    @staticmethod
    def _mark(widget, invalid):
        widget.setProperty("invalid", invalid)
        widget.style().unpolish(widget)
        widget.style().polish(widget)

    def _price(self):
        try:
            price = float(self.price_input.text().replace("$", "").strip())
        except ValueError:
            return None
        return price if 0 < price <= MAX_PRICE else None

    def _save(self):
        price, store, channel = self._price(), self.store_input.currentText().strip(), \
            self._channel()
        self._mark(self.price_input, price is None)
        self._mark(self.store_input, not store)
        for button in self.channel_buttons.values():
            self._mark(button, channel is None)
        if price is None or not store or channel is None:
            missing = [label for label, bad in (("a price", price is None),
                                                ("the store", not store),
                                                ("in store or online", channel is None)) if bad]
            self.error_label.setText("Please fill in " + ", ".join(missing) + ".")
            self.error_label.show()
            return
        if self._estimate and not (self._estimate / SURPRISING_RATIO
                                   <= price <= self._estimate * SURPRISING_RATIO):
            answer = QMessageBox.question(
                self, "Is that right?",
                f"${price:.2f} is very different from the estimate of "
                f"${self._estimate:.2f}. Save it anyway?")
            if answer != QMessageBox.StandardButton.Yes:
                return
        try:
            self.saved = self._store.report(
                self._ingredient, self.product_input.text(), price, store, channel,
                pack_size=self.pack_input.text(),
                on_promotion=self.promotion_input.isChecked())
        except (sqlite3.Error, ValueError) as error:
            self.error_label.setText(str(error))
            self.error_label.show()
            return
        self.accept()

    def _reset(self):
        try:
            self._store.reset(self._ingredient)
        except sqlite3.Error as error:
            self.error_label.setText(str(error))
            self.error_label.show()
            return
        self.reset = True
        self.accept()
