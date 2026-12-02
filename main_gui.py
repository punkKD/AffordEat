
import sys

from PySide6.QtWidgets import QApplication
from GUI.main_window import MainWindow
from GUI.styles.apply_theme import use_light_mode


def main():
    app = QApplication(sys.argv)
    use_light_mode(app)

    window = MainWindow()
    window.show()

    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
