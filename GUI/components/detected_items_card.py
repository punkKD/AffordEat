from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from GUI.styles.tokens import Spacing
from GUI.components.quantity_control import QuantityControl
from ImageScanner.image_annotator import ImageAnnotator
from GUI.components.text import title_case


class DetectedItemsCard(QFrame):
    selection_changed = Signal()
    add_requested = Signal()

    def __init__(self):
        super().__init__()
        self.setObjectName("reviewCard")
        self.detection_rows = []
        self._highlight_pixmap = QPixmap()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(Spacing.LG, Spacing.LG, Spacing.LG, Spacing.LG)
        layout.setSpacing(Spacing.MD)

        header = QHBoxLayout()
        title = QLabel("Review Groceries")
        title.setObjectName("reviewTitle")
        header.addWidget(title)
        header.addStretch()

        self.detected_badge = QLabel("0 detected")
        self.detected_badge.setObjectName("scanDetectedBadge")
        header.addWidget(self.detected_badge)
        layout.addLayout(header)

        self.complete_label = QLabel("Scan complete")
        self.complete_label.setObjectName("scanCompleteLabel")
        layout.addWidget(self.complete_label)

        self.results_hint = QLabel(
            "Review the detected items and adjust quantities before adding them to your pantry."
        )
        self.results_hint.setObjectName("subtitle")
        self.results_hint.setWordWrap(True)
        layout.addWidget(self.results_hint)

        # left: the photo with a numbered box round each item; right: the list to confirm.
        # The numbers and colours match, so "2. Eggs" is the box labelled 2 (Kah Ding)
        body = QHBoxLayout()
        body.setSpacing(Spacing.LG)

        self.highlight_panel = QFrame()
        self.highlight_panel.setObjectName("scanHighlightPanel")
        highlight_layout = QVBoxLayout(self.highlight_panel)
        highlight_layout.setContentsMargins(0, 0, 0, 0)
        highlight_layout.setSpacing(Spacing.SM)
        self.highlight_label = QLabel()
        self.highlight_label.setObjectName("scanHighlightImage")
        self.highlight_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.highlight_label.setMinimumSize(260, 200)
        highlight_layout.addWidget(self.highlight_label, 1)
        self.highlight_caption = QLabel()
        self.highlight_caption.setObjectName("subtitle")
        self.highlight_caption.setWordWrap(True)
        highlight_layout.addWidget(self.highlight_caption)
        self.highlight_panel.hide()
        body.addWidget(self.highlight_panel, 3)

        self.results_area = QScrollArea()
        self.results_area.setObjectName("scanResultsArea")
        self.results_area.setWidgetResizable(True)
        self.results_area.setFrameShape(QFrame.Shape.NoFrame)
        self.results_area.setMinimumHeight(100)
        self.results_content = QFrame()
        self.results_content.setObjectName("scanResultsContent")
        self.results_layout = QVBoxLayout(self.results_content)
        self.results_layout.setContentsMargins(0, 0, 0, 0)
        self.results_layout.setSpacing(Spacing.SM)
        self.results_area.setWidget(self.results_content)
        body.addWidget(self.results_area, 2)
        layout.addLayout(body, 1)

        self.add_button = QPushButton("Add Selected to Pantry")
        self.add_button.setObjectName("greenButton")
        self.add_button.setMinimumHeight(56)
        self.add_button.setEnabled(False)
        self.add_button.clicked.connect(self.add_requested)
        layout.addWidget(self.add_button)

        footer = QLabel(
            "AI can make mistakes. Check the names and quantities before adding."
        )
        footer.setObjectName("subtitle")
        footer.setAlignment(Qt.AlignmentFlag.AlignCenter)
        footer.setWordWrap(True)
        layout.addWidget(footer)

    def set_detections(self, detections):
        self._clear_rows()
        self.detected_badge.setText(f"{len(detections)} detected")

        for number, detection in enumerate(detections, start=1):
            count = max(1, len(detection.boxes))
            row_widget = QFrame()
            row_widget.setObjectName("scanItemRow")
            row = QHBoxLayout(row_widget)
            row.setContentsMargins(0, Spacing.XS, 0, Spacing.XS)
            row.setSpacing(Spacing.SM)

            # a dot in the same colour as this item's box on the photo
            swatch = QLabel()
            swatch.setObjectName("scanItemSwatch")
            swatch.setFixedSize(14, 14)
            swatch.setStyleSheet(
                f"background: {ImageAnnotator.colour_for(number)}; border-radius: 7px;")
            row.addWidget(swatch)

            # items the AI named but could not place are not drawn, so say so
            label = f"{number}. {title_case(detection.name)}"
            if not detection.boxes:
                label += " (not boxed)"
            checkbox = QCheckBox(label)
            checkbox.setObjectName("scanItemCheck")
            checkbox.setChecked(True)
            checkbox.stateChanged.connect(self._selection_changed)
            row.addWidget(checkbox, 1)

            quantity = QuantityControl(count, detection.name)
            row.addWidget(quantity)

            self.results_layout.addWidget(row_widget)
            self.detection_rows.append((detection, checkbox, quantity))

        if self.detection_rows:
            self.results_layout.addStretch()
        self.update_add_button()
        return self.detection_rows

    # shows the photo with the numbered boxes. saved_path: where the copy was saved
    # (scans/detected/...), or None if it could not be saved
    def set_highlighted_image(self, pixmap, saved_path=None, note=""):
        self._highlight_pixmap = pixmap
        if pixmap is None or pixmap.isNull():
            self.clear_highlighted_image()
            return
        caption = note
        if saved_path:
            caption = (caption + " " if caption else "") + f"Saved to {saved_path}"
        self.highlight_caption.setText(caption)
        self.highlight_panel.show()
        self._show_highlight()

    def clear_highlighted_image(self):
        self._highlight_pixmap = QPixmap()
        self.highlight_label.clear()
        self.highlight_caption.clear()
        self.highlight_panel.hide()

    def _show_highlight(self):
        if self._highlight_pixmap.isNull():
            return
        self.highlight_label.setPixmap(
            self._highlight_pixmap.scaled(
                self.highlight_label.size(),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._show_highlight()

    def set_hint(self, message):
        self.results_hint.setText(message)

    def _selection_changed(self, *_):
        self.update_add_button()
        self.selection_changed.emit()

    def update_add_button(self):
        selected_count = sum(
            checkbox.isChecked()
            for _, checkbox, _ in self.detection_rows
        )
        self.add_button.setEnabled(selected_count > 0)
        if selected_count:
            noun = "Item" if selected_count == 1 else "Items"
            self.add_button.setText(f"Add {selected_count} {noun} to Pantry")
        else:
            self.add_button.setText("Add Selected to Pantry")

    def _clear_rows(self):
        while self.results_layout.count():
            item = self.results_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        self.detection_rows.clear()
        self.add_button.setEnabled(False)
