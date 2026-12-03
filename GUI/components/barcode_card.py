import html
import sqlite3
from datetime import date

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit,
                               QPushButton, QSpinBox, QVBoxLayout, QWidget)

from GUI.components.text import title_case
from GUI.workers.task_worker import TaskWorker
from Pantry import barcode_reader
from Pantry.barcodes import MAX_NAME, Product
from Pantry.pantry_item import PantryItem
from Pantry.shelf_life import estimate_expiry


# "Scan a barcode" on Scan Items: type the number under the stripes (or choose a photo
# of it, when zxing-cpp is installed), look it up in Open Food Facts (Pantry/barcodes.py,
# no AI), check the name and add it to the pantry. A name the user types or changes is
# remembered for that barcode.
class BarcodeCard(QFrame):
    added = Signal(str)          # the pantry name added

    def __init__(self, barcode_store, pantry_manager, parent=None):
        super().__init__(parent)
        self.setObjectName("dashboardCard")
        self._store = barcode_store
        self._pantry = pantry_manager
        self._worker = None
        self.product = None          # the Product shown, for adding

        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(10)
        title = QLabel("Scan a barcode")
        title.setObjectName("sectionTitle")
        layout.addWidget(title)
        hint = QLabel("Type the number under the stripes. It's looked up in Open Food Facts, "
                      "a free food database (no AI). Products it doesn't know are remembered "
                      "once you name them.")
        hint.setObjectName("questionDescription")
        hint.setWordWrap(True)
        layout.addWidget(hint)

        row = QHBoxLayout()
        self.code_input = QLineEdit()
        self.code_input.setPlaceholderText("e.g. 8888196173409")
        self.code_input.setMaxLength(20)
        self.code_input.returnPressed.connect(self.look_up)
        row.addWidget(self.code_input, 1)
        self.look_up_button = QPushButton("Look up")
        self.look_up_button.setObjectName("secondaryButton")
        self.look_up_button.clicked.connect(self.look_up)
        row.addWidget(self.look_up_button)
        if barcode_reader.available():
            photo = QPushButton("Photo of a barcode…")
            photo.setObjectName("linkButton")
            photo.clicked.connect(self._choose_photo)
            row.addWidget(photo)
        layout.addLayout(row)

        self.status = QLabel()
        self.status.setObjectName("questionDescription")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)

        self.result = QWidget()
        result = QVBoxLayout(self.result)
        result.setContentsMargins(0, 0, 0, 0)
        self.product_label = QLabel()
        self.product_label.setWordWrap(True)
        self.product_label.setTextFormat(Qt.TextFormat.RichText)
        result.addWidget(self.product_label)
        add_row = QHBoxLayout()
        add_row.addWidget(QLabel("Name in your pantry"))
        self.name_input = QLineEdit()
        self.name_input.setMaxLength(MAX_NAME)
        self.name_input.setPlaceholderText("e.g. jasmine rice")
        add_row.addWidget(self.name_input, 1)
        self.count_input = QSpinBox()
        self.count_input.setRange(1, 99)
        self.count_input.setSuffix(" pack")
        self.count_input.valueChanged.connect(
            lambda n: self.count_input.setSuffix(" pack" if n == 1 else " packs"))
        add_row.addWidget(self.count_input)
        self.add_button = QPushButton("Add to pantry")
        self.add_button.setObjectName("greenButton")
        self.add_button.clicked.connect(self.add_to_pantry)
        add_row.addWidget(self.add_button)
        result.addLayout(add_row)
        layout.addWidget(self.result)
        self.result.hide()

    # ---------- looking up ----------

    def look_up(self):
        code = self.code_input.text().strip()
        if not code or (self._worker is not None and self._worker.isRunning()):
            return
        self.status.setText("Looking it up…")
        self.result.hide()
        self.look_up_button.setEnabled(False)
        self._worker = TaskWorker(self._store.find, code)
        self._worker.done.connect(self.show_product)
        self._worker.failed.connect(lambda message: self._failed(code, message))
        self._worker.finished.connect(lambda: self.look_up_button.setEnabled(True))
        self._worker.start()

    def _failed(self, code, message):
        if "barcode" in message.lower():              # a wrong number
            self.status.setText(message)
            return
        # Open Food Facts can't be reached and it isn't known here: name it by hand
        digits = "".join(ch for ch in code if ch.isdigit())
        self.show_product(Product(digits))
        self.status.setText(message)

    def show_product(self, product):
        self.product = product
        self.status.clear()
        if product.found:
            about = " · ".join(text for text in (product.brand, product.pack_size) if text)
            where = "Your name for it" if product.source == "yours" else "From Open Food Facts"
            self.product_label.setText(
                f"<b>{_escape(product.product or title_case(product.name))}</b>"
                + (f"<br>{_escape(about)}" if about else "")
                + f"<br><span style='color:#6B7280'>{where} · {product.code}</span>")
        else:
            self.product_label.setText(
                f"Open Food Facts doesn't know <b>{product.code}</b> yet. Type what it is "
                f"and it's remembered for next time.")
        self.name_input.setText(product.name)
        self.count_input.setValue(1)
        self.result.show()
        self.name_input.setFocus()

    def _choose_photo(self):
        path, _ = QFileDialog.getOpenFileName(self, "Choose a photo of the barcode", "",
                                              "Images (*.jpg *.jpeg *.png *.webp)")
        if not path:
            return
        try:
            with open(path, "rb") as file:
                codes = barcode_reader.read_barcodes(file.read())
        except (OSError, RuntimeError) as error:
            self.status.setText(str(error))
            return
        if not codes:
            self.status.setText("No barcode found in that photo. Try a closer one, or type "
                                "the number.")
            return
        self.code_input.setText(codes[0])
        self.look_up()

    # ---------- adding ----------

    def add_to_pantry(self):
        if self.product is None:
            return
        name = " ".join(self.name_input.text().split()).lower()
        if not name:
            self.status.setText("Type what it is first, e.g. jasmine rice.")
            return
        try:
            if name != self.product.name:
                self._store.remember(self.product.code, name)
            today = date.today()
            self._pantry.add_item(PantryItem(name, self.count_input.value(), "pack", today,
                                             estimate_expiry(name, today)))
        except (ValueError, sqlite3.Error) as error:
            self.status.setText(str(error))
            return
        self.result.hide()
        self.code_input.clear()
        self.status.setText(f"✓ {title_case(name)} added to your pantry. Scan the next one.")
        self.product = None
        self.added.emit(name)


def _escape(text):
    return html.escape(str(text))
