import json
import sqlite3
from contextlib import closing
from datetime import datetime

from Meals.meal import Meal


# "My Recipes": meals the user saved from a plan, with their ingredients and method,
# kept in the same SQLite database as the pantry. A name can only be saved once
class RecipeStore:
    TABLE = "saved_recipes"

    def __init__(self, db_name: str):
        self.__db_path = f"{db_name}.db"
        with closing(sqlite3.connect(self.__db_path)) as connection, connection:
            connection.execute(f"""
                CREATE TABLE IF NOT EXISTS {self.TABLE} (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL UNIQUE COLLATE NOCASE,
                    recipe_json TEXT NOT NULL,
                    saved_at TEXT NOT NULL
                )
            """)

    # saves the meal, replacing a saved recipe with the same name
    def save(self, meal: Meal) -> None:
        with closing(sqlite3.connect(self.__db_path)) as connection, connection:
            connection.execute(
                f"""INSERT INTO {self.TABLE} (name, recipe_json, saved_at) VALUES (?, ?, ?)
                    ON CONFLICT(name) DO UPDATE SET recipe_json = excluded.recipe_json,
                                                    saved_at = excluded.saved_at""",
                (meal.name.strip(), json.dumps(meal.to_dict()),
                 datetime.now().astimezone().isoformat(timespec="seconds")))

    # every saved recipe, newest first. A damaged row is skipped rather than crashing
    def list(self) -> list[Meal]:
        with closing(sqlite3.connect(self.__db_path)) as connection:
            rows = connection.execute(
                f"SELECT recipe_json FROM {self.TABLE} ORDER BY saved_at DESC, id DESC").fetchall()
        recipes = []
        for (recipe_json,) in rows:
            try:
                recipes.append(Meal.from_dict(json.loads(recipe_json)))
            except (TypeError, ValueError, KeyError):
                continue
        return recipes

    def delete(self, name: str) -> bool:
        with closing(sqlite3.connect(self.__db_path)) as connection, connection:
            cursor = connection.execute(f"DELETE FROM {self.TABLE} WHERE name = ?",
                                        (name.strip(),))
        return cursor.rowcount > 0

    def is_saved(self, name: str) -> bool:
        with closing(sqlite3.connect(self.__db_path)) as connection:
            row = connection.execute(f"SELECT 1 FROM {self.TABLE} WHERE name = ?",
                                     (name.strip(),)).fetchone()
        return row is not None

    def count(self) -> int:
        with closing(sqlite3.connect(self.__db_path)) as connection:
            return connection.execute(f"SELECT COUNT(*) FROM {self.TABLE}").fetchone()[0]
