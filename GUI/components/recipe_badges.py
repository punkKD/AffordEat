from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QGuiApplication, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QWidget

from GUI.components.flow_layout import FlowLayout
from Meals.recipe_levels import badges_for

ICON_DIR = Path(__file__).resolve().parent.parent / "assets" / "icons"


# an icon from GUI/assets/icons as a sharp pixmap, e.g. icon_pixmap("spice_2", 20)
@lru_cache(maxsize=128)
def icon_pixmap(name, size=20):
    ratio = QGuiApplication.primaryScreen().devicePixelRatio() \
        if QGuiApplication.primaryScreen() else 1.0
    pixmap = QPixmap(int(size * ratio), int(size * ratio))
    pixmap.fill(Qt.GlobalColor.transparent)
    renderer = QSvgRenderer(str(ICON_DIR / f"{name}.svg"))
    painter = QPainter(pixmap)
    renderer.render(painter, QRectF(0, 0, size * ratio, size * ratio))
    painter.end()
    pixmap.setDevicePixelRatio(ratio)
    return pixmap


# one badge: icon + short text, with the full explanation as a tooltip
class RecipeBadge(QFrame):
    def __init__(self, badge, icon_size=20, show_label=True):
        super().__init__()
        self.setObjectName("recipeBadge")
        self.setProperty("kind", badge.kind)
        self.badge = badge
        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 4, 10 if show_label else 8, 4)
        layout.setSpacing(6)
        icon = QLabel()
        icon.setObjectName("badgeIcon")
        icon.setPixmap(icon_pixmap(badge.icon_name, icon_size))
        layout.addWidget(icon)
        if show_label:
            text = QLabel(badge.label)
            text.setObjectName("badgeText")
            layout.addWidget(text)
        self.setToolTip(badge.detail)
        self.setAccessibleName(badge.detail)


# the row of badges for a meal: time, steps, equipment, spice, difficulty and prep.
# Shows nothing for a meal planned before recipes existed
class RecipeBadgeRow(QWidget):
    def __init__(self, meal, icon_size=20):
        super().__init__()
        self.setObjectName("recipeBadgeRow")
        layout = FlowLayout(self, spacing=6)
        layout.setContentsMargins(0, 0, 0, 0)
        self.badges = badges_for(meal)
        for badge in self.badges:
            layout.addWidget(RecipeBadge(badge, icon_size))
        self.setVisible(bool(self.badges))
