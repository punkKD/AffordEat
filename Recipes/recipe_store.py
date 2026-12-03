import json
import sqlite3
from contextlib import closing
from datetime import datetime

from Meals.meal import Meal


DEFAULT_USER = 1   # single-user for now, like Kitchen/appliance_store.py
LIKED, DISLIKED = 1, -1   # a thumbs up or down after cooking; 0 means not rated
MAX_NOTES = 1000          # characters in the notes on one of the user's own recipes


def _now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


# the recipe library, in the same SQLite database as the pantry:
#   recipes            every recipe the AI has generated, planned or spare, once per name,
#                      and the user's own (source 'mine', based_on = the recipe they
#                      edited a copy of). The AI never overwrites the user's own recipes.
#                      Own recipes can have notes, and deleting one archives it
#                      (archived_at): hidden from lists and plans until restored
#   saved_recipes      the ones the user saved ("My Recipes"), joined to recipes
#   meal_plan_recipes  which recipes each saved meal plan used, joined to meal_plans.id
#   recipe_servings    how many servings each user cooks a recipe for; the recipe
#                      itself keeps its own number (usually 1)
#   recipe_ratings     each user's thumbs up (1) or down (-1) for a recipe
# So starting a new plan never loses recipes, and a recipe used in many plans is
# stored once. A recipe generated again under the same name is updated to the newest
class RecipeStore:
    RECIPES = "recipes"
    SAVED = "saved_recipes"
    PLAN_RECIPES = "meal_plan_recipes"
    SERVINGS = "recipe_servings"
    RATINGS = "recipe_ratings"

    def __init__(self, db_name: str):
        self.__db_path = f"{db_name}.db"
        with self.__connect() as connection, connection:
            old_saved = self.__columns(connection, self.SAVED)
            if "recipe_json" in old_saved:   # saved_recipes from before the library existed
                connection.execute(f"ALTER TABLE {self.SAVED} RENAME TO saved_recipes_v1")
            connection.executescript(f"""
                CREATE TABLE IF NOT EXISTS {self.RECIPES} (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL UNIQUE COLLATE NOCASE,
                    recipe_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS {self.SAVED} (
                    recipe_id INTEGER PRIMARY KEY
                        REFERENCES {self.RECIPES}(id) ON DELETE CASCADE,
                    saved_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS {self.PLAN_RECIPES} (
                    plan_id INTEGER NOT NULL,
                    recipe_id INTEGER NOT NULL
                        REFERENCES {self.RECIPES}(id) ON DELETE CASCADE,
                    role TEXT NOT NULL CHECK (role IN ('planned', 'spare')),
                    position INTEGER NOT NULL,
                    PRIMARY KEY (plan_id, recipe_id)
                );
                CREATE TABLE IF NOT EXISTS {self.SERVINGS} (
                    user_id INTEGER NOT NULL DEFAULT {DEFAULT_USER},
                    recipe_id INTEGER NOT NULL
                        REFERENCES {self.RECIPES}(id) ON DELETE CASCADE,
                    servings INTEGER NOT NULL CHECK (servings > 0),
                    PRIMARY KEY (user_id, recipe_id)
                );
                CREATE TABLE IF NOT EXISTS {self.RATINGS} (
                    user_id INTEGER NOT NULL DEFAULT {DEFAULT_USER},
                    recipe_id INTEGER NOT NULL
                        REFERENCES {self.RECIPES}(id) ON DELETE CASCADE,
                    rating INTEGER NOT NULL CHECK (rating IN (-1, 1)),
                    rated_at TEXT NOT NULL,
                    PRIMARY KEY (user_id, recipe_id)
                );
            """)
            columns = self.__columns(connection, self.RECIPES)
            if "source" not in columns:
                connection.execute(f"ALTER TABLE {self.RECIPES} ADD COLUMN source TEXT "
                                   "NOT NULL DEFAULT 'ai'")
            if "based_on" not in columns:
                connection.execute(f"ALTER TABLE {self.RECIPES} ADD COLUMN based_on INTEGER "
                                   f"REFERENCES {self.RECIPES}(id) ON DELETE SET NULL")
            if "archived_at" not in columns:
                connection.execute(f"ALTER TABLE {self.RECIPES} ADD COLUMN archived_at TEXT")
            if "notes" not in columns:
                connection.execute(f"ALTER TABLE {self.RECIPES} ADD COLUMN notes TEXT "
                                   "NOT NULL DEFAULT ''")
            if "recipe_json" in old_saved:
                self.__move_old_saved(connection)

    def __connect(self):
        connection = sqlite3.connect(self.__db_path)
        connection.execute("PRAGMA foreign_keys = ON")
        return closing(connection)

    @staticmethod
    def __columns(connection, table):
        return [row[1] for row in connection.execute(f"PRAGMA table_info({table})")]

    def __move_old_saved(self, connection):
        rows = connection.execute(
            "SELECT recipe_json, saved_at FROM saved_recipes_v1").fetchall()
        for recipe_json, saved_at in rows:
            try:
                meal = Meal.from_dict(json.loads(recipe_json))
            except (TypeError, ValueError, KeyError):
                continue
            recipe_id = self.__upsert(connection, meal)
            connection.execute(f"INSERT OR IGNORE INTO {self.SAVED} VALUES (?, ?)",
                               (recipe_id, saved_at))
        connection.execute("DROP TABLE saved_recipes_v1")

    # adds or updates one recipe; returns its id
    def __upsert(self, connection, meal):
        now = _now()
        connection.execute(
            f"""INSERT INTO {self.RECIPES} (name, recipe_json, created_at, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(name) DO UPDATE SET recipe_json = excluded.recipe_json,
                                                updated_at = excluded.updated_at
                WHERE {self.RECIPES}.source = 'ai'""",
            (meal.name.strip(), json.dumps(meal.to_dict()), now, now))
        return connection.execute(f"SELECT id FROM {self.RECIPES} WHERE name = ?",
                                  (meal.name.strip(),)).fetchone()[0]

    @staticmethod
    def __meals(rows):
        meals = []
        for (recipe_json,) in rows:
            try:
                meals.append(Meal.from_dict(json.loads(recipe_json)))
            except (TypeError, ValueError, KeyError):
                continue   # a damaged row is skipped rather than crashing
        return meals

    # ---------- the library ----------

    # keeps every generated recipe (the plan's and the spares for swapping)
    def record(self, meals) -> None:
        with self.__connect() as connection, connection:
            for meal in meals:
                self.__upsert(connection, meal)

    # every recipe ever generated, newest first
    def library(self) -> list[Meal]:
        with self.__connect() as connection:
            rows = connection.execute(f"SELECT recipe_json FROM {self.RECIPES} "
                                      "WHERE archived_at IS NULL "
                                      "ORDER BY updated_at DESC, id DESC").fetchall()
        return self.__meals(rows)

    def library_count(self) -> int:
        with self.__connect() as connection:
            return connection.execute(f"SELECT COUNT(*) FROM {self.RECIPES} "
                                      "WHERE archived_at IS NULL").fetchone()[0]

    # links a saved meal plan (meal_plans.id) to its planned and spare recipes
    def link_plan(self, plan_id: int, meal_plan) -> None:
        with self.__connect() as connection, connection:
            for role, meals in (("planned", meal_plan.meals),
                                ("spare", meal_plan.spare_meals)):
                for position, meal in enumerate(meals):
                    recipe_id = self.__upsert(connection, meal)
                    connection.execute(
                        f"INSERT OR REPLACE INTO {self.PLAN_RECIPES} VALUES (?, ?, ?, ?)",
                        (plan_id, recipe_id, role, position))

    # the recipes of one saved plan, e.g. to reopen it later
    def recipes_for_plan(self, plan_id: int, role: str = "planned") -> list[Meal]:
        with self.__connect() as connection:
            rows = connection.execute(
                f"""SELECT r.recipe_json FROM {self.PLAN_RECIPES} p
                    JOIN {self.RECIPES} r ON r.id = p.recipe_id
                    WHERE p.plan_id = ? AND p.role = ? ORDER BY p.position""",
                (plan_id, role)).fetchall()
        return self.__meals(rows)

    # ---------- My Recipes (saved) ----------

    def save(self, meal: Meal) -> None:
        with self.__connect() as connection, connection:
            recipe_id = self.__upsert(connection, meal)
            connection.execute(f"INSERT OR IGNORE INTO {self.SAVED} VALUES (?, ?)",
                               (recipe_id, _now()))

    # saved recipes, newest first
    def list(self) -> list[Meal]:
        with self.__connect() as connection:
            rows = connection.execute(
                f"""SELECT r.recipe_json FROM {self.SAVED} s
                    JOIN {self.RECIPES} r ON r.id = s.recipe_id
                    WHERE r.archived_at IS NULL
                    ORDER BY s.saved_at DESC, r.id DESC""").fetchall()
        return self.__meals(rows)

    # removes it from My Recipes; the recipe stays in the library
    def delete(self, name: str) -> bool:
        with self.__connect() as connection, connection:
            cursor = connection.execute(
                f"""DELETE FROM {self.SAVED} WHERE recipe_id =
                    (SELECT id FROM {self.RECIPES} WHERE name = ?)""", (name.strip(),))
        return cursor.rowcount > 0

    def is_saved(self, name: str) -> bool:
        with self.__connect() as connection:
            row = connection.execute(
                f"""SELECT 1 FROM {self.SAVED} s JOIN {self.RECIPES} r ON r.id = s.recipe_id
                    WHERE r.name = ? AND r.archived_at IS NULL""", (name.strip(),)).fetchone()
        return row is not None

    def count(self) -> int:
        with self.__connect() as connection:
            return connection.execute(
                f"SELECT COUNT(*) FROM {self.SAVED} s JOIN {self.RECIPES} r "
                "ON r.id = s.recipe_id WHERE r.archived_at IS NULL").fetchone()[0]

    # ---------- the user's own recipes ----------

    def own_names(self) -> set[str]:
        with self.__connect() as connection:
            rows = connection.execute(
                f"SELECT name FROM {self.RECIPES} WHERE source = 'mine' "
                "AND archived_at IS NULL").fetchall()
        return {row[0].lower() for row in rows}

    def is_own(self, name: str) -> bool:
        return name.strip().lower() in self.own_names()

    # saves a recipe the user wrote or edited, and makes it a favourite.
    # replacing: the name of the user's own recipe being edited (it may be renamed);
    # based_on: the name of the recipe they copied, e.g. an AI one, which is unchanged
    # notes: the user's own notes (None keeps what an edited recipe had)
    def save_own(self, meal: Meal, *, replacing: str | None = None,
                 based_on: str | None = None, notes: str | None = None) -> None:
        name = " ".join(meal.name.split())
        if not name:
            raise ValueError("Give the recipe a name.")
        meal.name = name
        if notes is not None:
            notes = notes.strip()
            if len(notes) > MAX_NOTES:
                raise ValueError(f"Notes can be up to {MAX_NOTES} characters.")
        now = _now()
        with self.__connect() as connection, connection:
            def recipe_id(recipe_name, source=None):
                if not recipe_name:
                    return None
                query = f"SELECT id, source FROM {self.RECIPES} WHERE name = ?"
                row = connection.execute(query, (recipe_name.strip(),)).fetchone()
                return row[0] if row and (source is None or row[1] == source) else None

            editing = recipe_id(replacing, "mine")
            taken = recipe_id(name)
            if taken is not None and taken != editing:
                archived = connection.execute(
                    f"SELECT archived_at FROM {self.RECIPES} WHERE id = ?", (taken,)).fetchone()[0]
                if archived:
                    raise ValueError(f"“{name}” is in your Archived recipes. Restore it "
                                     "from there, or choose another name.")
                raise ValueError(f"You already have a recipe called “{name}”. "
                                 "Please choose another name.")
            recipe_json = json.dumps(meal.to_dict())
            if editing is not None:
                connection.execute(
                    f"UPDATE {self.RECIPES} SET name = ?, recipe_json = ?, updated_at = ? "
                    "WHERE id = ?", (name, recipe_json, now, editing))
                if notes is not None:
                    connection.execute(f"UPDATE {self.RECIPES} SET notes = ? WHERE id = ?",
                                       (notes, editing))
                new_id = editing
            else:
                new_id = connection.execute(
                    f"""INSERT INTO {self.RECIPES}
                            (name, recipe_json, created_at, updated_at, source, based_on, notes)
                        VALUES (?, ?, ?, ?, 'mine', ?, ?)""",
                    (name, recipe_json, now, now, recipe_id(based_on), notes or "")).lastrowid
            connection.execute(f"INSERT OR IGNORE INTO {self.SAVED} VALUES (?, ?)",
                               (new_id, now))

    # the notes on one of the user's own recipes; "" for none or another recipe
    def notes_for(self, name: str) -> str:
        with self.__connect() as connection:
            row = connection.execute(
                f"SELECT notes FROM {self.RECIPES} WHERE name = ? AND source = 'mine'",
                (name.strip(),)).fetchone()
        return row[0] if row else ""

    # ---------- archive ----------

    # "deleting" one of the user's own recipes: it is hidden from My Recipes and plans,
    # and can be restored. AI recipes can't be deleted, only unfavourited
    def archive_own(self, name: str) -> bool:
        with self.__connect() as connection, connection:
            cursor = connection.execute(
                f"UPDATE {self.RECIPES} SET archived_at = ? "
                "WHERE name = ? AND source = 'mine' AND archived_at IS NULL", (_now(), name.strip()))
        return cursor.rowcount > 0

    # archived recipes, newest first: [(meal, archived_at), ...]
    def archived(self) -> "list[tuple[Meal, str]]":
        with self.__connect() as connection:
            rows = connection.execute(
                f"SELECT recipe_json, archived_at FROM {self.RECIPES} "
                "WHERE archived_at IS NOT NULL ORDER BY archived_at DESC, id DESC").fetchall()
        found = []
        for recipe_json, archived_at in rows:
            meals = self.__meals([(recipe_json,)])
            if meals:
                found.append((meals[0], archived_at))
        return found

    def archived_count(self) -> int:
        with self.__connect() as connection:
            return connection.execute(f"SELECT COUNT(*) FROM {self.RECIPES} "
                                      "WHERE archived_at IS NOT NULL").fetchone()[0]

    # back into My Recipes, with its favourite, notes, rating and servings as they were
    def restore(self, name: str) -> bool:
        with self.__connect() as connection, connection:
            cursor = connection.execute(
                f"UPDATE {self.RECIPES} SET archived_at = NULL "
                "WHERE name = ? AND archived_at IS NOT NULL", (name.strip(),))
        return cursor.rowcount > 0

    # gone for good; only archived recipes can be deleted
    def delete_forever(self, name: str) -> bool:
        with self.__connect() as connection, connection:
            cursor = connection.execute(
                f"DELETE FROM {self.RECIPES} WHERE name = ? AND source = 'mine' "
                "AND archived_at IS NOT NULL", (name.strip(),))
        return cursor.rowcount > 0

    # ---------- servings ----------

    # the servings this user last chose for the recipe, or None (use the recipe's own)
    def servings_for(self, name: str, user_id: int = DEFAULT_USER) -> int | None:
        with self.__connect() as connection:
            row = connection.execute(
                f"""SELECT s.servings FROM {self.SERVINGS} s
                    JOIN {self.RECIPES} r ON r.id = s.recipe_id
                    WHERE s.user_id = ? AND r.name = ?""", (user_id, name.strip())).fetchone()
        return row[0] if row else None

    # remembers it for this user only; the recipe in the library is not changed.
    # Returns False when the recipe isn't in the library
    def set_servings(self, name: str, servings: int, user_id: int = DEFAULT_USER) -> bool:
        if isinstance(servings, bool) or not isinstance(servings, int) or servings < 1:
            raise ValueError("Servings must be a whole number of at least 1.")
        with self.__connect() as connection, connection:
            row = connection.execute(f"SELECT id FROM {self.RECIPES} WHERE name = ?",
                                     (name.strip(),)).fetchone()
            if row is None:
                return False
            connection.execute(
                f"""INSERT INTO {self.SERVINGS} (user_id, recipe_id, servings) VALUES (?, ?, ?)
                    ON CONFLICT(user_id, recipe_id) DO UPDATE SET servings = excluded.servings""",
                (user_id, row[0], servings))
        return True

    # ---------- ratings ----------

    # 1 liked, -1 not for me, 0 not rated
    def rating_for(self, name: str, user_id: int = DEFAULT_USER) -> int:
        with self.__connect() as connection:
            row = connection.execute(
                f"""SELECT g.rating FROM {self.RATINGS} g
                    JOIN {self.RECIPES} r ON r.id = g.recipe_id
                    WHERE g.user_id = ? AND r.name = ?""", (user_id, name.strip())).fetchone()
        return row[0] if row else 0

    # rating 0 clears it. recipe: a name, or a Meal (added to the library if it isn't
    # there yet, e.g. a plan meal). Returns False when a named recipe isn't in the library
    def set_rating(self, recipe, rating: int, user_id: int = DEFAULT_USER) -> bool:
        if rating not in (LIKED, DISLIKED, 0) or isinstance(rating, bool):
            raise ValueError("A rating is 1 (liked), -1 (not for me) or 0 (not rated).")
        name = recipe if isinstance(recipe, str) else recipe.name
        with self.__connect() as connection, connection:
            row = connection.execute(f"SELECT id FROM {self.RECIPES} WHERE name = ?",
                                     (name.strip(),)).fetchone()
            if row is None and isinstance(recipe, str):
                return False
            recipe_id = row[0] if row else self.__upsert(connection, recipe)
            if rating == 0:
                connection.execute(
                    f"DELETE FROM {self.RATINGS} WHERE user_id = ? AND recipe_id = ?",
                    (user_id, recipe_id))
            else:
                connection.execute(
                    f"""INSERT INTO {self.RATINGS} (user_id, recipe_id, rating, rated_at)
                        VALUES (?, ?, ?, ?)
                        ON CONFLICT(user_id, recipe_id) DO UPDATE SET
                            rating = excluded.rating, rated_at = excluded.rated_at""",
                    (user_id, recipe_id, rating, _now()))
        return True

    # every rated recipe, newest rating first: [(name, rating), ...]
    def rated(self, user_id: int = DEFAULT_USER) -> "list[tuple[str, int]]":
        with self.__connect() as connection:
            rows = connection.execute(
                f"""SELECT r.name, g.rating FROM {self.RATINGS} g
                    JOIN {self.RECIPES} r ON r.id = g.recipe_id
                    WHERE g.user_id = ? AND r.archived_at IS NULL
                    ORDER BY g.rated_at DESC, r.id DESC""",
                (user_id,)).fetchall()
        return [(name, rating) for name, rating in rows]

    # {lower-case name: rating}, for the meal plan rules
    def ratings(self, user_id: int = DEFAULT_USER) -> dict[str, int]:
        return {name.lower(): rating for name, rating in self.rated(user_id)}
