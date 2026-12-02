from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QStyle,
    QVBoxLayout,
)

from GUI.styles.tokens import Spacing


class SelectedImageCard(QFrame):
    change_image_requested = Signal()
    scan_requested = Signal()

    def __init__(self):
        super().__init__()
        self.setObjectName("selectedImageCard")
        self._pixmap = QPixmap()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(Spacing.MD, Spacing.MD, Spacing.MD, Spacing.MD)
        layout.setSpacing(Spacing.MD)

        self.preview_label = QLabel()
        self.preview_label.setObjectName("selectedImagePreview")
        self.preview_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_label.setMinimumHeight(220)
        self.preview_label.setMaximumHeight(360)
        self.preview_label.setScaledContents(False)
        layout.addWidget(self.preview_label)

        details = QHBoxLayout()
        details.setSpacing(Spacing.SM)

        image_icon = QLabel()
        image_icon.setObjectName("imageFileIcon")
        image_icon.setPixmap(
            self.style().standardIcon(QStyle.StandardPixmap.SP_FileIcon).pixmap(20, 20)
        )
        details.addWidget(image_icon, alignment=Qt.AlignmentFlag.AlignTop)

        file_details = QVBoxLayout()
        file_details.setSpacing(Spacing.XS)
        self.file_label = QLabel("No image selected")
        self.file_label.setObjectName("selectedImageFilename")
        self.file_label.setWordWrap(True)
        file_details.addWidget(self.file_label)

        self.status_label = QLabel("Ready to scan")
        self.status_label.setObjectName("subtitle")
        file_details.addWidget(self.status_label)
        details.addLayout(file_details, 1)

        self.change_button = QPushButton("Change")
        self.change_button.setObjectName("linkButton")
        self.change_button.clicked.connect(self.change_image_requested)
        details.addWidget(self.change_button, alignment=Qt.AlignmentFlag.AlignVCenter)
        layout.addLayout(details)

        self.scan_button = QPushButton("Scan Groceries")
        self.scan_button.setObjectName("greenButton")
        self.scan_button.setMinimumHeight(64)
        self.scan_button.clicked.connect(self.scan_requested)
        layout.addWidget(self.scan_button)

    def set_image(self, filename, pixmap):
        self.file_label.setText(filename)
        self.status_label.setText("Ready to scan")
        self.set_preview(pixmap)

    def set_preview(self, pixmap):
        self._pixmap = pixmap
        self._show_preview()

    def set_status(self, message):
        self.status_label.setText(message)

    def _show_preview(self):
        if self._pixmap.isNull():
            self.preview_label.clear()
            return
        self.preview_label.setPixmap(
            self._pixmap.scaled(
                self.preview_label.size(),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._show_preview()
