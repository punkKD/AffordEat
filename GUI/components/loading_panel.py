from PySide6.QtCore import QElapsedTimer, QTimer
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QProgressBar, QVBoxLayout

# what the app is doing while it waits, shown one after another. The last message
# stays up (going back to the first would look like the work started again)
MEAL_PLAN_MESSAGES = [
    "Checking your diet and allergies…",
    "Asking the AI chef for budget-friendly meals…",
    "Estimating FairPrice prices…",
    "Picking the cheapest meals…",
    "Taking out what's already in your pantry…",
    "Writing your shopping list…",
    "Almost there…",
]
READ_REQUEST_MESSAGES = [
    "Reading your request…",
    "Finding your budget and number of meals…",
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


# a moving bar with messages that change every few seconds, plus the time waited.
# start() when the work begins, stop() when it ends (it hides itself)
class LoadingPanel(QFrame):
    INTERVAL_MS = 2500

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("loadingPanel")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(8)
        row = QHBoxLayout()
        self.message_label = QLabel()
        self.message_label.setObjectName("loadingMessage")
        self.message_label.setWordWrap(True)
        row.addWidget(self.message_label, 1)
        self.time_label = QLabel()
        self.time_label.setObjectName("loadingTime")
        row.addWidget(self.time_label)
        layout.addLayout(row)
        self.bar = QProgressBar()
        self.bar.setObjectName("loadingBar")
        self.bar.setRange(0, 0)            # moving, no percentage
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(8)
        layout.addWidget(self.bar)

        self._messages = []
        self._index = 0
        self._clock = QElapsedTimer()
        self._timer = QTimer(self)
        self._timer.setInterval(500)
        self._timer.timeout.connect(self._tick)
        self.hide()

    @property
    def running(self):
        return self._timer.isActive()

    def start(self, messages):
        self._messages = list(messages) or ["Working…"]
        self._index = 0
        self._clock.start()
        self.message_label.setText(self._messages[0])
        self.time_label.setText("0s")
        self._timer.start()
        self.show()

    def stop(self):
        self._timer.stop()
        self.hide()

    def _tick(self):
        elapsed = self._clock.elapsed()
        index = min(elapsed // self.INTERVAL_MS, len(self._messages) - 1)
        if index != self._index:
            self._index = index
            self.message_label.setText(self._messages[index])
        self.time_label.setText(f"{elapsed // 1000}s")
