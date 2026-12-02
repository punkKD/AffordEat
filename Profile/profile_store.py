import json
import sqlite3
from contextlib import closing
from datetime import datetime

from Profile.user_profile import UserProfile


# saves the user's diet and allergies in the same SQLite database as the pantry.
# One row (id = 1): this is a single-user app for now
class ProfileStore:
    TABLE = "user_profile"

    def __init__(self, db_name: str):
        self.__db_path = f"{db_name}.db"   # same naming as DBStorage: "smart_grocer" -> smart_grocer.db
        self.__create_table()

    def __create_table(self):
        with closing(sqlite3.connect(self.__db_path)) as connection, connection:
            connection.execute(f"""
                CREATE TABLE IF NOT EXISTS {self.TABLE} (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    dietary_requirements TEXT NOT NULL,
                    allergies TEXT NOT NULL,
                    custom_restrictions TEXT NOT NULL DEFAULT '[]',
                    cooking TEXT NOT NULL DEFAULT '{{}}',
                    updated_at TEXT NOT NULL
                )
            """)
            # a table made by an older version may not have the newer columns
            columns = [row[1] for row in connection.execute(f"PRAGMA table_info({self.TABLE})")]
            for column, default in (("custom_restrictions", "'[]'"), ("cooking", "'{}'")):
                if column not in columns:
                    connection.execute(f"ALTER TABLE {self.TABLE} ADD COLUMN "
                                       f"{column} TEXT NOT NULL DEFAULT {default}")

    # the saved profile, or None if the user hasn't set one up yet.
    # A damaged row also returns None, so the user is simply asked again
    def load(self) -> UserProfile | None:
        with closing(sqlite3.connect(self.__db_path)) as connection:
            row = connection.execute(
                f"SELECT dietary_requirements, allergies, custom_restrictions, cooking "
                f"FROM {self.TABLE} WHERE id = 1"
            ).fetchone()
        if row is None:
            return None
        try:
            return UserProfile(json.loads(row[0]), json.loads(row[1]), json.loads(row[2]),
                               json.loads(row[3]))
        except (TypeError, ValueError):
            return None

    def save(self, profile: UserProfile) -> None:
        with closing(sqlite3.connect(self.__db_path)) as connection, connection:
            connection.execute(
                f"""INSERT INTO {self.TABLE}
                        (id, dietary_requirements, allergies, custom_restrictions, cooking,
                         updated_at)
                    VALUES (1, ?, ?, ?, ?, ?)
                    ON CONFLICT(id) DO UPDATE SET
                        dietary_requirements = excluded.dietary_requirements,
                        allergies = excluded.allergies,
                        custom_restrictions = excluded.custom_restrictions,
                        cooking = excluded.cooking,
                        updated_at = excluded.updated_at""",
                (json.dumps(profile.dietary_requirements), json.dumps(profile.allergies),
                 json.dumps([restriction.to_dict() for restriction in profile.custom_restrictions]),
                 json.dumps(profile.cooking.to_dict()),
                 datetime.now().astimezone().isoformat(timespec="seconds")),
            )

    # the saved profile with the request's diet and allergies applied;
    # the request is returned unchanged if no profile is saved
    def apply_to(self, request):
        profile = self.load()
        return request if profile is None else profile.apply_to(request)
