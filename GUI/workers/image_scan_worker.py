from PySide6.QtCore import QThread, Signal


class ImageScanWorker(QThread):
    scan_completed = Signal(object, object)
    failed = Signal(str)

    def __init__(self, scanner, image_path):
        super().__init__()
        self.__scanner = scanner
        self.__image_path = image_path

    def run(self):
        try:
            detections = self.__scanner.scan(self.__image_path)
            self.scan_completed.emit(detections, self.__scanner.last_image)
        except Exception as error:
            message = str(error).strip() or type(error).__name__
            self.failed.emit(message)
