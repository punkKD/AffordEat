from PySide6.QtCore import QThread, Signal


# runs one slow call (e.g. an AI lookup) off the GUI thread, so the window stays responsive
class TaskWorker(QThread):
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, function, *args):
        super().__init__()
        self.__function = function
        self.__args = args

    def run(self):
        try:
            self.done.emit(self.__function(*self.__args))
        except Exception as error:
            self.failed.emit(str(error).strip() or type(error).__name__)
