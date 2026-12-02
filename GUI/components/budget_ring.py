from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QWidget

# a round meter: how much of the budget the plan uses. The track is a lighter step of
# the fill's own green; the fill turns amber near the limit and red when over. The
# state is also written out beside it, so it never relies on colour alone
TRACK = QColor("#D1FAE5")
FILL = {"ok": QColor("#22A05A"), "near": QColor("#F59E0B"), "over": QColor("#DC2626")}
EMPTY_TRACK = QColor("#EFE3BF")
TEXT = QColor("#1F2937")
MUTED = QColor("#6B7280")
NEAR_LIMIT = 0.9          # 90% used: amber


def budget_state(spent, budget):
    if not budget or budget <= 0:
        return "none"
    used = spent / budget
    return "over" if used > 1 else "near" if used >= NEAR_LIMIT else "ok"


class BudgetRing(QWidget):
    THICKNESS = 14

    def __init__(self, size=168, parent=None):
        super().__init__(parent)
        self.setFixedSize(size, size)
        self._spent = 0.0
        self._budget = 0.0

    def set_values(self, spent, budget):
        self._spent, self._budget = max(spent or 0, 0), max(budget or 0, 0)
        state = budget_state(self._spent, self._budget)
        if state == "none":
            self.setToolTip("No saved plan yet")
            self.setAccessibleName("Budget: no saved plan yet")
        else:
            left = self._budget - self._spent
            summary = (f"${self._spent:.2f} of ${self._budget:.2f} used, "
                       + (f"${left:.2f} left" if left >= 0 else f"${-left:.2f} over"))
            self.setToolTip(summary)
            self.setAccessibleName(f"Budget: {summary}")
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        inset = self.THICKNESS / 2 + 1
        ring = QRectF(inset, inset, self.width() - 2 * inset, self.height() - 2 * inset)
        state = budget_state(self._spent, self._budget)

        pen = QPen(EMPTY_TRACK if state == "none" else TRACK, self.THICKNESS)
        pen.setCapStyle(Qt.PenCapStyle.FlatCap)
        painter.setPen(pen)
        painter.drawEllipse(ring)

        if state != "none" and self._spent > 0:
            share = min(self._spent / self._budget, 1.0)
            pen = QPen(FILL[state], self.THICKNESS)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap if share < 1 else Qt.PenCapStyle.FlatCap)
            painter.setPen(pen)
            # Qt angles are 1/16 degree, counter-clockwise from 3 o'clock: start at
            # 12 o'clock and go clockwise
            painter.drawArc(ring, 90 * 16, int(-share * 360 * 16))

        # the amount left in the middle: the one number this card leads with
        if state == "none":
            figure, caption = "–", "no plan yet"
        else:
            left = self._budget - self._spent
            figure = f"${abs(left):.2f}" if abs(left) < 1000 else f"${abs(left):.0f}"
            caption = "left" if left >= 0 else "over budget"
        font = QFont("Segoe UI")
        font.setPixelSize(30 if len(figure) <= 6 else 24)
        font.setWeight(QFont.Weight.Bold)
        painter.setFont(font)
        painter.setPen(TEXT)
        middle = self.height() / 2
        painter.drawText(QRectF(0, middle - 30, self.width(), 36),
                         Qt.AlignmentFlag.AlignCenter, figure)
        font.setPixelSize(13)
        font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(font)
        painter.setPen(MUTED)
        painter.drawText(QRectF(0, middle + 6, self.width(), 20),
                         Qt.AlignmentFlag.AlignCenter, caption)
        painter.end()
