import json
import math
import sqlite3
from datetime import datetime

from Data.DataStorage import DataStorage
from Data.PastData import PastData


HISTORY_COLUMNS = [
    "date_created", "budget", "number_of_meals", "ingredients", "dietary_requirements",
    "meals", "shopping_list", "estimated_total_sgd", "budget_remaining_sgd",
    "within_budget", "budget_feasible",
]
# columns stored as JSON text, because SQLite has no list type
JSON_COLUMNS = ["ingredients", "dietary_requirements", "meals", "shopping_list"]


# creates the meal plan history table if it doesn't exist yet.
# Called at start-up (app_context.py) with the database path and table name
def create_history_table(db_name: str, table_name: str) -> None:
    connection = sqlite3.connect(f"{db_name}.db")
    try:
        connection.execute(f"""
            CREATE TABLE IF NOT EXISTS {table_name} (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                date_created TEXT NOT NULL,
                budget DECIMAL(8, 2),
                number_of_meals INTEGER,
                ingredients TEXT,
                dietary_requirements TEXT,
                meals TEXT,
                shopping_list TEXT,
                estimated_total_sgd DECIMAL(8, 2),
                budget_remaining_sgd DECIMAL(8, 2),
                within_budget BOOLEAN,
                budget_feasible BOOLEAN
            );
        """)
        connection.commit()
    finally:
        connection.close()


# saves meal plans to the database and loads the latest one back (Kelven)
class DataManager:
    def __init__(self, storage: DataStorage) -> None:
        self.storage = storage   # a DBStorage, which knows its db_name and table_name

    # returns the latest saved plan as PastData, or None if nothing is saved yet.
    # Uses load_all_data: load_data prints an error on an empty table (results[-1] fails)
    def get_past_data(self) -> PastData | None:
        rows = self.storage.load_all_data(self.storage.db_name, self.storage.table_name)
        if not rows:
            return None
        return PastData(self.__decode(rows[-1]))

    # saves one finished MealPlan as one row; returns its id (None if unknown)
    def save_plan(self, meal_plan) -> int | None:
        row = self.__encode(meal_plan.to_dict())
        return self.storage.save_data(self.storage.db_name, self.storage.table_name,
                               HISTORY_COLUMNS, [row[column] for column in HISTORY_COLUMNS])

    # prepares MealPlan.to_dict() for SQLite: lists as JSON text, booleans as 0/1 (Kah Ding)
    @staticmethod
    def __encode(plan: dict) -> dict:
        row = dict(plan)
        for column in JSON_COLUMNS:
            row[column] = json.dumps(row[column])
        row["within_budget"] = int(row["within_budget"])
        row["budget_feasible"] = int(row["budget_feasible"])
        return row

    # turns a database row back into the right types and checks it,
    # so a damaged row can't crash the app later (Kah Ding)
    @staticmethod
    def __decode(row: dict) -> dict:
        try:
            data = dict(row)
            for column in JSON_COLUMNS:
                data[column] = json.loads(data[column])
            data["budget"] = float(data["budget"])
            data["number_of_meals"] = int(data["number_of_meals"])
            data["estimated_total_sgd"] = float(data["estimated_total_sgd"])
            data["budget_remaining_sgd"] = float(data["budget_remaining_sgd"])
            data["within_budget"] = bool(data["within_budget"])
            data["budget_feasible"] = bool(data["budget_feasible"])
            datetime.fromisoformat(data["date_created"])
        except (KeyError, TypeError, ValueError) as error:
            raise RuntimeError("Saved meal plan could not be read.") from error

        if (
            not math.isfinite(data["budget"])
            or data["budget"] < 5
            or not 1 <= data["number_of_meals"] <= 21
            or not all(isinstance(item, str) for item in data["ingredients"])
            or not all(isinstance(item, str) for item in data["dietary_requirements"])
            or not all(isinstance(meal, dict) and isinstance(meal.get("name"), str)
                       and isinstance(meal.get("ingredients"), list)
                       for meal in data["meals"])
            or not all(isinstance(item, dict) and isinstance(item.get("name"), str)
                       and isinstance(item.get("estimated_price_sgd"), (int, float))
                       for item in data["shopping_list"])
        ):
            raise RuntimeError("Saved meal plan has an invalid format.")
        return data
