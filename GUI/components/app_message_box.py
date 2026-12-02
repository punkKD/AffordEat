
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QMessageBox,
    QWidget,
)


class AppMessageBox(QDialog):
    """Reusable Smart Grocer message dialog."""

    Button = QMessageBox.StandardButton
    Icon = QMessageBox.Icon

    COLORS = {
        "primary": "#218344",
        "primary_hover": "#176B38",
        "text": "#1F2937",
        "muted": "#64748B",
        "border": "#E2E8F0",
        "background": "#FFFDF7",
        "info": "#2563EB",
        "success": "#218344",
        "warning": "#D97706",
        "error": "#DC2626",
    }

    def __init__(
        self,
        title,
        message,
        icon=QMessageBox.Icon.Information,
        buttons=QMessageBox.StandardButton.Ok,
        parent=None,
        default_button=None,
        kind=None,
        labels=None,
    ):
        super().__init__(parent)
        # optional button text, e.g. {QMessageBox.StandardButton.Yes: "Start new plan"}
        labels = labels or {}

        self._result_button = QMessageBox.StandardButton.NoButton

        self.setWindowTitle(title)
        self.setModal(True)
        self.setObjectName("appMessageBox")
        self.setMinimumWidth(420)
        self.setMaximumWidth(520)

        self.setStyleSheet(self._stylesheet())

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(24, 24, 24, 20)
        main_layout.setSpacing(20)

        # Main content: icon + title + message
        content_layout = QHBoxLayout()
        content_layout.setSpacing(16)

        icon_label = QLabel()
        icon_label.setObjectName("dialogIcon")
        icon_label.setFixedSize(44, 44)
        icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        symbol, color = self._icon_details(icon, kind)
        icon_label.setText(symbol)
        icon_label.setStyleSheet(
            f"""
            QLabel#dialogIcon {{
                background-color: {color}15;
                color: {color};
                border-radius: 12px;
                font-size: 25px;
                font-weight: bold;
            }}
            """
        )

        content_layout.addWidget(
            icon_label,
            alignment=Qt.AlignmentFlag.AlignTop,
        )

        text_layout = QVBoxLayout()
        text_layout.setSpacing(8)

        title_label = QLabel(title)
        title_label.setObjectName("dialogTitle")
        title_label.setWordWrap(True)
        text_layout.addWidget(title_label)

        message_label = QLabel(message)
        message_label.setObjectName("dialogMessage")
        message_label.setWordWrap(True)
        text_layout.addWidget(message_label)

        content_layout.addLayout(text_layout, 1)
        main_layout.addLayout(content_layout)

        # Divider
        divider = QFrame()
        divider.setFrameShape(QFrame.Shape.HLine)
        divider.setObjectName("dialogDivider")
        main_layout.addWidget(divider)

        # Buttons
        button_layout = QHBoxLayout()
        button_layout.setSpacing(10)
        button_layout.addStretch()

        button_definitions = [
            (QMessageBox.StandardButton.Cancel, "Cancel"),
            (QMessageBox.StandardButton.No, "No"),
            (QMessageBox.StandardButton.Yes, "Yes, reuse"),
            (QMessageBox.StandardButton.Ok, "OK"),
            (QMessageBox.StandardButton.Save, "Save"),
            (QMessageBox.StandardButton.Retry, "Retry"),
            (QMessageBox.StandardButton.Discard, "Discard"),
            (QMessageBox.StandardButton.Close, "Close"),
        ]

        primary_candidates = [
            QMessageBox.StandardButton.Yes,
            QMessageBox.StandardButton.Ok,
            QMessageBox.StandardButton.Save,
            QMessageBox.StandardButton.Retry,
        ]

        primary_button = next(
            (
                candidate
                for candidate in primary_candidates
                if buttons & candidate
            ),
            None,
        )

        for button_type, button_text in button_definitions:
            if not (buttons & button_type):
                continue

            button = QPushButton(labels.get(button_type, button_text))
            button.setCursor(
                Qt.CursorShape.PointingHandCursor
            )
            button.setMinimumHeight(38)

            if button_type == primary_button:
                button.setObjectName("dialogPrimaryButton")
            else:
                button.setObjectName("dialogSecondaryButton")

            button.clicked.connect(
                lambda checked=False, result=button_type:
                self._finish(result)
            )

            if default_button == button_type:
                button.setDefault(True)

            button_layout.addWidget(button)

        main_layout.addLayout(button_layout)
        self.adjustSize()

    def _finish(self, result):
        self._result_button = result
        self.done(int(result))

    def reject(self):
        self._result_button = QMessageBox.StandardButton.Cancel
        super().reject()

    def exec(self):
        super().exec()
        return self._result_button

    def _icon_details(self, icon, kind):
        if kind == "success":
            return "✓", self.COLORS["success"]

        icons = {
            QMessageBox.Icon.Information:
                ("i", self.COLORS["info"]),
            QMessageBox.Icon.Question:
                ("?", self.COLORS["info"]),
            QMessageBox.Icon.Warning:
                ("!", self.COLORS["warning"]),
            QMessageBox.Icon.Critical:
                ("×", self.COLORS["error"]),
        }

        return icons.get(
            icon,
            ("i", self.COLORS["info"]),
        )

    def _stylesheet(self):
        return f"""
            QDialog#appMessageBox {{
                background-color: {self.COLORS["background"]};
            }}

            QLabel#dialogTitle {{
                color: {self.COLORS["text"]};
                font-size: 17px;
                font-weight: 700;
                background: transparent;
            }}

            QLabel#dialogMessage {{
                color: {self.COLORS["muted"]};
                font-size: 13px;
                background: transparent;
            }}

            QFrame#dialogDivider {{
                background-color: {self.COLORS["border"]};
                border: none;
                max-height: 1px;
            }}

            QPushButton#dialogPrimaryButton {{
                background-color: {self.COLORS["primary"]};
                color: white;
                border: none;
                border-radius: 8px;
                padding: 9px 20px;
                font-size: 13px;
                font-weight: 600;
                min-width: 80px;
            }}

            QPushButton#dialogPrimaryButton:hover {{
                background-color: {self.COLORS["primary_hover"]};
            }}

            QPushButton#dialogSecondaryButton {{
                background-color: white;
                color: {self.COLORS["text"]};
                border: 1px solid {self.COLORS["border"]};
                border-radius: 8px;
                padding: 9px 18px;
                font-size: 13px;
                min-width: 65px;
            }}

            QPushButton#dialogSecondaryButton:hover {{
                background-color: #F1F5F9;
            }}
        """

    @classmethod
    def information(cls, parent, title, message):
        return cls(
            title,
            message,
            QMessageBox.Icon.Information,
            parent=parent,
        ).exec()

    @classmethod
    def success(cls, parent, title, message):
        return cls(
            title,
            message,
            QMessageBox.Icon.Information,
            parent=parent,
            kind="success",
        ).exec()

    @classmethod
    def warning(cls, parent, title, message):
        return cls(
            title,
            message,
            QMessageBox.Icon.Warning,
            parent=parent,
        ).exec()

    @classmethod
    def critical(cls, parent, title, message):
        return cls(
            title,
            message,
            QMessageBox.Icon.Critical,
            parent=parent,
        ).exec()

    @classmethod
    def question(
        cls,
        parent,
        title,
        message,
        buttons=None,
        default_button=QMessageBox.StandardButton.Yes,
        labels=None,
    ):
        if buttons is None:
            buttons = (
                QMessageBox.StandardButton.Yes
                | QMessageBox.StandardButton.No
            )

        return cls(
            title,
            message,
            QMessageBox.Icon.Question,
            buttons,
            parent,
            default_button,
            labels=labels,
        ).exec()
