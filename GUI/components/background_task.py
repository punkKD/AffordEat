from PySide6.QtCore import QThread, Signal


# runs one slow call (a web page, an AI call) off the screen's thread, so the window
# doesn't freeze. done(result) or failed(message) arrives back on the screen's thread.
# Keep a reference to the task until it finishes
class BackgroundTask(QThread):
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, work, parent=None):
        super().__init__(parent)
        self._work = work

    def run(self):
        try:
            result = self._work()
        except Exception as error:   # shown to the user; the app keeps running
            self.failed.emit(str(error) or error.__class__.__name__)
            return
        self.done.emit(result)
