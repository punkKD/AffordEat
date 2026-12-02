import os
import sys
import unittest
from contextlib import redirect_stdout
from datetime import date, timedelta
from io import StringIO
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ImageScanner.detected_ingredient import DetectedIngredient
from Pantry.ingredient_name_matcher import IngredientNameMatcher
from Pantry.pantry_io import PantryIO
from Pantry.pantry_item import PantryItem
from Pantry.pantry_manager import PantryManager
from Pantry.shelf_life import estimate_expiry


# stands in for DBStorage, keeping rows in a list instead of SQLite
class FakeStorage:
    def __init__(self):
        self.rows = []
        self.next_id = 1

    def load_all_data(self, db_name, table_name):
        return [dict(row) for row in self.rows]

    def save_data(self, db_name, table_name, cols, row):
        self.rows.append({"id": self.next_id, **dict(zip(cols, row))})
        self.next_id += 1

    def update_data(self, db_name, table_name, col, new_value, row_id):
        for row in self.rows:
            if row["id"] == row_id:
                row[col] = new_value

    def delete_data(self, db_name, table_name, row_id):
        self.rows = [row for row in self.rows if row["id"] != row_id]


# feeds the answers to input() and returns (result, printed text + every question asked)
def run_with_input(answers, function, *args):
    output = StringIO()
    answers = iter(answers)

    def fake_input(prompt=""):
        print(prompt)   # input() doesn't print its question when mocked, so record it
        return next(answers)

    with patch("builtins.input", side_effect=fake_input), redirect_stdout(output):
        result = function(*args)
    return result, output.getvalue()


class NameMatcherTests(unittest.TestCase):
    def test_plural_and_case_are_the_same_ingredient(self):
        self.assertTrue(IngredientNameMatcher.same_ingredient("Eggs", "egg"))
        self.assertTrue(IngredientNameMatcher.same_ingredient("cherry-tomatoes", "Cherry  Tomato"))
        self.assertFalse(IngredientNameMatcher.same_ingredient("egg", "eggplant"))

    def test_es_and_ves_ingredient_plurals(self):
        pairs = (
            ("peach", "peaches"),
            ("radish", "radishes"),
            ("watercress", "watercresses"),
            ("loaf", "loaves"),
            ("bay leaf", "bay leaves"),
            ("clove", "cloves"),
            ("olive", "olives"),
            ("quiche", "quiches"),
            ("brioche", "brioches"),
        )
        for singular, plural in pairs:
            with self.subTest(plural=plural):
                self.assertTrue(IngredientNameMatcher.same_ingredient(singular, plural))

        self.assertFalse(IngredientNameMatcher.same_ingredient("clof", "cloves"))
        self.assertFalse(IngredientNameMatcher.same_ingredient("peach", "peach juice"))

    def test_closest_finds_typos(self):
        self.assertEqual(IngredientNameMatcher.closest("brocoli", ["broccoli", "rice"]), "broccoli")
        self.assertIsNone(IngredientNameMatcher.closest("milk", ["broccoli", "rice"]))

    def test_correct_words_fixes_each_word(self):
        known = {"chicken", "breast", "rice"}
        self.assertEqual(IngredientNameMatcher.correct_words("chiken brest", known), "chicken breast")
        self.assertEqual(IngredientNameMatcher.correct_words("jasmine rice", known), "jasmine rice")

    def test_valid_names(self):
        self.assertTrue(IngredientNameMatcher.is_valid_name("Spring onion"))
        self.assertFalse(IngredientNameMatcher.is_valid_name("123"))
        self.assertFalse(IngredientNameMatcher.is_valid_name("eggs!!"))


class StackingTests(unittest.TestCase):
    def setUp(self):
        self.storage = FakeStorage()
        self.pantry = PantryManager(self.storage, "test.db")

    def test_plural_stacks_onto_existing_item(self):
        self.pantry.add_item(PantryItem("egg", 6, "pcs"))
        stacked = self.pantry.add_item(PantryItem("Eggs", 3, ""))
        self.assertTrue(stacked)
        self.assertEqual(len(self.pantry.items), 1)
        self.assertEqual(self.pantry.find_item("egg").quantity, 9)
        self.assertEqual(self.storage.rows[0]["quantity"], 9)

    def test_different_units_stay_separate(self):
        self.pantry.add_item(PantryItem("rice", 500, "g"))
        self.assertFalse(self.pantry.add_item(PantryItem("rice", 1, "kg")))
        self.assertEqual(len(self.pantry.items), 2)

    def test_existing_fractional_count_can_be_loaded_and_corrected(self):
        old_batch = PantryItem("egg", 3.3, "pcs")
        data = old_batch.to_dict()
        self.storage.save_data("test.db", self.pantry.TABLE_NAME, self.pantry.COLUMNS,
                               [data[column] for column in self.pantry.COLUMNS])
        self.pantry.load()
        old_batch = self.pantry.items[0]
        self.assertEqual(old_batch.quantity, 3.3)

        with self.assertRaisesRegex(ValueError, "whole number"):
            self.pantry.update_quantity("egg", 2.7, item_id=old_batch.item_id)
        with self.assertRaisesRegex(ValueError, "whole number"):
            self.pantry.add_item(PantryItem("egg", 0.3, "pcs"))

        # Keep new whole eggs separate until the old count is corrected.
        self.assertFalse(self.pantry.add_item(PantryItem("eggs", 2, "")))
        self.pantry.update_quantity("egg", 3, item_id=old_batch.item_id)
        self.pantry.load()
        self.assertEqual([item.quantity for item in self.pantry.items], [3, 2])

    def test_stacking_keeps_different_expiry_batches_separate(self):
        today = date.today()
        later = today + timedelta(days=7)
        sooner = today + timedelta(days=2)
        self.pantry.add_item(PantryItem("milk", 1, "l", today, later))
        self.assertFalse(self.pantry.add_item(PantryItem("milk", 1, "litre", today, sooner)))
        self.assertTrue(self.pantry.add_item(PantryItem("milk", 2, "litres", today, sooner)))
        first, second = self.pantry.items
        self.assertEqual((first.expiry_date, first.quantity), (later, 1))
        self.assertEqual((second.expiry_date, second.quantity), (sooner, 3))
        self.assertIsNone(self.pantry.find_item("milk", item_id=-1))
        self.pantry.remove_item_by_id(second.item_id)
        self.assertEqual([item.item_id for item in self.pantry.items], [first.item_id])


