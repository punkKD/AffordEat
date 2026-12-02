import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from Data.DBStorage import DBStorage
from Data.DataManager import DataManager, create_history_table
from Meals.grocery_item import GroceryItem
from Meals.meal import Meal
from Meals.meal_plan import MealPlan
from Meals.meal_plan_request import MealPlanRequest


class HistoryStorageTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        db_name = str(Path(self.temp_dir.name) / "smart_grocer")
        create_history_table(db_name, "meal_plans")
        self.data = DataManager(DBStorage("sqlite", db_name, "meal_plans"))

    def tearDown(self):
        self.temp_dir.cleanup()

    def make_plan(self, budget):
        request = MealPlanRequest(budget, 1, ["rice"], ["vegetarian"])
        meal = Meal.from_dict({
            "name": "Egg Fried Rice",
            "ingredients": [
                {"name": "eggs", "product": "Egg carton", "estimated_price_sgd": 3.2}
            ],
        })
        return MealPlan(
            [meal],
            [GroceryItem("eggs", "Egg carton", 3.2)],
            request,
        )

    def test_returns_none_when_no_plan_has_been_saved(self):
        self.assertIsNone(self.data.get_past_data())

    def test_saves_and_reloads_the_latest_plan(self):
        self.data.save_plan(self.make_plan(10))
        self.data.save_plan(self.make_plan(20))

        past_data = self.data.get_past_data()

        self.assertEqual(past_data.get_data("budget"), 20)
        self.assertEqual(past_data.get_data("number_of_meals"), 1)
        self.assertEqual([meal.name for meal in past_data.get_meals()], ["Egg Fried Rice"])
        self.assertEqual(past_data.get_data("shopping_list")[0]["name"], "eggs")
        self.assertAlmostEqual(past_data.get_data("estimated_total_sgd"), 3.2)


if __name__ == "__main__":
    unittest.main()
