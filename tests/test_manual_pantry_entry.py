import os
import sys
import unittest
from contextlib import redirect_stdout
from io import StringIO
from types import SimpleNamespace
from unittest.mock import Mock, call, patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from IO.io_manager import IOManager
from main import SmartGrocerApp


class ManualPantryEntryTests(unittest.TestCase):
    def test_manual_entry_prompt_retries_invalid_answer(self):
        output = StringIO()
        with patch("builtins.input", side_effect=["maybe", "yes"]):
            with redirect_stdout(output):
                result = IOManager().ask_type_items_instead()

        self.assertTrue(result)
        self.assertIn("Please enter y or n.", output.getvalue())

    def test_manual_entry_prompt_returns_false_when_declined(self):
        with patch("builtins.input", return_value="no"):
            self.assertFalse(IOManager().ask_type_items_instead())

    def test_manual_entry_is_only_opened_after_confirmation(self):
        app = SmartGrocerApp.__new__(SmartGrocerApp)
        io = Mock()
        pantry_io = Mock()
        pantry = Mock()
        app._SmartGrocerApp__io = io
        app._SmartGrocerApp__pantry_io = pantry_io
        app._SmartGrocerApp__pantry = pantry

        io.ask_type_items_instead.return_value = False
        app._SmartGrocerApp__offer_manual_entry()
        pantry_io.add_pantry_items.assert_not_called()

        io.ask_type_items_instead.return_value = True
        app._SmartGrocerApp__offer_manual_entry()
        pantry_io.add_pantry_items.assert_called_once_with(pantry)

    def test_typed_pantry_items_get_details_and_existing_items_are_confirmed(self):
        app = SmartGrocerApp.__new__(SmartGrocerApp)
        pantry = Mock()
        pantry.has_item.side_effect = lambda name: name.lower() == "rice"
        pantry_io = Mock()
        pantry_io.ask_bought_more.return_value = ["rice"]
        details = [object(), object(), object()]
        pantry_io.ask_item_details.side_effect = details
        app._SmartGrocerApp__pantry = pantry
        app._SmartGrocerApp__pantry_io = pantry_io
        request = SimpleNamespace(
            ingredients_at_home=["rice", "eggs", "rice", "milk"]
        )

        with redirect_stdout(StringIO()):
            app._SmartGrocerApp__save_to_pantry(request)

        pantry_io.ask_bought_more.assert_called_once_with(pantry, ["rice"])
        pantry_io.display_shelf_life_guide.assert_called_once_with()
        self.assertEqual(
            pantry_io.ask_item_details.call_args_list,
            [call("rice"), call("eggs"), call("milk")],
        )
        self.assertEqual(pantry.add_item.call_args_list, [call(item) for item in details])


if __name__ == "__main__":
    unittest.main()