class PantryInputTests(unittest.TestCase):
    def setUp(self):
        self.pantry = PantryManager(FakeStorage(), "test.db")
        self.pantry.add_item(PantryItem("broccoli", 1, "", expiry_date=estimate_expiry("broccoli")))
        self.pantry_io = PantryIO()

    def test_did_you_mean_pantry_item_then_stack(self):
        detections = [DetectedIngredient("brocoli", [(0, 0, 5, 5)])]
        # Enter keeps the list; "maybe" is invalid; "y" accepts the suggestion
        _, output = run_with_input(["", "maybe", "y"], self.pantry_io.add_scanned_items,
                                   self.pantry, detections)
        self.assertIn("Did you mean 'Broccoli' (already in your pantry)?", output)
        self.assertIn("Invalid input: 'maybe'", output)
        self.assertEqual(len(self.pantry.items), 1)
        self.assertEqual(self.pantry.find_item("broccoli").quantity, 2)

    def test_invalid_remove_numbers_are_asked_again(self):
        detections = [DetectedIngredient("onion", [(0, 0, 5, 5)]), DetectedIngredient("garlic")]
        _, output = run_with_input(["7", "abc", "1", ""], self.pantry_io.add_scanned_items,
                                   self.pantry, detections)
        self.assertIn("Invalid input: '7' is not in the list", output)
        self.assertIn("Invalid input: 'abc'", output)
        self.assertIn("Garlic (not boxed in the photo)", output)
        self.assertIsNone(self.pantry.find_item("onion"))
        self.assertIsNotNone(self.pantry.find_item("garlic"))

    def test_item_details_reask_each_invalid_answer(self):
        future = (date.today() + timedelta(days=5)).isoformat()
        answers = ["-1", "two", "2",          # quantity
                   "k9", "kg",                # unit
                   future, "32/13/2026", "",  # purchase date (future, not a date, today)
                   "2000-01-01", ""]          # expiry before purchase, then the estimate
        item, output = run_with_input(answers, self.pantry_io.ask_item_details, "chicken")
        self.assertEqual((item.quantity, item.unit, item.purchase_date), (2, "kg", date.today()))
        self.assertIsNotNone(item.expiry_date)
        for message in ("Invalid quantity: '-1'", "Invalid quantity: 'two'", "Invalid unit: 'k9'",
                        "is in the future", "Invalid date: '32/13/2026'",
                        "can't be before the purchase date"):
            self.assertIn(message, output)

    def test_manual_entry_reasks_fractional_counts_and_accepts_fractional_measurements(self):
        for unit in ("", "pcs", "pieces"):
            with self.subTest(unit=unit):
                item, output = run_with_input(["3.3", unit, "3", "", ""],
                                              self.pantry_io.ask_item_details, "egg")
                self.assertEqual(item.quantity, 3)
                self.assertIn("whole number", output)

        item, _ = run_with_input(["0.5", "kg", "", ""],
                                 self.pantry_io.ask_item_details, "rice")
        self.assertEqual((item.quantity, item.unit), (0.5, "kg"))

    def test_quantity_edit_reasks_for_a_whole_piece_count(self):
        _, output = run_with_input(["3", "1", "2.7", "2", "0"],
                                   self.pantry_io.update_pantry, self.pantry)
        self.assertEqual(self.pantry.find_item("broccoli").quantity, 2)
        self.assertIn("whole number", output)

    def test_manual_add_checks_name_and_suggests_spelling(self):
        answers = ["123", "chiken", "y", "1", "", "", "", "done"]
        _, output = run_with_input(answers, self.pantry_io.add_pantry_items, self.pantry)
        self.assertIn("Invalid item name: '123'", output)
        self.assertIn("Did you mean 'Chicken'?", output)
        self.assertIsNotNone(self.pantry.find_item("chicken"))


if __name__ == "__main__":
    unittest.main()
