import io
import os
import sqlite3
from datetime import date
from pathlib import Path

from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
    QPushButton
)

from GUI.components.barcode_card import BarcodeCard
from GUI.components.detected_items_card import DetectedItemsCard
from GUI.components.loading_panel import LoadingPanel, SCAN_MESSAGES
from GUI.components.image_upload_card import ImageUploadCard
from GUI.components.selected_image_card import SelectedImageCard
from GUI.styles.apply_theme import apply_theme
from GUI.styles.tokens import Spacing
from GUI.workers.image_scan_worker import ImageScanWorker
from ImageScanner.image_annotator import ImageAnnotator
from Pantry.pantry_item import PantryItem
from Pantry.shelf_life import estimate_expiry
from GUI.components.text import title_case


# boxed copies are saved in scans/detected (Kah Ding)
DEFAULT_SCAN_DIR = Path(
    os.getenv("AFFORDEAT_SCAN_DIR") or Path(__file__).resolve().parents[2] / "scans"
)


class ScanItemPage(QWidget):
    # open_receipt: opens Scan a receipt (the planner's, so it knows the current plan)
    def __init__(self, pantry_manager, scanner, annotator=None, barcode_store=None,
                 open_receipt=None):
        super().__init__()
        self._pantry = pantry_manager
        self._scanner = scanner
        self._annotator = annotator or ImageAnnotator(str(DEFAULT_SCAN_DIR / "detected"))
        self._worker = None
        self._image_path = ""
        self._preview_pixmap = QPixmap()
        self._detection_rows = []
        self.setObjectName("scanItemPage")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(Spacing.XL, 28, Spacing.XL, 28)
        layout.setSpacing(Spacing.MD)

        title = QLabel("Scan Items")
        title.setObjectName("pageTitle")
        layout.addWidget(title)

        subtitle = QLabel(
            "Look up a product's barcode, or upload a photo of your groceries and AI will "
            "identify the items for your review."
        )
        subtitle.setObjectName("subtitle")
        subtitle.setWordWrap(True)
        layout.addWidget(subtitle)

        # barcodes: Open Food Facts, no AI (GUI/components/barcode_card.py)
        self.barcode_card = None
        if barcode_store is not None:
            self.barcode_card = BarcodeCard(barcode_store, pantry_manager)
            layout.addWidget(self.barcode_card)

        # receipts: 1 AI call (GUI/dialogs/receipt_dialog.py)
        self.receipt_button = None
        if open_receipt is not None and scanner is not None:
            receipt_row = QHBoxLayout()
            receipt_text = QLabel("<b>Scan a receipt</b>: its prices become yours, what you "
                                  "bought goes into the pantry, and it counts towards what "
                                  "you paid for your plan.")
            receipt_text.setObjectName("questionDescription")
            receipt_text.setWordWrap(True)
            receipt_row.addWidget(receipt_text, 1)
            self.receipt_button = QPushButton("Scan a receipt… · 1 AI call")
            self.receipt_button.setObjectName("secondaryButton")
            self.receipt_button.clicked.connect(open_receipt)
            receipt_row.addWidget(self.receipt_button)
            layout.addLayout(receipt_row)

        self.status_label = QLabel()
        self.status_label.setObjectName("scanStatusLabel")
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label)
        self.scan_loading = LoadingPanel()
        layout.addWidget(self.scan_loading)
        
        self.scan_another_button = QPushButton("Scan Another Image")
        self.scan_another_button.setObjectName("greenButton")
        self.scan_another_button.hide()

        self.scan_another_button.clicked.connect(self._reset_scan)

        layout.addWidget(self.scan_another_button)

        self._steps = QStackedWidget()
        self.upload_card = ImageUploadCard()
        self.selected_image_card = SelectedImageCard()
        self.results_card = DetectedItemsCard()
        self._steps.addWidget(self.upload_card)
        self._steps.addWidget(self.selected_image_card)
        self._steps.addWidget(self.results_card)
        self._steps.setCurrentWidget(self.upload_card)
        layout.addWidget(self._steps, 1)

        self.upload_card.image_requested.connect(self._choose_image)
        self.selected_image_card.change_image_requested.connect(self._choose_image)
        self.selected_image_card.scan_requested.connect(self._start_scan)
        self.results_card.add_requested.connect(self._add_selected)
        self.results_card.selection_changed.connect(self._update_add_button)

        self.upload_button = self.upload_card.choose_button
        self.scan_button = self.selected_image_card.scan_button
        self.file_label = self.selected_image_card.file_label
        self.preview_label = self.selected_image_card.preview_label
        self.results_hint = self.results_card.results_hint
        self.results_area = self.results_card.results_area
        self.results_layout = self.results_card.results_layout
        self.add_button = self.results_card.add_button
        self._detection_rows = self.results_card.detection_rows

        apply_theme(self)

    @property
    def is_busy(self):
        return self._worker is not None and self._worker.isRunning()

    def _choose_image(self):
        formats = (
            " ".join(f"*{extension}" for extension in self._scanner.supported_formats)
            if self._scanner is not None
            else "*.jpg *.jpeg *.png *.webp"
        )
        image_path, _ = QFileDialog.getOpenFileName(
            self,
            "Choose a grocery image",
            "",
            f"Images ({formats})",
        )
        if not image_path:
            return

        self._image_path = image_path
        self._preview_pixmap = QPixmap(image_path)
        self.selected_image_card.set_image(
            Path(image_path).name,
            self._preview_pixmap,
        )
        self.scan_button.setEnabled(True)
        self.status_label.clear()
        self._clear_results("Review the detected items after scanning.")
        self._steps.setCurrentWidget(self.selected_image_card)

    def _start_scan(self):
    
        if not self._image_path or self.is_busy:
            return
        if self._scanner is None:
            self.status_label.setText(
                "AI image scanning is unavailable. Configure Gemini access and try again."
            )
            return

        self._clear_results("Scanning image with AI...")
        self.status_label.clear()
        self.scan_loading.start(SCAN_MESSAGES)
        self.selected_image_card.set_status("Scanning...")
        self.upload_button.setEnabled(False)
        self.selected_image_card.change_button.setEnabled(False)
        self.scan_button.setEnabled(False)
        self._worker = ImageScanWorker(self._scanner, self._image_path)
        self._worker.scan_completed.connect(self._on_scan_completed)
        self._worker.failed.connect(self._on_scan_failed)
        self._worker.finished.connect(self._on_scan_finished)
        self._worker.start()

    def _on_scan_completed(self, detections, image):
        if image is not None:
            self._preview_pixmap = self._pixmap_from_image(image)
            self.selected_image_card.set_preview(self._preview_pixmap)

        self._detection_rows = self.results_card.set_detections(detections)
        self._show_highlighted(detections, image)
        if not detections:
            self.results_hint.setText("No grocery items were found in this image.")
            self.status_label.setText("Scan complete.")
        else:
            self.results_hint.setText(
                "Review the detected items and adjust quantities before adding them to your pantry."
            )
            self.status_label.setText(
                f"Found {len(detections)} item"
                f"{'s' if len(detections) != 1 else ''}. Review before adding."
            )
        self._steps.setCurrentWidget(self.results_card)
        self._update_add_button()

    def _on_scan_failed(self, message):
        self.status_label.setText(f"Could not scan this image: {message}")
        self.selected_image_card.set_status("Could not scan. Try again.")
        self._steps.setCurrentWidget(self.selected_image_card)

    def _on_scan_finished(self):
        self.scan_loading.stop()
        self.upload_button.setEnabled(True)
        self.selected_image_card.change_button.setEnabled(True)
        self.scan_button.setEnabled(bool(self._image_path))
        self._worker = None

    # draws a numbered box round each item, saves the copy in scans/detected and shows it
    # beside the list, so the user sees what the AI highlighted (Kah Ding)
    def _show_highlighted(self, detections, image):
        if image is None or not detections:
            self.results_card.clear_highlighted_image()
            return
        if not any(detection.boxes for detection in detections):
            self.results_card.set_highlighted_image(
                self._preview_pixmap,
                note="The AI named these items but did not mark where they are.",
            )
            return
        try:
            annotated = self._annotator.annotate(image, detections)
        except (OSError, ValueError) as error:
            self.results_card.set_highlighted_image(
                self._preview_pixmap, note=f"Could not draw the boxes: {error}")
            return
        saved_path = None
        note = ""
        try:
            saved_path = self._annotator.save(annotated, self._image_path)
        except OSError as error:
            note = f"Boxed copy not saved: {error}."
        self.results_card.set_highlighted_image(
            self._pixmap_from_image(annotated), saved_path, note)

    def _update_add_button(self, *_):
        self.results_card.update_add_button()
        
    def _reset_scan(self):
        # Reset selected image
        self._image_path = ""
        self._preview_pixmap = QPixmap()

        # Clear previous results
        self._clear_results()

        # Clear status
        self.status_label.clear()

        # Hide reset button
        self.scan_another_button.hide()

        # Return to upload screen
        self._steps.setCurrentWidget(self.upload_card)

    def _add_selected(self):
        selected = [
            (detection, quantity.value(), checkbox)
            for detection, checkbox, quantity in self._detection_rows
            if checkbox.isChecked()
        ]
        if not selected:
            return

        added = []
        for detection, quantity, checkbox in selected:
            try:
                self._pantry.add_item(
                    PantryItem(
                        detection.name,
                        quantity,
                        "",
                        date.today(),
                        estimate_expiry(detection.name),
                    )
                )
            except (OSError, sqlite3.Error, TypeError, ValueError) as error:
                QMessageBox.warning(
                    self,
                    "Could not add item",
                    f"Could not add {title_case(detection.name)}: {error}\n"
                    + (
                        f"Added before the error: {', '.join(added)}."
                        if added
                        else "No items were added."
                    ),
                )
                checkbox.setChecked(False)
                self.status_label.setText(
                    "Some items could not be added. Review the remaining selections and retry."
                )
                self._update_add_button()
                return
            added.append(title_case(detection.name))
            checkbox.setChecked(False)

        self._clear_results()
        self.status_label.setText(
            f"Successfully added {', '.join(added)} to your pantry!"
        )

        self.scan_another_button.show()

        # Return to upload screen
        self._steps.setCurrentWidget(self.upload_card)

    def _clear_results(self, hint=""):
        self._detection_rows = self.results_card.set_detections([])
        self.results_card.clear_highlighted_image()
        self.results_hint.setText(hint)

    @staticmethod
    def _pixmap_from_image(image):
        buffer = io.BytesIO()
        image.save(buffer, format="PNG")
        pixmap = QPixmap()
        pixmap.loadFromData(buffer.getvalue())
        return pixmap
