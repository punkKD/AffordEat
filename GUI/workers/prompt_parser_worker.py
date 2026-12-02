from PySide6.QtCore import QThread, Signal


class PromptParserWorker(QThread):
    parsed = Signal(object, object, object)
    failed = Signal(str)

    def __init__(self, parser, message):
        super().__init__()
        self.__parser = parser
        self.__message = message

    def run(self):
        try:
            draft = self.__parser.parse(self.__message)
            self.parsed.emit(
                draft,
                self.__parser.missing_fields,
                self.__parser.errors,
            )
        except Exception as error:
            message = str(error).strip() or type(error).__name__
            self.failed.emit(message)
