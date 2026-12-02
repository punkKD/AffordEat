from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QStyle,
    QVBoxLayout,
)

from GUI.styles.tokens import Spacing


class ImageUploadCard(QFrame):
    image_requested = Signal()

    def __init__(self):
        super().__init__()
        self.setObjectName("imageUploadZone")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(Spacing.XL, Spacing.XL, Spacing.XL, Spacing.XL)
        layout.setSpacing(Spacing.MD)
        layout.addStretch()

        icon_circle = QLabel()
        icon_circle.setObjectName("uploadIconCircle")
        icon_circle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon_circle.setFixedSize(72, 72)
        icon_circle.setPixmap(
            self.style()
            .standardIcon(QStyle.StandardPixmap.SP_DialogOpenButton)
            .pixmap(32, 32)
        )
        layout.addWidget(icon_circle, alignment=Qt.AlignmentFlag.AlignHCenter)

        title = QLabel("Upload a grocery photo")
        title.setObjectName("uploadTitle")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)

        formats = QLabel("JPG, PNG or WebP")
        formats.setObjectName("subtitle")
        formats.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(formats)

        button_row = QHBoxLayout()
        button_row.addStretch()
        self.choose_button = QPushButton("Choose Image")
        self.choose_button.setObjectName("greenButton")
        self.choose_button.setIcon(
            self.style().standardIcon(QStyle.StandardPixmap.SP_DialogOpenButton)
        )
        self.choose_button.setMinimumHeight(56)
        self.choose_button.clicked.connect(self.image_requested)
        button_row.addWidget(self.choose_button)
        button_row.addStretch()
        layout.addLayout(button_row)
        layout.addStretch()
