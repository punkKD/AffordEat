import os
import sys
import unittest
from contextlib import redirect_stdout
from io import StringIO
from unittest.mock import Mock, patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import main


class MainEntrypointTests(unittest.TestCase):
    @patch("main.SmartGrocerApp")
    def test_main_runs_the_oop_application(self, app_class):
        main.main()

        app_class.assert_called_once_with()
        app_class.return_value.run.assert_called_once_with()

    def test_missing_scanner_message_does_not_mention_env_file(self):
        app = main.SmartGrocerApp.__new__(main.SmartGrocerApp)
        app._SmartGrocerApp__io = main.IOManager()
        app._SmartGrocerApp__scanner = None
        output = StringIO()

        with patch.object(main.SmartGrocerApp, "_SmartGrocerApp__offer_manual_entry") as manual_entry:
            with redirect_stdout(output):
                app._SmartGrocerApp__scan_pantry_photo()

        self.assertIn("Image scanning is unavailable", output.getvalue())
        self.assertNotIn("GEMINI_API_KEY", output.getvalue())
        self.assertNotIn(".env", output.getvalue())
        manual_entry.assert_called_once_with()

    # a database error during one menu action is reported, and the menu keeps running (Kah Ding)
    def test_database_error_does_not_crash_the_menu(self):
        app = main.SmartGrocerApp.__new__(main.SmartGrocerApp)
        app._SmartGrocerApp__io = main.IOManager()
        app._SmartGrocerApp__pantry = None
        app._SmartGrocerApp__pantry_io = main.PantryIO()
        app._SmartGrocerApp__profile_io = Mock()     # profile already set up
        app._SmartGrocerApp__profiles = None
        output = StringIO()

        with patch.object(main.PantryIO, "check_expired_items"), \
                patch.object(main.IOManager, "show_main_menu", side_effect=["5", "0"]), \
                patch.object(main.PantryIO, "display_pantry",
                             side_effect=main.sqlite3.OperationalError("database is locked")):
            with redirect_stdout(output):
                app.run()

        self.assertIn("Could not read or save your data: database is locked", output.getvalue())
        self.assertIn("Goodbye!", output.getvalue())


if __name__ == "__main__":
    unittest.main()
