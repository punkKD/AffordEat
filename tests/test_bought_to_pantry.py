import os
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from Data.DBStorage import DBStorage
from Data.pantry_table import create_pantry_table
from Pantry.pantry_item import PantryItem
from Pantry.pantry_manager import PantryManager

TODAY = date(2026, 12, 2)


class BoughtToPantryTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = str(Path(folder.name) / "affordeat")
        create_pantry_table(self.db)
        self.pantry = self.make()

    def make(self):
        pantry = PantryManager(DBStorage("sqlite", self.db, PantryManager.TABLE_NAME), self.db)
        pantry.load()
        return pantry

    def packs(self, name):
        return [(item.quantity, item.unit) for item in self.pantry.items
                if item.name == name]

    def test_editing_can_change_the_unit_and_amount_together(self):
        self.pantry.add_item(PantryItem("rice", 1, "pack", TODAY, None))
        (rice,) = [item for item in self.pantry.items if item.name == "rice"]
        self.pantry.update_amount("rice", 500, "g", item_id=rice.item_id)
        self.assertEqual(self.packs("rice"), [(500, "g")])
        self.pantry = self.make()                    # saved, not only in memory
        self.assertEqual(self.packs("rice"), [(500, "g")])
        (rice,) = self.pantry.items
        with self.assertRaises(ValueError):          # count units take whole numbers
            self.pantry.update_amount("rice", 0.5, "pcs", item_id=rice.item_id)
        self.assertEqual(self.packs("rice"), [(500, "g")])

    def test_ticking_adds_one_pack_with_a_guessed_expiry(self):
        expiry = self.pantry.add_bought("spinach", TODAY)
        self.assertEqual(self.packs("spinach"), [(1, "pack")])
        (spinach,) = [item for item in self.pantry.items if item.name == "spinach"]
        self.assertEqual(spinach.purchase_date, TODAY)
        self.assertEqual(spinach.expiry_date, expiry)
        self.assertIsNotNone(expiry)                       # 2 days, from the shelf-life table
        self.assertIn("spinach", self.make().get_ingredient_names())   # saved, not just shown

    def test_unticking_takes_only_that_pack_back_out(self):
        self.pantry.add_item(PantryItem("milk", 500, "ml", TODAY))   # already had some
        expiry = self.pantry.add_bought("milk", TODAY)
        self.assertTrue(self.pantry.remove_bought("milk", expiry))
        self.assertEqual(self.packs("milk"), [(500, "ml")])
        self.assertFalse(self.pantry.remove_bought("milk", expiry))  # nothing left to undo

    def test_buying_two_stacks_and_untick_removes_one(self):
        expiry = self.pantry.add_bought("rice", TODAY)
        self.pantry.add_bought("rice", TODAY)
        self.assertEqual(self.packs("rice"), [(2, "pack")])
        self.pantry.remove_bought("rice", expiry)
        self.assertEqual(self.packs("rice"), [(1, "pack")])


if __name__ == "__main__":
    unittest.main()
