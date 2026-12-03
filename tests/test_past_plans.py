import os
import sqlite3
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app_context import build_logic_manager
from Data.DBStorage import DBStorage
from Data.DataManager import DataManager, create_history_table
from meal_plan_service import MealPlanService
from Prices.price_store import PriceStore
from Recipes.recipe_store import RecipeStore
from tests.test_current_plan import make_plan


class PastPlanTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db_name = str(Path(folder.name) / "affordeat")
        create_history_table(self.db_name, "meal_plans")
        self.data = DataManager(DBStorage("sqlite", self.db_name, "meal_plans"))
        self.prices = PriceStore(self.db_name)
        self.service = MealPlanService(None, build_logic_manager(), self.data,
                                       recipe_store=RecipeStore(self.db_name),
                                       price_store=self.prices)

    def test_the_history_lists_the_newest_first(self):
        first = self.service.save_plan(make_plan(10), {"eggs": date(2026, 12, 20)})
        self.service.finish_plan(first)
        second = self.service.save_plan(make_plan(20))
        plans = self.service.past_plans()
        self.assertEqual([(p["id"], p["status"]) for p in plans],
                         [(second, "active"), (first, "completed")])
        self.assertEqual(plans[1]["meal_names"], ["Egg Fried Rice"])
        self.assertEqual((plans[1]["bought_count"], plans[1]["item_count"]), (1, 2))
        self.assertEqual(plans[1]["estimated_total_sgd"], 5.7)

    def test_a_damaged_plan_is_left_out_of_the_list(self):
        good = self.service.save_plan(make_plan())
        bad = self.service.save_plan(make_plan())
        with sqlite3.connect(f"{self.db_name}.db") as connection:
            connection.execute("UPDATE meal_plans SET meals = 'not json' WHERE id = ?", (bad,))
        connection.close()
        self.assertEqual([p["id"] for p in self.service.past_plans()], [good])

    def test_using_a_past_plan_again_makes_a_fresh_current_copy(self):
        old = self.service.save_plan(make_plan(10, spares=("Tofu Stew",)),
                                     {"eggs": date(2026, 12, 20)})
        self.service.finish_plan(old)
        self.service.save_plan(make_plan(20))
        self.prices.report("eggs", "Cheaper eggs", 2.0, "Giant", "in_store")

        new = self.service.reuse_plan(old)
        plan_id, plan, bought, _saved_on = self.service.current_plan()
        self.assertEqual(plan_id, new)
        self.assertEqual(bought, {})                                   # nothing bought yet
        self.assertEqual(plan.request.budget, 10)
        self.assertEqual([m.name for m in plan.spare_meals], ["Tofu Stew"])
        self.assertEqual(plan.shopping_list[0].estimated_price_sgd, 2.0)   # latest price
        statuses = {p["id"]: p["status"] for p in self.service.past_plans()}
        self.assertEqual(statuses[old], "completed")                  # left as it was
        self.assertEqual(list(statuses.values()).count("active"), 1)

        seen, seen_bought, _date, status = self.service.past_plan(old)
        self.assertEqual((status, list(seen_bought)), ("completed", ["eggs"]))
        self.assertIsNone(self.service.past_plan(999))
        with self.assertRaises(LookupError):
            self.service.reuse_plan(999)

    def test_the_desktop_dialog_lists_plans_and_picks_one(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication
        from GUI.dialogs.past_plans_dialog import PastPlansDialog
        QApplication.instance() or QApplication([])
        old = self.service.save_plan(make_plan(10))
        self.service.finish_plan(old)
        current = self.service.save_plan(make_plan(20))
        dialog = PastPlansDialog(self.service)
        self.assertEqual(dialog.plan_list.count(), 2)
        self.assertFalse(dialog.use_button.isEnabled())       # the newest is current
        self.assertIn("Egg Fried Rice", dialog.details.toPlainText())
        dialog.plan_list.setCurrentRow(1)
        self.assertTrue(dialog.use_button.isEnabled())
        dialog.use_button.click()
        self.assertEqual(dialog.chosen_id, old)
        self.assertNotEqual(old, current)


if __name__ == "__main__":
    unittest.main()
