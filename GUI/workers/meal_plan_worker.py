from PySide6.QtCore import QThread, Signal


class MealPlanWorker(QThread):
    plan_ready = Signal(object)
    failed = Signal(str)
    switched = Signal(str, str)     # (failed provider, next provider)

    def __init__(self, service, request, persist=True):
        super().__init__()
        self.__service = service
        self.__request = request
        self.__persist = persist

    def run(self):
        try:
            self.plan_ready.emit(
                self.__service.generate_plan(
                    self.__request,
                    persist=self.__persist,
                    on_switch=self.switched.emit,
                )
            )
        except Exception as error:
            message = str(error).strip() or type(error).__name__
            self.failed.emit(message)