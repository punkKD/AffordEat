from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from GUI.components.flow_layout import FlowLayout
from GUI.styles.apply_theme import apply_theme
from Kitchen import features as feature_list


# what an appliance can also do, as chips to tick, e.g. an air fryer that also bakes.
# suggested: what this kind of appliance often can, shown first.
# After Save, .chosen is the ticked features in the usual order
class AbilitiesDialog(QDialog):
    def __init__(self, title, intro, choices, chosen, suggested=(), parent=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(560, 380)
        self.chosen = [f for f in choices if f in chosen]
        self._buttons = {}

        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        heading = QLabel(title)
        heading.setObjectName("sectionTitle")
        layout.addWidget(heading)
        text = QLabel(intro)
        text.setObjectName("questionDescription")
        text.setWordWrap(True)
        layout.addWidget(text)

        groups = [("Often can", [f for f in choices if f in suggested]),
                  ("Others" if suggested else "Can also", [f for f in choices
                                                          if f not in suggested])]
        for title_text, keys in groups:
            if not keys:
                continue
            label = QLabel(title_text)
            label.setObjectName("groupLabel")
            layout.addWidget(label)
            row = FlowLayout(spacing=8)
            for key in keys:
                button = QPushButton(feature_list.label(key))
                button.setObjectName("choiceChip")
                button.setCheckable(True)
                button.setChecked(key in chosen)
                button.setCursor(Qt.CursorShape.PointingHandCursor)
                self._buttons[key] = button
                row.addWidget(button)
            layout.addLayout(row)
        layout.addStretch()

        buttons = QHBoxLayout()
        buttons.addStretch()
        cancel = QPushButton("Cancel")
        cancel.setObjectName("secondaryButton")
        cancel.clicked.connect(self.reject)
        buttons.addWidget(cancel)
        save = QPushButton("Save")
        save.setObjectName("greenButton")
        save.clicked.connect(self._save)
        buttons.addWidget(save)
        layout.addLayout(buttons)
        apply_theme(self)

    def _save(self):
        self.chosen = [key for key, button in self._buttons.items() if button.isChecked()]
        self.accept()
