import json
import sqlite3
from contextlib import closing
from datetime import datetime

from Accounts import session
from Meals.meal import Meal


DEFAULT_USER = 1          # before accounts, everything was person 1's
LIBRARY = 0               # the household_id of AI recipes: everyone's library
LIKED, DISLIKED = 1, -1   # a thumbs up or down after cooking; 0 means not rated
MAX_NOTES = 1000          # characters in the notes on one of the user's own recipes


def _now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


# the recipe library, in the same SQLite database as the pantry:
#   recipes            every recipe the AI has generated, planned or spare, once per name
#                      (household_id 0: shared by everyone), and each household's own
#                      (source 'mine', household_id = theirs, author_id = who wrote it,
#                      based_on = the recipe they edited a copy of). The AI never
#                      overwrites anyone's own recipes. Own recipes can have notes, and
#                      deleting one archives it (archived_at): hidden from lists and plans
#                      until restored
#   saved_recipes      each person's favourites ("My Recipes"), joined to recipes
#   meal_plan_recipes  which recipes each saved meal plan used, joined to meal_plans.id
#   recipe_servings    how many servings each person cooks a recipe for; the recipe
#                      itself keeps its own number (usually 1)
#   recipe_ratings     each person's thumbs up (1) or down (-1) for a recipe
# A household sees the library and its own recipes; when both have a recipe with the
# same name, its own one is used. Accounts/session.py says who is asking.
# So starting a new plan never loses recipes, and a recipe used in many plans is
# stored once. A recipe generated again under the same name is updated to the newest
class RecipeStore:
    RECIPES = "recipes"
    SAVED = "saved_recipes"
    PLAN_RECIPES = "meal_plan_recipes"
    SERVINGS = "recipe_servings"
    RATINGS = "recipe_ratings"

    # the recipes table as it is now; older ones are rebuilt into it (__add_households)
    RECIPES_SCHEMA = """
        CREATE TABLE IF NOT EXISTS {table} (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL COLLATE NOCASE,
            recipe_json TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            source TEXT NOT NULL DEFAULT 'ai',
            based_on INTEGER REFERENCES recipes(id) ON DELETE SET NULL,
            archived_at TEXT,
            notes TEXT NOT NULL DEFAULT '',
            household_id INTEGER NOT NULL DEFAULT 0,
            author_id INTEGER,
            UNIQUE (household_id, name)
        )"""

    def __init__(self, db_name: str):
        self.__db_path = f"{db_name}.db"
        with self.__connect() as connection, connection:
            old_saved = self.__columns(connection, self.SAVED)
            if "recipe_json" in old_saved:   # saved_recipes from before the library existed
                connection.execute(f"ALTER TABLE {self.SAVED} RENAME TO saved_recipes_v1")
            old_recipes = self.__columns(connection, self.RECIPES)
            if old_recipes:
                self.__add_columns(connection, old_recipes)
            else:
                connection.execute(self.RECIPES_SCHEMA.format(table=self.RECIPES))
            connection.executescript(f"""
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
        if old_recipes and "household_id" not in old_recipes:
            self.__add_households()
        with self.__connect() as connection, connection:
            self.__add_saved_people(connection)
            if "recipe_json" in old_saved:
                self.__move_old_saved(connection)

    def __connect(self):
        connection = sqlite3.connect(self.__db_path)
        connection.execute("PRAGMA foreign_keys = ON")
        return closing(connection)

    @staticmethod
    def __columns(connection, table):
        return [row[1] for row in connection.execute(f"PRAGMA table_info({table})")]

    # ---------- upgrading older databases ----------

    def __add_columns(self, connection, columns):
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

    # before households, a recipe's name was unique across the whole table. Now each
    # household can have its own "Fried Rice", so the table is rebuilt (SQLite can't
    # change a UNIQUE rule in place). Ids stay the same, so the other tables still fit.
    # Own recipes from before are person 1's, in household 1
    def __add_households(self):
        connection = sqlite3.connect(self.__db_path)
        try:
            connection.execute("PRAGMA foreign_keys = OFF")   # only allowed outside a transaction
            with connection:
                connection.execute(self.RECIPES_SCHEMA.format(table="recipes_new"))
                connection.execute(
                    f"""INSERT INTO recipes_new (id, name, recipe_json, created_at, updated_at,
                            source, based_on, archived_at, notes, household_id, author_id)
                        SELECT id, name, recipe_json, created_at, updated_at, source,
                               based_on, archived_at, notes,
                               CASE WHEN source = 'mine' THEN 1 ELSE {LIBRARY} END,
                               CASE WHEN source = 'mine' THEN {DEFAULT_USER} END
                        FROM {self.RECIPES}""")
                connection.execute(f"DROP TABLE {self.RECIPES}")
                connection.execute(f"ALTER TABLE recipes_new RENAME TO {self.RECIPES}")
        finally:
            connection.close()

    # favourites became each person's own: the ones from before are person 1's
    def __add_saved_people(self, connection):
        columns = self.__columns(connection, self.SAVED)
        if columns and "user_id" not in columns:
            connection.execute(f"ALTER TABLE {self.SAVED} RENAME TO saved_recipes_v2")
        connection.execute(f"""
            CREATE TABLE IF NOT EXISTS {self.SAVED} (
                user_id INTEGER NOT NULL DEFAULT {DEFAULT_USER},
                recipe_id INTEGER NOT NULL REFERENCES {self.RECIPES}(id) ON DELETE CASCADE,
                saved_at TEXT NOT NULL,
                PRIMARY KEY (user_id, recipe_id)
            )""")
        if columns and "user_id" not in columns:
            connection.execute(f"INSERT OR IGNORE INTO {self.SAVED} (user_id, recipe_id, saved_at) "
                               f"SELECT {DEFAULT_USER}, recipe_id, saved_at FROM saved_recipes_v2")
            connection.execute("DROP TABLE saved_recipes_v2")

    def __move_old_saved(self, connection):
        rows = connection.execute(
            "SELECT recipe_json, saved_at FROM saved_recipes_v1").fetchall()
        for recipe_json, saved_at in rows:
            try:
                meal = Meal.from_dict(json.loads(recipe_json))
            except (TypeError, ValueError, KeyError):
                continue
            recipe_id = self.__upsert(connection, meal)
            connection.execute(f"INSERT OR IGNORE INTO {self.SAVED} VALUES (?, ?, ?)",
                               (DEFAULT_USER, recipe_id, saved_at))
        connection.execute("DROP TABLE saved_recipes_v1")

    # ---------- which recipes the household sees ----------

    # SQL: the recipe (alias r) is the household's own, or in the library and the
    # household has no own recipe of that name. Takes (household, household)
    def __visible(self, alias="r"):
        return (f"({alias}.household_id = ? OR ({alias}.household_id = {LIBRARY} AND NOT EXISTS "
                f"(SELECT 1 FROM {self.RECIPES} o WHERE o.household_id = ? "
                f"AND o.name = {alias}.name)))")

    # the id of the recipe with this name the household sees (its own first), or None
    def __find(self, connection, name, source=None):
        household = session.household_id()
        row = connection.execute(
            f"SELECT id, source FROM {self.RECIPES} WHERE name = ? AND household_id IN (?, ?) "
            "ORDER BY household_id DESC LIMIT 1",
            (name.strip(), LIBRARY, household)).fetchone()
        return row[0] if row and (source is None or row[1] == source) else None

    # adds or updates one AI recipe in the library; returns its id. A household's own
    # recipe of the same name is never changed: its id is returned instead
    def __upsert(self, connection, meal):
        own = connection.execute(
            f"SELECT id FROM {self.RECIPES} WHERE name = ? AND household_id = ?",
            (meal.name.strip(), session.household_id())).fetchone()
        if own is not None:
            return own[0]
        now = _now()
        connection.execute(
            f"""INSERT INTO {self.RECIPES} (name, recipe_json, created_at, updated_at,
                    household_id)
                VALUES (?, ?, ?, ?, {LIBRARY})
                ON CONFLICT(household_id, name) DO UPDATE SET
                    recipe_json = excluded.recipe_json, updated_at = excluded.updated_at
                WHERE {self.RECIPES}.source = 'ai'""",
            (meal.name.strip(), json.dumps(meal.to_dict()), now, now))
        return connection.execute(
            f"SELECT id FROM {self.RECIPES} WHERE name = ? AND household_id = {LIBRARY}",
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

    # every recipe the household sees, newest first
    def library(self) -> list[Meal]:
        household = session.household_id()
        with self.__connect() as connection:
            rows = connection.execute(
                f"SELECT r.recipe_json FROM {self.RECIPES} r "
                f"WHERE r.archived_at IS NULL AND {self.__visible()} "
                "ORDER BY r.updated_at DESC, r.id DESC", (household, household)).fetchall()
        return self.__meals(rows)

    # every recipe the AI wrote (not anyone's own), for the shared catalogue
    def ai_library(self) -> list[Meal]:
        with self.__connect() as connection:
            rows = connection.execute(
                f"SELECT recipe_json FROM {self.RECIPES} WHERE household_id = {LIBRARY} "
                "AND source = 'ai' ORDER BY id").fetchall()
        return self.__meals(rows)

    # recipes from the shared catalogue: added to the library unless one of that name is
    # already there (the library's own copy is kept). Returns how many were new
    def add_to_library(self, meals) -> int:
        added = 0
        now = _now()
        with self.__connect() as connection, connection:
            for meal in meals:
                name = meal.name.strip()
                if not name:
                    continue
                cursor = connection.execute(
                    f"""INSERT INTO {self.RECIPES} (name, recipe_json, created_at, updated_at,
                            household_id)
                        VALUES (?, ?, ?, ?, {LIBRARY})
                        ON CONFLICT(household_id, name) DO NOTHING""",
                    (name, json.dumps(meal.to_dict()), now, now))
                added += cursor.rowcount
        return added

    def library_count(self) -> int:
        household = session.household_id()
        with self.__connect() as connection:
            return connection.execute(
                f"SELECT COUNT(*) FROM {self.RECIPES} r "
                f"WHERE r.archived_at IS NULL AND {self.__visible()}",
                (household, household)).fetchone()[0]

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

    # ---------- My Recipes: this person's favourites and the household's own ----------

    def save(self, meal: Meal) -> None:
        with self.__connect() as connection, connection:
            recipe_id = self.__upsert(connection, meal)
            connection.execute(f"INSERT OR IGNORE INTO {self.SAVED} VALUES (?, ?, ?)",
                               (session.user_id(), recipe_id, _now()))

    # this person's favourites and the household's own recipes, newest first
    def list(self) -> list[Meal]:
        who = session.who()
        with self.__connect() as connection:
            rows = connection.execute(
                f"""SELECT r.recipe_json FROM {self.RECIPES} r
                    LEFT JOIN {self.SAVED} s ON s.recipe_id = r.id AND s.user_id = ?
                    WHERE r.archived_at IS NULL AND {self.__visible()}
                      AND (s.recipe_id IS NOT NULL
                           OR (r.source = 'mine' AND r.household_id = ?))
                    ORDER BY COALESCE(s.saved_at, r.created_at) DESC, r.id DESC""",
                (who.user_id, who.household_id, who.household_id,
                 who.household_id)).fetchall()
        return self.__meals(rows)

    # removes it from this person's favourites; the recipe stays in the library (and
    # the household's own recipes stay in My Recipes)
    def delete(self, name: str) -> bool:
        with self.__connect() as connection, connection:
            cursor = connection.execute(
                f"DELETE FROM {self.SAVED} WHERE user_id = ? AND recipe_id = ?",
                (session.user_id(), self.__find(connection, name)))
        return cursor.rowcount > 0

    # is it one of this person's favourites?
    def is_saved(self, name: str) -> bool:
        with self.__connect() as connection:
            recipe_id = self.__find(connection, name)
            row = connection.execute(
                f"""SELECT 1 FROM {self.SAVED} s JOIN {self.RECIPES} r ON r.id = s.recipe_id
                    WHERE s.user_id = ? AND r.id = ? AND r.archived_at IS NULL""",
                (session.user_id(), recipe_id)).fetchone()
        return row is not None

    def count(self) -> int:
        return len(self.list())

    # ---------- the household's own recipes ----------

    def own_names(self) -> set[str]:
        with self.__connect() as connection:
            rows = connection.execute(
                f"SELECT name FROM {self.RECIPES} WHERE source = 'mine' "
                "AND household_id = ? AND archived_at IS NULL",
                (session.household_id(),)).fetchall()
        return {row[0].lower() for row in rows}

    def is_own(self, name: str) -> bool:
        return name.strip().lower() in self.own_names()

    # saves a recipe the person wrote or edited into the household's own recipes, and
    # makes it one of their favourites.
    # replacing: the name of the household's own recipe being edited (it may be renamed);
    # based_on: the name of the recipe they copied, e.g. an AI one, which is unchanged
    # notes: the household's notes (None keeps what an edited recipe had)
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
        who = session.who()
        now = _now()
        with self.__connect() as connection, connection:
            def recipe_id(recipe_name, source=None):
                return self.__find(connection, recipe_name, source) if recipe_name else None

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
                            (name, recipe_json, created_at, updated_at, source, based_on, notes,
                             household_id, author_id)
                        VALUES (?, ?, ?, ?, 'mine', ?, ?, ?, ?)""",
                    (name, recipe_json, now, now, recipe_id(based_on), notes or "",
                     who.household_id, who.user_id)).lastrowid
            connection.execute(f"INSERT OR IGNORE INTO {self.SAVED} VALUES (?, ?, ?)",
                               (who.user_id, new_id, now))

    # the notes on one of the household's own recipes; "" for none or another recipe
    def notes_for(self, name: str) -> str:
        with self.__connect() as connection:
            row = connection.execute(
                f"SELECT notes FROM {self.RECIPES} WHERE name = ? AND source = 'mine' "
                "AND household_id = ?", (name.strip(), session.household_id())).fetchone()
        return row[0] if row else ""

    # copies the own recipes of one household into another, e.g. bringing yours when you
    # join a household, or keeping the ones you wrote when you leave. Only those written
    # by author_id when it's given; names the other household already has are skipped.
    # The person's ratings and favourites come along. Returns how many were copied
    def copy_own(self, from_household: int, to_household: int, *, author_id=None,
                 user_id=None) -> int:
        user_id = session.user_id(user_id)
        author = "" if author_id is None else " AND author_id = ?"
        now = _now()
        copied = 0
        with self.__connect() as connection, connection:
            rows = connection.execute(
                f"""SELECT id, name, recipe_json, created_at, based_on, notes, author_id
                    FROM {self.RECIPES} WHERE household_id = ? AND source = 'mine'
                    AND archived_at IS NULL{author} ORDER BY id""",
                (from_household,) + (() if author_id is None else (author_id,))).fetchall()
            for old_id, name, recipe_json, created_at, based_on, notes, written_by in rows:
                if connection.execute(f"SELECT 1 FROM {self.RECIPES} WHERE household_id = ? "
                                      "AND name = ?", (to_household, name)).fetchone():
                    continue
                new_id = connection.execute(
                    f"""INSERT INTO {self.RECIPES}
                            (name, recipe_json, created_at, updated_at, source, based_on, notes,
                             household_id, author_id)
                        VALUES (?, ?, ?, ?, 'mine', ?, ?, ?, ?)""",
                    (name, recipe_json, created_at, now, based_on, notes, to_household,
                     written_by)).lastrowid
                for table, column in ((self.RATINGS, "rating, rated_at"),
                                      (self.SAVED, "saved_at"),
                                      (self.SERVINGS, "servings")):
                    connection.execute(
                        f"INSERT OR IGNORE INTO {table} (user_id, recipe_id, {column}) "
                        f"SELECT user_id, ?, {column} FROM {table} "
                        "WHERE recipe_id = ? AND user_id = ?", (new_id, old_id, user_id))
                copied += 1
        return copied

    # ---------- archive ----------

    # "deleting" one of the household's own recipes: it is hidden from My Recipes and
    # plans, and can be restored. AI recipes can't be deleted, only unfavourited
    def archive_own(self, name: str) -> bool:
        with self.__connect() as connection, connection:
            cursor = connection.execute(
                f"UPDATE {self.RECIPES} SET archived_at = ? "
                "WHERE name = ? AND source = 'mine' AND household_id = ? "
                "AND archived_at IS NULL", (_now(), name.strip(), session.household_id()))
        return cursor.rowcount > 0

    # archived recipes, newest first: [(meal, archived_at), ...]
    def archived(self) -> "list[tuple[Meal, str]]":
        with self.__connect() as connection:
            rows = connection.execute(
                f"SELECT recipe_json, archived_at FROM {self.RECIPES} "
                "WHERE archived_at IS NOT NULL AND household_id = ? "
                "ORDER BY archived_at DESC, id DESC", (session.household_id(),)).fetchall()
        found = []
        for recipe_json, archived_at in rows:
            meals = self.__meals([(recipe_json,)])
            if meals:
                found.append((meals[0], archived_at))
        return found

    def archived_count(self) -> int:
        with self.__connect() as connection:
            return connection.execute(
                f"SELECT COUNT(*) FROM {self.RECIPES} WHERE archived_at IS NOT NULL "
                "AND household_id = ?", (session.household_id(),)).fetchone()[0]

    # back into My Recipes, with its favourite, notes, rating and servings as they were
    def restore(self, name: str) -> bool:
        with self.__connect() as connection, connection:
            cursor = connection.execute(
                f"UPDATE {self.RECIPES} SET archived_at = NULL "
                "WHERE name = ? AND household_id = ? AND archived_at IS NOT NULL",
                (name.strip(), session.household_id()))
        return cursor.rowcount > 0

    # gone for good; only archived recipes can be deleted
    def delete_forever(self, name: str) -> bool:
        with self.__connect() as connection, connection:
            cursor = connection.execute(
                f"DELETE FROM {self.RECIPES} WHERE name = ? AND source = 'mine' "
                "AND household_id = ? AND archived_at IS NOT NULL",
                (name.strip(), session.household_id()))
        return cursor.rowcount > 0

    # ---------- servings ----------

    # the servings this person last chose for the recipe, or None (use the recipe's own)
    def servings_for(self, name: str, user_id: int | None = None) -> int | None:
        with self.__connect() as connection:
            row = connection.execute(
                f"SELECT servings FROM {self.SERVINGS} WHERE user_id = ? AND recipe_id = ?",
                (session.user_id(user_id), self.__find(connection, name))).fetchone()
        return row[0] if row else None

    # remembers it for this person only; the recipe in the library is not changed.
    # Returns False when the recipe isn't in the library
    def set_servings(self, name: str, servings: int, user_id: int | None = None) -> bool:
        if isinstance(servings, bool) or not isinstance(servings, int) or servings < 1:
            raise ValueError("Servings must be a whole number of at least 1.")
        with self.__connect() as connection, connection:
            recipe_id = self.__find(connection, name)
            if recipe_id is None:
                return False
            connection.execute(
                f"""INSERT INTO {self.SERVINGS} (user_id, recipe_id, servings) VALUES (?, ?, ?)
                    ON CONFLICT(user_id, recipe_id) DO UPDATE SET servings = excluded.servings""",
                (session.user_id(user_id), recipe_id, servings))
        return True

    # ---------- ratings ----------

    # 1 liked, -1 not for me, 0 not rated
    def rating_for(self, name: str, user_id: int | None = None) -> int:
        with self.__connect() as connection:
            row = connection.execute(
                f"SELECT rating FROM {self.RATINGS} WHERE user_id = ? AND recipe_id = ?",
                (session.user_id(user_id), self.__find(connection, name))).fetchone()
        return row[0] if row else 0

    # rating 0 clears it. recipe: a name, or a Meal (added to the library if it isn't
    # there yet, e.g. a plan meal). Returns False when a named recipe isn't in the library
    def set_rating(self, recipe, rating: int, user_id: int | None = None) -> bool:
        if rating not in (LIKED, DISLIKED, 0) or isinstance(rating, bool):
            raise ValueError("A rating is 1 (liked), -1 (not for me) or 0 (not rated).")
        user_id = session.user_id(user_id)
        name = recipe if isinstance(recipe, str) else recipe.name
        with self.__connect() as connection, connection:
            recipe_id = self.__find(connection, name)
            if recipe_id is None and isinstance(recipe, str):
                return False
            if recipe_id is None:
                recipe_id = self.__upsert(connection, recipe)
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

    # every recipe this person rated that the household sees, newest rating first:
    # [(name, rating), ...]
    def rated(self, user_id: int | None = None) -> "list[tuple[str, int]]":
        household = session.household_id()
        with self.__connect() as connection:
            rows = connection.execute(
                f"""SELECT r.name, g.rating FROM {self.RATINGS} g
                    JOIN {self.RECIPES} r ON r.id = g.recipe_id
                    WHERE g.user_id = ? AND r.archived_at IS NULL AND {self.__visible()}
                    ORDER BY g.rated_at DESC, r.id DESC""",
                (session.user_id(user_id), household, household)).fetchall()
        return [(name, rating) for name, rating in rows]

    # {lower-case name: rating}, for the meal plan rules
    def ratings(self, user_id: int | None = None) -> dict[str, int]:
        return {name.lower(): rating for name, rating in self.rated(user_id)}
