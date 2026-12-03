import json
import re
import sqlite3
from contextlib import closing
from datetime import datetime

from Accounts import session
from Accounts.session import rename_user_column
from Kitchen.appliance import Appliance
from Profile.cooking_preferences import CookingPreferences

DEFAULT_HOUSEHOLD = 1   # before households, everything was household 1's


# brands and model numbers compared without case, spaces or punctuation, so
# "NN-CD87", "NNCD87" and "nn cd87" are the same model (and one AI call, not three)
def compact(text):
    return re.sub(r"[^0-9a-z]", "", str(text or "").lower())


def _now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


# "My Kitchen", in the same SQLite database as the pantry:
#   appliance_models  a catalogue of appliances: every model looked up online is kept,
#                     so the same model is never looked up (or paid for) twice
#   user_appliances   which appliances each household has, joined to appliance_models,
#                     with their own changes to the features if they edited them.
#                     The household is Accounts/session.py's unless one is given
class ApplianceStore:
    MODELS = "appliance_models"
    USER_APPLIANCES = "user_appliances"

    def __init__(self, db_name: str):
        self.__db_path = f"{db_name}.db"
        with self.__connect() as connection, connection:
            rename_user_column(connection, self.USER_APPLIANCES)
            connection.executescript(f"""
                CREATE TABLE IF NOT EXISTS {self.MODELS} (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    kind TEXT NOT NULL,
                    brand TEXT NOT NULL DEFAULT '' COLLATE NOCASE,
                    model TEXT NOT NULL DEFAULT '' COLLATE NOCASE,
                    name TEXT NOT NULL DEFAULT '',
                    best_for TEXT NOT NULL DEFAULT '[]',
                    can_do TEXT NOT NULL DEFAULT '[]',
                    capacity_litres REAL,
                    power_watts INTEGER,
                    source TEXT NOT NULL,
                    source_urls TEXT NOT NULL DEFAULT '[]',
                    looked_up_at TEXT NOT NULL,
                    -- kind|brand|model, or kind|name for equipment without a model
                    lookup_key TEXT NOT NULL UNIQUE
                );
                CREATE TABLE IF NOT EXISTS {self.USER_APPLIANCES} (
                    household_id INTEGER NOT NULL DEFAULT {DEFAULT_HOUSEHOLD},
                    appliance_id INTEGER NOT NULL
                        REFERENCES {self.MODELS}(id) ON DELETE CASCADE,
                    best_for TEXT,          -- the user's edits; NULL = as in the catalogue
                    can_do TEXT,
                    added_at TEXT NOT NULL,
                    PRIMARY KEY (household_id, appliance_id)
                );
            """)

    def __connect(self):
        connection = sqlite3.connect(self.__db_path)
        connection.execute("PRAGMA foreign_keys = ON")
        connection.create_function("compact", 1, compact, deterministic=True)
        return closing(connection)

    @staticmethod
    def __from_row(row):
        (appliance_id, kind, brand, model, name, best_for, can_do, capacity, power,
         source, urls) = row
        return Appliance(kind, brand, model, name, json.loads(best_for), json.loads(can_do),
                         capacity, power, source, json.loads(urls), appliance_id)

    __COLUMNS = ("id, kind, brand, model, name, best_for, can_do, capacity_litres, "
                 "power_watts, source, source_urls")

    # ---------- the catalogue ----------

    # a model looked up before, so no AI call is needed; None if never looked up
    def find_model(self, brand: str, model: str) -> Appliance | None:
        if not compact(model):
            return None
        with self.__connect() as connection:
            row = connection.execute(
                f"""SELECT {self.__COLUMNS} FROM {self.MODELS}
                    WHERE compact(brand) = ? AND compact(model) = ?
                      AND source IN ('web', 'ai')
                    ORDER BY source = 'web' DESC, id DESC LIMIT 1""",
                (compact(brand), compact(model))).fetchone()
        return self.__from_row(row) if row else None

    # every looked-up model whose brand matches and whose model number is, or contains,
    # what was typed: "NN-CD87" finds just that one, "NN-CD8" finds the whole series.
    # Exact matches come first. Parts shorter than 3 characters only match exactly
    def find_models(self, brand: str, model: str) -> list[Appliance]:
        wanted = compact(model)
        if not wanted:
            return []
        with self.__connect() as connection:
            rows = connection.execute(
                f"""SELECT {self.__COLUMNS} FROM {self.MODELS}
                    WHERE source IN ('web', 'ai') AND (? = '' OR compact(brand) = ?)
                      AND (compact(model) = ? OR (length(?) >= 3
                           AND instr(compact(model), ?) > 0))
                    ORDER BY compact(model) = ? DESC, source = 'web' DESC, model""",
                (compact(brand), compact(brand), wanted, wanted, wanted, wanted)).fetchall()
        found, seen = [], set()
        for row in rows:
            appliance = self.__from_row(row)
            key = (compact(appliance.brand), compact(appliance.model))
            if key not in seen:          # one per model, the checked-online one first
                seen.add(key)
                found.append(appliance)
        return found

    # every model looked up online (not ones a user made up), for the shared catalogue
    def looked_up_models(self) -> list[Appliance]:
        with self.__connect() as connection:
            rows = connection.execute(
                f"SELECT {self.__COLUMNS} FROM {self.MODELS} "
                "WHERE source IN ('web', 'ai') AND model != '' ORDER BY id").fetchall()
        return [self.__from_row(row) for row in rows]

    # brands already looked up, for the brand drop-down
    def brands(self) -> list[str]:
        with self.__connect() as connection:
            rows = connection.execute(
                f"""SELECT brand FROM {self.MODELS}
                    WHERE source IN ('web', 'ai') AND brand != ''
                    GROUP BY compact(brand) ORDER BY brand COLLATE NOCASE""").fetchall()
        return [row[0] for row in rows]

    # model numbers already looked up for a brand, for the model drop-down
    def models(self, brand: str) -> list[str]:
        with self.__connect() as connection:
            rows = connection.execute(
                f"""SELECT model FROM {self.MODELS}
                    WHERE source IN ('web', 'ai') AND model != '' AND compact(brand) = ?
                    GROUP BY compact(model) ORDER BY model COLLATE NOCASE""",
                (compact(brand),)).fetchall()
        return [row[0] for row in rows]

    # adds the appliance to the catalogue (or updates it); returns its id
    def save_model(self, appliance: Appliance) -> int:
        with self.__connect() as connection, connection:
            return self.__save_model(connection, appliance)

    def __save_model(self, connection, appliance):
        key = "|".join([appliance.kind, compact(appliance.brand), compact(appliance.model)]
                       if appliance.model
                       else [appliance.kind, appliance.display_name]).lower()
        connection.execute(
            f"""INSERT INTO {self.MODELS} (kind, brand, model, name, best_for, can_do,
                    capacity_litres, power_watts, source, source_urls, looked_up_at,
                    lookup_key)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT (lookup_key) DO UPDATE SET
                    name = excluded.name,
                    best_for = excluded.best_for, can_do = excluded.can_do,
                    capacity_litres = excluded.capacity_litres,
                    power_watts = excluded.power_watts, source = excluded.source,
                    source_urls = excluded.source_urls,
                    looked_up_at = excluded.looked_up_at""",
            (appliance.kind, appliance.brand, appliance.model, appliance.name,
             json.dumps(appliance.best_for), json.dumps(appliance.can_do),
             appliance.capacity_litres, appliance.power_watts, appliance.source,
             json.dumps(appliance.source_urls), _now(), key))
        return connection.execute(
            f"SELECT id FROM {self.MODELS} WHERE lookup_key = ?", (key,)).fetchone()[0]

    # ---------- the user's kitchen ----------

    # adds an appliance to the user's kitchen. If the user changed the looked-up
    # features, their version is kept for them and the catalogue stays as found online
    def add(self, appliance: Appliance, household_id: int | None = None) -> int:
        household_id = session.household_id(household_id)
        with self.__connect() as connection, connection:
            catalogue = None
            if appliance.id is not None:
                row = connection.execute(f"SELECT {self.__COLUMNS} FROM {self.MODELS} "
                                         "WHERE id = ?", (appliance.id,)).fetchone()
                catalogue = self.__from_row(row) if row else None
            if catalogue is None:
                appliance_id = self.__save_model(connection, appliance)
                edited = False
            else:
                appliance_id = catalogue.id
                edited = (catalogue.best_for, catalogue.can_do) != \
                    (appliance.best_for, appliance.can_do)
            connection.execute(
                f"""INSERT OR REPLACE INTO {self.USER_APPLIANCES}
                        (household_id, appliance_id, best_for, can_do, added_at)
                    VALUES (?, ?, ?, ?, ?)""",
                (household_id, appliance_id,
                 json.dumps(appliance.best_for) if edited else None,
                 json.dumps(appliance.can_do) if edited else None, _now()))
        return appliance_id

    # the user's own version of an appliance's features, e.g. their air fryer can also
    # steam; the catalogue keeps what was found online. Back to the catalogue's when
    # they match it again
    def update_features(self, appliance_id: int, best_for, can_do,
                        household_id: int | None = None) -> Appliance:
        household_id = session.household_id(household_id)
        mine = next((a for a in self.list(household_id) if a.id == appliance_id), None)
        if mine is None:
            raise LookupError("That appliance is no longer in your kitchen.")
        edited = mine.with_features(best_for, can_do)
        with self.__connect() as connection, connection:
            row = connection.execute(f"SELECT {self.__COLUMNS} FROM {self.MODELS} "
                                     "WHERE id = ?", (appliance_id,)).fetchone()
            catalogue = self.__from_row(row)
            same = (catalogue.best_for, catalogue.can_do) == (edited.best_for, edited.can_do)
            connection.execute(
                f"UPDATE {self.USER_APPLIANCES} SET best_for = ?, can_do = ? "
                "WHERE household_id = ? AND appliance_id = ?",
                (None if same else json.dumps(edited.best_for),
                 None if same else json.dumps(edited.can_do), household_id, appliance_id))
        return edited

    def remove(self, appliance_id: int, household_id: int | None = None) -> bool:
        with self.__connect() as connection, connection:
            cursor = connection.execute(
                f"DELETE FROM {self.USER_APPLIANCES} WHERE household_id = ? AND appliance_id = ?",
                (session.household_id(household_id), appliance_id))
        return cursor.rowcount > 0

    # the household's appliances, with their own feature edits applied, oldest first
    def list(self, household_id: int | None = None) -> list[Appliance]:
        columns = ", ".join(f"m.{c.strip()}" for c in self.__COLUMNS.split(","))
        with self.__connect() as connection:
            rows = connection.execute(
                f"""SELECT {columns}, u.best_for, u.can_do FROM {self.USER_APPLIANCES} u
                    JOIN {self.MODELS} m ON m.id = u.appliance_id
                    WHERE u.household_id = ? ORDER BY u.added_at, m.id""",
                (session.household_id(household_id),)).fetchall()
        appliances = []
        for row in rows:
            try:
                appliance = self.__from_row(row[:11])
                if row[11] is not None:
                    appliance = appliance.with_features(json.loads(row[11]),
                                                        json.loads(row[12]))
            except (TypeError, ValueError):
                continue
            appliances.append(appliance)
        return appliances

    # the request with the user's kitchen added to their cooking preferences: the
    # appliance categories it covers (for the appliance rule) and a description of each
    # appliance (for the AI)
    def apply_to(self, request, household_id: int | None = None):
        appliances = self.list(household_id)
        if not appliances:
            return request
        cooking = request.cooking_preferences or CookingPreferences()
        covered = set()
        # no quick picks means "any appliance": one exact model must not narrow that
        if cooking.appliances:
            for appliance in appliances:
                covered |= appliance.categories()
        cooking = cooking.with_kitchen(covered, [a.describe() for a in appliances])
        return request.copy_with(cooking_preferences=cooking)
