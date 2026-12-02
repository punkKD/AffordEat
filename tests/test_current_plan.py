import json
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
from Meals.grocery_item import GroceryItem
from Meals.meal import Meal
from Meals.meal_plan import MealPlan
from Meals.meal_plan_request import MealPlanRequest
from Recipes.recipe_store import RecipeStore


def make_plan(budget=20, spares=()):
    meal = Meal.from_dict({"name": "Egg Fried Rice", "ingredients": [
        {"name": "eggs", "product": "Egg carton", "estimated_price_sgd": 3.2}]})
    spare_meals = [Meal.from_dict({"name": name, "ingredients": [
        {"name": "tofu", "product": "Tofu", "estimated_price_sgd": 1.5}]}) for name in spares]
    return MealPlan([meal], [GroceryItem("eggs", "Egg carton", 3.2),
                             GroceryItem("rice", "Rice 1kg", 2.5)],
                    MealPlanRequest(budget, 1, ["rice"], []), spare_meals)


class CurrentPlanTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db_name = str(Path(folder.name) / "affordeat")
        create_history_table(self.db_name, "meal_plans")
        self.data = DataManager(DBStorage("sqlite", self.db_name, "meal_plans"))

    def test_no_plan_means_no_current_plan(self):
        self.assertIsNone(self.data.get_current_plan())

    def test_the_newest_saved_plan_is_current_and_replaces_the_old_one(self):
        first = self.data.save_plan(make_plan(10))
        second = self.data.save_plan(make_plan(20))
        plan_id, past, bought = self.data.get_current_plan()
        self.assertEqual((plan_id, past.get_data("budget"), bought), (second, 20, {}))
        self.data.set_status(second, "completed")
        self.assertIsNone(self.data.get_current_plan())     # the replaced one doesn't return
        self.assertNotEqual(first, second)

    def test_bought_ticks_are_kept(self):
        plan_id = self.data.save_plan(make_plan(), {"eggs": date(2026, 12, 20)})
        self.data.set_bought(plan_id, {"eggs": date(2026, 12, 20), "rice": None})
        self.assertEqual(self.data.get_current_plan()[2],
                         {"eggs": date(2026, 12, 20), "rice": None})
        with self.assertRaises(ValueError):
            self.data.set_status(plan_id, "lost")

    def test_an_old_database_keeps_only_its_newest_plan_current(self):
        with sqlite3.connect(f"{self.db_name}.db") as connection:
            connection.execute("DROP TABLE meal_plans")
            connection.execute("""CREATE TABLE meal_plans (
                id INTEGER PRIMARY KEY AUTOINCREMENT, date_created TEXT NOT NULL,
                budget DECIMAL(8, 2), number_of_meals INTEGER, ingredients TEXT,
                dietary_requirements TEXT, meals TEXT, shopping_list TEXT,
                estimated_total_sgd DECIMAL(8, 2), budget_remaining_sgd DECIMAL(8, 2),
                within_budget BOOLEAN, budget_feasible BOOLEAN)""")
        connection.close()
        old = DataManager(DBStorage("sqlite", self.db_name, "meal_plans"))
        # rows saved the old way, before the status column existed
        for budget in (10, 30):
            row = make_plan(budget).to_dict()
            del row["budget_mode"]                  # not a column back then

            for column in ("ingredients", "dietary_requirements", "meals", "shopping_list"):
                row[column] = json.dumps(row[column])
            with sqlite3.connect(f"{self.db_name}.db") as connection:
                connection.execute(
                    f"INSERT INTO meal_plans ({', '.join(row)}) VALUES "
                    f"({', '.join('?' for _ in row)})", list(row.values()))
            connection.close()
        create_history_table(self.db_name, "meal_plans")
        self.assertEqual(old.get_current_plan()[1].get_data("budget"), 30)
        create_history_table(self.db_name, "meal_plans")    # running again changes nothing
        self.assertEqual(old.get_current_plan()[1].get_data("budget"), 30)


class RestoreThroughServiceTests(unittest.TestCase):
    def test_the_plan_comes_back_with_its_shopping_list_spares_and_ticks(self):
        with tempfile.TemporaryDirectory() as folder:
            db_name = str(Path(folder) / "affordeat")
            create_history_table(db_name, "meal_plans")
            data = DataManager(DBStorage("sqlite", db_name, "meal_plans"))
            recipes = RecipeStore(db_name)
            service = MealPlanService(None, build_logic_manager(), data, None, recipes)
            self.assertIsNone(service.current_plan())

            plan_id = service.save_plan(make_plan(spares=["Tofu Soup"]))
            service.remember_bought(plan_id, {"rice": date(2027, 6, 1)})
            restored_id, plan, bought, saved_on = service.current_plan()
            self.assertEqual(restored_id, plan_id)
            self.assertEqual([m.name for m in plan.meals], ["Egg Fried Rice"])
            self.assertEqual([i.name for i in plan.shopping_list], ["eggs", "rice"])
            self.assertAlmostEqual(plan.total_cost(), 5.7)
            self.assertEqual([m.name for m in plan.spare_meals], ["Tofu Soup"])
            self.assertEqual(bought, {"rice": date(2027, 6, 1)})
            self.assertTrue(saved_on)

            service.finish_plan(plan_id)
            self.assertIsNone(service.current_plan())


if __name__ == "__main__":
    unittest.main()
