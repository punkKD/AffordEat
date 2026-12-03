import json
import math
import sqlite3
from contextlib import closing
from datetime import date, datetime

from Accounts import session
from Data.DataStorage import DataStorage
from Data.PastData import PastData
from Meals.spending import Spending


HISTORY_COLUMNS = [
    "date_created", "budget", "number_of_meals", "ingredients", "dietary_requirements",
    "meals", "shopping_list", "estimated_total_sgd", "budget_remaining_sgd",
    "within_budget", "budget_feasible", "budget_mode",
]
# columns stored as JSON text, because SQLite has no list type
JSON_COLUMNS = ["ingredients", "dietary_requirements", "meals", "shopping_list"]

# a saved plan's status: the plan the user is cooking from now ('active', at most one),
# one they marked as done ('completed'), or one a newer saved plan took over ('replaced')
ACTIVE, COMPLETED, REPLACED = "active", "completed", "replaced"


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
                budget_feasible BOOLEAN,
                status TEXT NOT NULL DEFAULT 'active',
                bought TEXT,
                budget_mode TEXT NOT NULL DEFAULT 'strict',
                household_id INTEGER NOT NULL DEFAULT 1,
                spending TEXT
            );
        """)
        # older databases: add the columns; only the newest plan stays the current one
        columns = {row[1] for row in connection.execute(f"PRAGMA table_info({table_name})")}
        if "status" not in columns:
            connection.execute(f"ALTER TABLE {table_name} ADD COLUMN status TEXT "
                               f"NOT NULL DEFAULT '{ACTIVE}'")
            connection.execute(f"UPDATE {table_name} SET status = '{REPLACED}' "
                               f"WHERE id < (SELECT MAX(id) FROM {table_name})")
        if "budget_mode" not in columns:
            connection.execute(f"ALTER TABLE {table_name} ADD COLUMN budget_mode TEXT "
                               "NOT NULL DEFAULT 'strict'")
        if "bought" not in columns:
            # shopping-list name -> expiry date of the pack put in the pantry (JSON)
            connection.execute(f"ALTER TABLE {table_name} ADD COLUMN bought TEXT")
        if "spending" not in columns:
            # what the user actually paid (Meals/spending.py), as JSON
            connection.execute(f"ALTER TABLE {table_name} ADD COLUMN spending TEXT")
        if "household_id" not in columns:
            # each household has its own plans; the ones from before are household 1's
            connection.execute(f"ALTER TABLE {table_name} ADD COLUMN household_id "
                               "INTEGER NOT NULL DEFAULT 1")
        connection.commit()
    finally:
        connection.close()


# saves meal plans to the database and loads the latest one back (Kelven).
# Each household has its own plans (Accounts/session.py says whose)
class DataManager:
    def __init__(self, storage: DataStorage) -> None:
        self.storage = storage   # a DBStorage, which knows its db_name and table_name

    # returns the latest saved plan as PastData, or None if nothing is saved yet.
    # Uses load_all_data: load_data prints an error on an empty table (results[-1] fails)
    def get_past_data(self) -> PastData | None:
        rows = self.storage.load_all_data(self.storage.db_name, self.storage.table_name)
        household = session.household_id()
        rows = [row for row in rows if row.get("household_id", 1) == household]
        if not rows:
            return None
        return PastData(self.__decode(rows[-1]))

    # saves one finished MealPlan as one row; returns its id (None if unknown).
    # It becomes the current plan: an older active plan is marked replaced
    def save_plan(self, meal_plan, bought=None) -> int | None:
        row = self.__encode(meal_plan.to_dict())
        plan_id = self.storage.save_data(self.storage.db_name, self.storage.table_name,
                                         HISTORY_COLUMNS + ["household_id"],
                                         [row[column] for column in HISTORY_COLUMNS]
                                         + [session.household_id()])
        if isinstance(plan_id, int):
            with self.__connect() as connection, connection:
                connection.execute(
                    f"UPDATE {self.storage.table_name} SET status = ? "
                    "WHERE status = ? AND id != ? AND household_id = ?",
                    (REPLACED, ACTIVE, plan_id, session.household_id()))
            if bought:
                self.set_bought(plan_id, bought)
        return plan_id

    # ---------- the current plan ----------

    # (plan id, PastData, bought) for the plan the user is cooking from, or None.
    # bought: shopping-list name -> expiry of the pack put in the pantry (or None)
    def get_current_plan(self):
        found = self.__one("WHERE status = ? ORDER BY id DESC LIMIT 1", (ACTIVE,))
        return None if found is None else found[:3]

    # ---------- the history ----------

    # (plan id, PastData, bought, status) for any saved plan, or None
    def get_plan(self, plan_id: int):
        return self.__one("WHERE id = ?", (plan_id,))

    # the newest saved plans first, as short summaries for a list. A damaged row is
    # left out rather than breaking the whole list
    def list_plans(self, limit: int = 50) -> list[dict]:
        with self.__connect() as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                f"SELECT * FROM {self.storage.table_name} WHERE household_id = ? "
                "ORDER BY id DESC LIMIT ?", (session.household_id(), limit)).fetchall()
        plans = []
        for row in rows:
            row = dict(row)
            try:
                data = self.__decode(row)
            except RuntimeError:
                continue
            bought = self.__bought(row)
            plans.append({
                "id": row["id"], "date_created": data["date_created"],
                "status": row.get("status") or ACTIVE,
                "meal_names": [meal.get("name", "") for meal in data["meals"]],
                "budget": data["budget"], "budget_mode": data.get("budget_mode") or "strict",
                "estimated_total_sgd": data["estimated_total_sgd"],
                "item_count": len(data["shopping_list"]),
                "bought_count": sum(item.get("name") in bought
                                    for item in data["shopping_list"]),
                # what was paid, against the estimate when it was saved; None if not entered
                "spending": self.__spending(row).compare(data["shopping_list"]),
            })
        return plans

    def __one(self, where, parameters):
        with self.__connect() as connection:
            connection.row_factory = sqlite3.Row
            where = where.replace("WHERE ", "WHERE household_id = ? AND ", 1)
            row = connection.execute(f"SELECT * FROM {self.storage.table_name} {where}",
                                     (session.household_id(), *parameters)).fetchone()
        if row is None:
            return None
        row = dict(row)
        return row["id"], PastData(self.__decode(row)), self.__bought(row),             row.get("status") or ACTIVE

    @staticmethod
    def __spending(row) -> Spending:
        try:
            return Spending.from_json(json.loads(row.get("spending") or "{}"))
        except ValueError:
            return Spending()

    # (what was paid, the shopping list as it was saved) for a saved plan, or None. The
    # comparison uses the prices saved with the plan, not ones corrected since
    def get_spending(self, plan_id: int):
        with self.__connect() as connection:
            connection.row_factory = sqlite3.Row
            row = connection.execute(
                f"SELECT spending, shopping_list FROM {self.storage.table_name} "
                "WHERE id = ? AND household_id = ?", (plan_id, session.household_id())).fetchone()
        if row is None:
            return None
        try:
            items = json.loads(row["shopping_list"] or "[]")
        except ValueError:
            items = []
        return self.__spending(dict(row)), items

    def set_spending(self, plan_id: int, spending: Spending) -> None:
        with self.__connect() as connection, connection:
            connection.execute(
                f"UPDATE {self.storage.table_name} SET spending = ? "
                "WHERE id = ? AND household_id = ?",
                (None if spending.empty else json.dumps(spending.to_json()), plan_id,
                 session.household_id()))

    @staticmethod
    def __bought(row):
        try:
            saved = json.loads(row.get("bought") or "{}")
            return {str(name): date.fromisoformat(expiry) if expiry else None
                    for name, expiry in saved.items()}
        except (ValueError, TypeError, AttributeError):
            return {}

    def set_status(self, plan_id: int, status: str) -> None:
        if status not in (ACTIVE, COMPLETED, REPLACED):
            raise ValueError(f"Unknown plan status: {status}")
        with self.__connect() as connection, connection:
            connection.execute(f"UPDATE {self.storage.table_name} SET status = ? "
                               "WHERE id = ? AND household_id = ?",
                               (status, plan_id, session.household_id()))

    # remembers which shopping-list items were ticked as bought
    def set_bought(self, plan_id: int, bought: dict) -> None:
        with self.__connect() as connection, connection:
            connection.execute(f"UPDATE {self.storage.table_name} SET bought = ? WHERE id = ?",
                               (json.dumps({name: expiry.isoformat() if expiry else None
                                            for name, expiry in bought.items()}), plan_id))

    def __connect(self):
        return closing(sqlite3.connect(f"{self.storage.db_name}.db"))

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
