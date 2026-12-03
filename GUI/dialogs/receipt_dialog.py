import sqlite3
from pathlib import Path

from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFileDialog, QFrame, QGridLayout,
                               QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton,
                               QScrollArea, QStackedWidget, QVBoxLayout, QWidget)

from GUI.components.loading_panel import LoadingPanel
from GUI.components.text import title_case
from GUI.styles.apply_theme import apply_theme
from GUI.workers.task_worker import TaskWorker
from Prices.receipts import MAX_PHOTOS, ChosenLine, apply_receipt

READING_MESSAGES = ["Reading your receipt…", "Finding each item and price…",
                    "Matching them to your shopping list…", "Almost there…"]


# Scan a receipt (Prices/receipts.py): choose photos of one receipt, the vision AI reads
# them (1 AI call), then the user checks each line. The ticked lines become their own
# prices, go into the pantry (a shopping-list item is ticked as bought) and count
# towards what they paid for the current plan.
#   items, bought   the current plan's shopping-list names and those already ticked
#   tick(name)      ticks a shopping-list item as bought (one pack into the pantry)
#   add_spending(paid, total, mode)   saves what was paid; None when the plan isn't saved
#   paid_before     the receipt total already entered for the plan, if any
# After exec(): .outcome is what happened (see apply_receipt), plus "counted"
class ReceiptDialog(QDialog):
    def __init__(self, reader, price_store, pantry, *, items=(), bought=(), tick=None,
                 add_spending=None, paid_before=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Scan a receipt")
        self.setMinimumSize(720, 640)
        self._reader, self._prices, self._pantry = reader, price_store, pantry
        self._items, self._bought = list(items), set(bought)
        self._tick, self._add_spending, self._paid_before = tick, add_spending, paid_before
        self._photos = []
        self._worker = None
        self._rows = []
        self.outcome = None

        layout = QVBoxLayout(self)
        layout.setSpacing(10)
        heading = QLabel("Scan a receipt")
        heading.setObjectName("sectionTitle")
        layout.addWidget(heading)
        self.note = QLabel("Its prices become your prices, what you bought goes into the "
                           "pantry, and it counts towards what you paid for your current "
                           "plan. You check it all first.")
        self.note.setObjectName("questionDescription")
        self.note.setWordWrap(True)
        layout.addWidget(self.note)

        self._steps = QStackedWidget()
        self._steps.addWidget(self._choose_step())
        self.loading = LoadingPanel()
        self._steps.addWidget(self.loading)
        self._review = QWidget()
        self._steps.addWidget(self._review)
        layout.addWidget(self._steps, 1)
        self.error_label = QLabel()
        self.error_label.setObjectName("formError")
        self.error_label.setWordWrap(True)
        self.error_label.hide()
        layout.addWidget(self.error_label)

        buttons = QHBoxLayout()
        buttons.addStretch()
        cancel = QPushButton("Cancel")
        cancel.setObjectName("secondaryButton")
        cancel.clicked.connect(self.reject)
        buttons.addWidget(cancel)
        self.read_button = QPushButton("Read the receipt · 1 AI call")
        self.read_button.setObjectName("primaryButton")
        self.read_button.setEnabled(False)
        self.read_button.clicked.connect(self._read)
        buttons.addWidget(self.read_button)
        self.use_button = QPushButton("Use this receipt")
        self.use_button.setObjectName("primaryButton")
        self.use_button.hide()
        self.use_button.clicked.connect(self._use)
        buttons.addWidget(self.use_button)
        layout.addLayout(buttons)
        apply_theme(self)

    # ---------- 1. the photos ----------

    def _choose_step(self):
        step = QWidget()
        column = QVBoxLayout(step)
        column.setContentsMargins(0, 8, 0, 0)
        choose = QPushButton("Choose photos…")
        choose.setObjectName("secondaryButton")
        choose.clicked.connect(self._choose)
        column.addWidget(choose)
        self.photos_label = QLabel(
            f"Flat, in good light, with the whole receipt in view. A long receipt can be up "
            f"to {MAX_PHOTOS} photos, top to bottom. 1 AI call per receipt; the photos "
            f"aren't kept.")
        self.photos_label.setObjectName("questionDescription")
        self.photos_label.setWordWrap(True)
        column.addWidget(self.photos_label)
        column.addStretch()
        return step

    def _choose(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Photos of one receipt", "", "Images (*.jpg *.jpeg *.png *.webp)")
        if paths:
            self.choose_photos(paths)

    def choose_photos(self, paths):
        paths = list(paths)[:MAX_PHOTOS]
        try:
            self._photos = [Path(path).read_bytes() for path in paths]
        except OSError as error:
            self._show_error(f"Could not open that photo: {error}")
            return
        self.photos_label.setText("Chosen: " + ", ".join(Path(p).name for p in paths))
        self.read_button.setEnabled(bool(self._photos))
        self._show_error("")

    # ---------- 2. the AI reads it ----------

    def _read(self):
        if not self._photos or self._worker is not None:
            return
        self._show_error("")
        self.read_button.setEnabled(False)
        self._steps.setCurrentWidget(self.loading)
        self.loading.start(READING_MESSAGES)
        self._worker = TaskWorker(self._reader.read, self._photos)
        self._worker.done.connect(self.show_receipt)
        self._worker.failed.connect(self._read_failed)
        self._worker.finished.connect(self._worker_finished)
        self._worker.start()

    def _worker_finished(self):
        self._worker = None

    def _read_failed(self, message):
        self.loading.stop()
        self._steps.setCurrentIndex(0)
        self.read_button.setEnabled(True)
        self._show_error(f"The receipt couldn't be read: {message}")

    # ---------- 3. the user checks each line ----------

    def show_receipt(self, receipt):
        self.loading.stop()
        data = receipt.to_json(self._items)
        layout = QVBoxLayout(self._review)
        layout.setContentsMargins(0, 0, 0, 0)

        top = QGridLayout()
        top.addWidget(QLabel("Shop"), 0, 0)
        self.store_box = QComboBox()
        self.store_box.setEditable(True)
        self.store_box.addItems(self._prices.stores())
        self.store_box.setCurrentText(data["store"])
        top.addWidget(self.store_box, 0, 1)
        top.addWidget(QLabel("Total paid  $"), 0, 2)
        self.total_input = QLineEdit("" if data["total"] is None else f"{data['total']:.2f}")
        self.total_input.setMaximumWidth(120)
        top.addWidget(self.total_input, 0, 3)
        top.setColumnStretch(1, 1)
        layout.addLayout(top)
        if data["total"] is not None and abs(data["total"] - data["lines_total"]) > 0.05:
            note = QLabel(f"The lines add up to ${data['lines_total']:.2f}: some may have been "
                          "missed, or there was a discount on the whole bill.")
            note.setObjectName("questionDescription")
            note.setWordWrap(True)
            layout.addWidget(note)

        plan_row = QHBoxLayout()
        self.for_plan = QCheckBox("Count it towards what you paid for your current plan")
        self.for_plan.setChecked(self._add_spending is not None)
        self.for_plan.setEnabled(self._add_spending is not None)
        if self._add_spending is None:
            self.for_plan.setToolTip("Save your plan first." if self._items
                                     else "There's no current plan.")
        plan_row.addWidget(self.for_plan)
        self.mode_box = QComboBox()
        if self._paid_before is not None:
            self.mode_box.addItem(f"Add to the ${self._paid_before:.2f} entered before", "add")
            self.mode_box.addItem(f"Replace the ${self._paid_before:.2f} entered before",
                                  "replace")
            self.mode_box.setToolTip("Add for another receipt; replace if you scanned this "
                                     "one before.")
        self.mode_box.setVisible(self._paid_before is not None and self._add_spending is not None)
        self.for_plan.toggled.connect(lambda on: self.mode_box.setEnabled(on))
        plan_row.addWidget(self.mode_box)
        plan_row.addStretch()
        layout.addLayout(plan_row)

        on_list = sum(1 for line in data["lines"] if line["item"])
        title = QLabel(f"{len(data['lines'])} lines"
                       + (f" · {on_list} on your shopping list" if self._items else ""))
        title.setObjectName("groupLabel")
        layout.addWidget(title)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        holder = QWidget()
        grid = QGridLayout(holder)
        grid.setColumnStretch(0, 2)
        grid.setColumnStretch(2, 1)
        for column, text in enumerate(("On the receipt", "Price", "Food name",
                                       "On your list", "", "")):
            header = QLabel(text)
            header.setObjectName("questionDescription")
            grid.addWidget(header, 0, column)
        self._rows = []
        for number, line in enumerate(data["lines"], start=1):
            what = QLabel(line["text"] + (f"\n{line['quantity']} × ${line['unit_price']:.2f}"
                                          if line["quantity"] > 1 else ""))
            grid.addWidget(what, number, 0)
            grid.addWidget(QLabel(f"${line['price']:.2f}"), number, 1)
            name = QLineEdit(line["name"])
            name.setPlaceholderText("Not food")
            name.setMaxLength(40)
            grid.addWidget(name, number, 2)
            item = QComboBox()
            item.addItem("Not on your list", None)
            for entry in self._items:
                item.addItem(title_case(entry) + (" ✓" if entry in self._bought else ""), entry)
            if line["item"]:
                item.setCurrentIndex(item.findData(line["item"]))
            item.setEnabled(bool(self._items))
            grid.addWidget(item, number, 3)
            use_price = QCheckBox("Use this price")
            use_price.setChecked(line["use_price"])
            grid.addWidget(use_price, number, 4)
            pantry = QCheckBox()
            pantry.setChecked(line["pantry"])
            grid.addWidget(pantry, number, 5)

            def label_pantry(_index=None, box=pantry, chosen=item):
                listed = chosen.currentData()
                box.setText("Tick as bought" if listed and listed not in self._bought
                            else "Add to pantry")
            item.currentIndexChanged.connect(label_pantry)
            label_pantry()
            self._rows.append((line, name, item, use_price, pantry))
        grid.setRowStretch(len(data["lines"]) + 1, 1)
        scroll.setWidget(holder)
        layout.addWidget(scroll, 1)

        self._steps.setCurrentWidget(self._review)
        self.read_button.hide()
        self.use_button.show()
        self.use_button.setDefault(True)
        apply_theme(self)

    def _use(self):
        try:
            lines = [ChosenLine.clean({**line, "name": name.text(), "item": item.currentData(),
                                       "use_price": use_price.isChecked(),
                                       "pantry": pantry.isChecked()}, self._items)
                     for line, name, item, use_price, pantry in self._rows]
            text = self.total_input.text().strip().lstrip("$")
            total = float(text) if text else None
        except ValueError as error:
            self._show_error(str(error) if "could not convert" not in str(error)
                             else "Type the total in dollars, e.g. 21.85.")
            return
        try:
            done = apply_receipt(lines, self.store_box.currentText(), prices=self._prices,
                                 pantry=self._pantry, tick=self._tick, bought=self._bought)
            done["counted"] = False
            if self.for_plan.isChecked() and self._add_spending is not None \
                    and (done["paid"] or total):
                self._add_spending(done["paid"], total, self.mode_box.currentData() or "add")
                done["counted"] = True
        except (ValueError, LookupError, sqlite3.Error) as error:
            self._show_error(str(error))
            return
        self.outcome = done
        self.accept()

    def _show_error(self, message):
        self.error_label.setText(message)
        self.error_label.setVisible(bool(message))

    # a summary for the page that opened the dialog
    @staticmethod
    def describe(done):
        parts = []
        if done["prices"]:
            parts.append(f"{len(done['prices'])} price{'s' if len(done['prices']) != 1 else ''}"
                         " saved")
        if done["pantry"]:
            parts.append(f"{len(done['pantry'])} item{'s' if len(done['pantry']) != 1 else ''}"
                         " in your pantry")
        if done["counted"]:
            parts.append("counted towards what you paid")
        return "From your receipt: " + ", ".join(parts) + "." if parts \
            else "Nothing on the receipt was ticked."
