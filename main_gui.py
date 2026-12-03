
import sqlite3
import sys

from PySide6.QtWidgets import QApplication
from Data.backups import Backups
from GUI.main_window import MainWindow
from GUI.styles.apply_theme import use_light_mode


def main():
    app = QApplication(sys.argv)
    use_light_mode(app)

    window = MainWindow()
    # one copy of the database a day, kept in the backups folder next to it
    try:
        Backups(window.context.paths.data_dir).take_daily()
    except (OSError, sqlite3.Error):
        pass
    # the shared catalogue (when set up in .env): one sync in the background
    if window.context.catalogue is not None:
        window.context.catalogue.start(once=True)
    window.show()

    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
