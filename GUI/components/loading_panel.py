import math

from PySide6.QtCore import QElapsedTimer, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QProgressBar, QVBoxLayout,
                               QWidget)

# what the app is doing while it waits, shown one after another. The last message
# stays up (going back to the first would look like the work started again)
MEAL_PLAN_MESSAGES = [
    "Deciphering what you just said…",
    "Calling all chefs to brainstorm…",
    "Chefs assembled…",
    "Cooking up their suggestions…",
]
# when one AI service fails and the next one is tried
CHEF_SWITCH_MESSAGES = [
    "Firing the chef who likes pineapple on pizza…",
    "Finding the missing ingredient…",
    "Found it. The fired chef hid it.",
    "What an idiot sandwich…",
    "Cooking up their suggestions…",
]
# only once the AI has replied
PRESENTING_MESSAGE = "Presenting your dishes…"

READ_REQUEST_MESSAGES = [
    "Deciphering what you just said…",
    "Writing down your budget and meals…",
    "Noting what you have at home…",
]
APPLIANCE_MESSAGES = [
    "Searching for this model online…",
    "Reading the product pages…",
    "Working out what it can cook…",
    "Almost there…",
]
SCAN_MESSAGES = [
    "Looking at your photo…",
    "Spotting the ingredients…",
    "Reading labels and expiry dates…",
    "Almost there…",
]


# a pan with an egg flipping in it, so it's clear the app is working, not frozen
class PanAnimation(QWidget):
    FLIP_MS = 1400      # one toss of the egg

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(92, 72)
        self._clock = QElapsedTimer()
        self._clock.start()
        self._timer = QTimer(self)
        self._timer.setInterval(33)          # about 30 frames a second
        self._timer.timeout.connect(self.update)

    def start(self):
        self._clock.restart()
        self._timer.start()

    def stop(self):
        self._timer.stop()

    def paintEvent(self, event):
        t = (self._clock.elapsed() % self.FLIP_MS) / self.FLIP_MS     # 0..1 per toss
        hop = math.sin(math.pi * t) if t < 0.6 else 0.0               # in the air 60%
        tilt = -8 * math.sin(math.pi * min(t / 0.15, 1)) if t < 0.15 else 0.0

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        centre = QPointF(38, 54)

        # steam, drifting up and fading
        for index, x in enumerate((26, 38, 50)):
            phase = (t + index / 3) % 1
            colour = QColor(156, 163, 175, int(140 * (1 - phase)))
            painter.setPen(QPen(colour, 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            y = 38 - 18 * phase
            path = QPainterPath(QPointF(x, y + 8))
            path.cubicTo(QPointF(x - 4, y + 5), QPointF(x + 4, y + 2), QPointF(x, y - 1))
            painter.drawPath(path)

        painter.save()
        painter.translate(centre)
        painter.rotate(tilt)
        # handle, then the pan seen slightly from above
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#5B4A1F"))
        painter.drawRoundedRect(QRectF(26, -3, 28, 7), 3, 3)
        painter.setBrush(QColor("#374151"))
        painter.drawEllipse(QRectF(-30, -9, 60, 20))
        painter.setBrush(QColor("#1F2937"))
        painter.drawEllipse(QRectF(-26, -7, 52, 14))

        # the egg: up and over, squashing a little when it lands
        lift = 30 * hop
        spin = 360 * (t / 0.6) if t < 0.6 else 0
        squash = 1.0 if t < 0.6 else 1 + 0.12 * math.sin(math.pi * min((t - 0.6) / 0.2, 1))
        painter.translate(0, -2 - lift)
        painter.rotate(spin)
        painter.scale(squash, 1 / squash)
        painter.setBrush(QColor("#FFFFFF"))
        painter.drawEllipse(QRectF(-14, -6, 28, 12))
        painter.setBrush(QColor("#F59E0B"))
        painter.drawEllipse(QRectF(-4, -4, 8, 8))
        painter.restore()
        painter.end()


# the pan, a message that changes every few seconds, a moving bar and the time waited.
# start() when the work begins, stop() when it ends (it hides itself)
class LoadingPanel(QFrame):
    INTERVAL_MS = 2500

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("loadingPanel")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 10, 16, 10)
        layout.setSpacing(14)
        self.pan = PanAnimation()
        layout.addWidget(self.pan)

        right = QVBoxLayout()
        right.setSpacing(8)
        row = QHBoxLayout()
        self.message_label = QLabel()
        self.message_label.setObjectName("loadingMessage")
        self.message_label.setWordWrap(True)
        row.addWidget(self.message_label, 1)
        self.time_label = QLabel()
        self.time_label.setObjectName("loadingTime")
        row.addWidget(self.time_label)
        right.addLayout(row)
        self.bar = QProgressBar()
        self.bar.setObjectName("loadingBar")
        self.bar.setRange(0, 0)            # moving, no percentage
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(8)
        right.addWidget(self.bar)
        layout.addLayout(right, 1)

        self._queue = []                   # messages still to show
        self._next_change = 0              # ms since start
        self._clock = QElapsedTimer()
        self._timer = QTimer(self)
        self._timer.setInterval(250)
        self._timer.timeout.connect(self._tick)
        self.hide()

    @property
    def running(self):
        return self._timer.isActive()

    def start(self, messages):
        self._clock.start()
        self._timer.start()
        self.pan.start()
        self.play(messages)
        self.time_label.setText("0s")
        self.show()

    # shows these messages now, one after another, instead of the rest of the old ones
    def play(self, messages):
        self._queue = list(messages) or ["Working…"]
        self._show_next()

    # one last message that stays until stop()
    def finish(self, message):
        self._queue = [message]
        self._show_next()

    def stop(self):
        self._timer.stop()
        self.pan.stop()
        self.hide()

    def _show_next(self):
        self.message_label.setText(self._queue.pop(0))
        self._next_change = self._elapsed() + self.INTERVAL_MS

    def _elapsed(self):
        return self._clock.elapsed() if self._clock.isValid() else 0

    def _tick(self):
        elapsed = self._elapsed()
        if self._queue and elapsed >= self._next_change:
            self._show_next()
        self.time_label.setText(f"{elapsed // 1000}s")
