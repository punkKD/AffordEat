import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app_context import build_logic_manager
from Data.DBStorage import DBStorage
from Data.DataManager import DataManager, create_history_table
from meal_plan_service import MealPlanService
from Meals.meal_plan_request import BEST_VALUE, STRICT, MealPlanRequest
from Profile.profile_store import ProfileStore
from Profile.user_profile import UserProfile


def priced(name, price):
    return {"name": name, "ingredients": [
        {"name": f"{name} item", "product": f"{name} pack", "estimated_price_sgd": price}]}


class BudgetModeTests(unittest.TestCase):
    def test_spending_limit(self):
        self.assertEqual(MealPlanRequest(50, 3, [], []).spending_limit, 50)
        self.assertEqual(MealPlanRequest(50, 3, [], [], budget_mode=BEST_VALUE).spending_limit,
                         55)
        with self.assertRaises(ValueError):
            MealPlanRequest(50, 3, [], [], budget_mode="splurge")

    def test_best_value_keeps_a_meal_strict_would_drop(self):
        meals = [priced("A", 20), priced("B", 20), priced("C", 13)]   # $53 in all
        logic = build_logic_manager()
        strict = logic.build_final_meal_plan(meals, MealPlanRequest(50, 3, [], []))
        self.assertEqual(len(strict.meals), 2)
        self.assertTrue(strict.is_within_budget())
        best = logic.build_final_meal_plan(
            meals, MealPlanRequest(50, 3, [], [], budget_mode=BEST_VALUE))
        self.assertEqual(len(best.meals), 3)
        self.assertFalse(best.is_within_budget())          # honest: it is over the budget
        self.assertTrue(best.is_within_spending_limit())   # but within what was allowed

    def test_the_ai_is_told_the_priority(self):
        class FakeAI:
            def generate_meal_plan(self, user_information, on_switch=None):
                self.received = user_information
                return {"meals": [priced("Egg Rice", 3)]}

        with tempfile.TemporaryDirectory() as folder:
            profiles = ProfileStore(str(Path(folder) / "affordeat"))
            profiles.save(UserProfile())
            ai = FakeAI()
            service = MealPlanService(ai, build_logic_manager(), None, profiles)
            plan = service.generate_plan(MealPlanRequest(40, 1, [], [], budget_mode=BEST_VALUE),
                                         persist=False)
            self.assertIn("best value", ai.received["budget_priority"])
            self.assertIn("44.00", ai.received["budget_priority"])
            self.assertEqual(plan.request.budget_mode, BEST_VALUE)   # the profile kept it

    def test_the_mode_is_saved_with_the_plan(self):
        with tempfile.TemporaryDirectory() as folder:
            db_name = str(Path(folder) / "affordeat")
            create_history_table(db_name, "meal_plans")
            data = DataManager(DBStorage("sqlite", db_name, "meal_plans"))
            logic = build_logic_manager()
            for mode in (BEST_VALUE, STRICT):
                plan = logic.build_final_meal_plan(
                    [priced("A", 10)], MealPlanRequest(30, 1, [], [], budget_mode=mode))
                data.save_plan(plan)
                self.assertEqual(data.get_past_data().to_request().budget_mode, mode)


if __name__ == "__main__":
    unittest.main()
