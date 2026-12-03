import secrets
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime

from Accounts.session import Who

# people, households and who is in which, in the same SQLite database as the pantry:
#   users              each person: a name and the secret in their login link
#                      (no passwords). personal_household is their own space
#   households         a group sharing a pantry, kitchen, recipes and meal plans,
#                      with an invite code to join it
#   household_members  the household each person is in now (exactly one)
#   account_settings   small settings, e.g. who uses the desktop app on this computer
#
# Everyone starts in their own personal household. Joining another moves them there;
# leaving brings them back to their personal one, which is as they left it. The data
# from before accounts existed is user 1's, in household 1.

FIRST_USER = FIRST_HOUSEHOLD = 1
MAX_NAME = 40
CODE_LETTERS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"   # no 0/O or 1/I mix-ups
CODE_LENGTH = 6


def _now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _clean_name(name, what="name"):
    name = " ".join(str(name or "").split())
    if not name:
        raise ValueError(f"Please enter a {what}.")
    if len(name) > MAX_NAME:
        raise ValueError(f"A {what} can be up to {MAX_NAME} characters.")
    return name


def new_token() -> str:
    return secrets.token_urlsafe(16)


def new_code() -> str:
    return "".join(secrets.choice(CODE_LETTERS) for _ in range(CODE_LENGTH))


def clean_code(code) -> str:
    return "".join(str(code or "").split()).replace("-", "").upper()


@dataclass(frozen=True)
class Person:
    id: int
    name: str
    token: str
    personal_household: int
    household: int


@dataclass(frozen=True)
class Household:
    id: int
    name: str
    invite_code: str
    personal_of: int | None      # the person whose personal space this is, if any


class AccountStore:
    USERS = "users"
    HOUSEHOLDS = "households"
    MEMBERS = "household_members"
    SETTINGS = "account_settings"

    def __init__(self, db_name: str):
        self.__db_path = f"{db_name}.db"
        with self.__connect() as connection, connection:
            connection.executescript(f"""
                CREATE TABLE IF NOT EXISTS {self.HOUSEHOLDS} (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    invite_code TEXT NOT NULL UNIQUE,
                    personal_of INTEGER,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS {self.USERS} (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    token TEXT NOT NULL UNIQUE,
                    personal_household INTEGER NOT NULL REFERENCES {self.HOUSEHOLDS}(id),
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS {self.MEMBERS} (
                    user_id INTEGER PRIMARY KEY REFERENCES {self.USERS}(id) ON DELETE CASCADE,
                    household_id INTEGER NOT NULL REFERENCES {self.HOUSEHOLDS}(id),
                    joined_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS {self.SETTINGS} (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
            """)
            if connection.execute(f"SELECT COUNT(*) FROM {self.USERS}").fetchone()[0] == 0:
                # the data from before accounts: user 1 in household 1
                now = _now()
                connection.execute(
                    f"INSERT OR IGNORE INTO {self.HOUSEHOLDS} VALUES (?, ?, ?, ?, ?)",
                    (FIRST_HOUSEHOLD, "Home", self.__free_code(connection), FIRST_USER, now))
                connection.execute(f"INSERT INTO {self.USERS} VALUES (?, ?, ?, ?, ?)",
                                   (FIRST_USER, "Me", new_token(), FIRST_HOUSEHOLD, now))
                connection.execute(f"INSERT INTO {self.MEMBERS} VALUES (?, ?, ?)",
                                   (FIRST_USER, FIRST_HOUSEHOLD, now))

    def __connect(self):
        connection = sqlite3.connect(self.__db_path)
        connection.execute("PRAGMA foreign_keys = ON")
        return closing(connection)

    def __free_code(self, connection):
        while True:
            code = new_code()
            taken = connection.execute(
                f"SELECT 1 FROM {self.HOUSEHOLDS} WHERE invite_code = ?", (code,)).fetchone()
            if not taken:
                return code

    # ---------- reading ----------

    def __person(self, connection, where, parameters):
        row = connection.execute(
            f"""SELECT u.id, u.name, u.token, u.personal_household, m.household_id
                FROM {self.USERS} u JOIN {self.MEMBERS} m ON m.user_id = u.id
                WHERE {where}""", parameters).fetchone()
        return Person(*row) if row else None

    def person(self, user_id: int) -> Person:
        with self.__connect() as connection:
            found = self.__person(connection, "u.id = ?", (user_id,))
        if found is None:
            raise LookupError("That person isn't on this AffordEat.")
        return found

    # the person whose login link this is, or None
    def person_for_token(self, token: str) -> Person | None:
        if not token:
            return None
        with self.__connect() as connection:
            return self.__person(connection, "u.token = ?", (token,))

    def people(self) -> list[Person]:
        with self.__connect() as connection:
            rows = connection.execute(
                f"""SELECT u.id, u.name, u.token, u.personal_household, m.household_id
                    FROM {self.USERS} u JOIN {self.MEMBERS} m ON m.user_id = u.id
                    ORDER BY u.id""").fetchall()
        return [Person(*row) for row in rows]

    def household(self, household_id: int) -> Household:
        with self.__connect() as connection:
            row = connection.execute(
                f"SELECT id, name, invite_code, personal_of FROM {self.HOUSEHOLDS} "
                "WHERE id = ?", (household_id,)).fetchone()
        if row is None:
            raise LookupError("That household doesn't exist.")
        return Household(*row)

    # everyone in the household now, in the order they joined
    def members(self, household_id: int) -> list[Person]:
        with self.__connect() as connection:
            rows = connection.execute(
                f"""SELECT u.id, u.name, u.token, u.personal_household, m.household_id
                    FROM {self.MEMBERS} m JOIN {self.USERS} u ON u.id = m.user_id
                    WHERE m.household_id = ? ORDER BY m.joined_at, u.id""",
                (household_id,)).fetchall()
        return [Person(*row) for row in rows]

    # what the stores need to know about the person acting (Accounts/session.py)
    def who(self, user_id: int) -> Who:
        person = self.person(user_id)
        members = tuple(member.id for member in self.members(person.household))
        return Who(person.id, person.household, members or (person.id,))

    # ---------- people ----------

    # a new person, in their own new personal space. Their login link uses .token
    def add_person(self, name: str) -> Person:
        name = _clean_name(name)
        now = _now()
        with self.__connect() as connection, connection:
            household_id = connection.execute(
                f"INSERT INTO {self.HOUSEHOLDS} (name, invite_code, personal_of, created_at) "
                "VALUES (?, ?, NULL, ?)",
                (f"{name}'s kitchen", self.__free_code(connection), now)).lastrowid
            user_id = connection.execute(
                f"INSERT INTO {self.USERS} (name, token, personal_household, created_at) "
                "VALUES (?, ?, ?, ?)", (name, new_token(), household_id, now)).lastrowid
            connection.execute(f"UPDATE {self.HOUSEHOLDS} SET personal_of = ? WHERE id = ?",
                               (user_id, household_id))
            connection.execute(f"INSERT INTO {self.MEMBERS} VALUES (?, ?, ?)",
                               (user_id, household_id, now))
        return self.person(user_id)

    def rename_person(self, user_id: int, name: str) -> Person:
        name = _clean_name(name)
        with self.__connect() as connection, connection:
            connection.execute(f"UPDATE {self.USERS} SET name = ? WHERE id = ?", (name, user_id))
        return self.person(user_id)

    # a new login link; the old one stops working (e.g. it was shared by mistake)
    def new_login(self, user_id: int) -> Person:
        with self.__connect() as connection, connection:
            connection.execute(f"UPDATE {self.USERS} SET token = ? WHERE id = ?",
                               (new_token(), user_id))
        return self.person(user_id)

    # the server's own token (server_token.txt or AFFORDEAT_SERVER_TOKEN) stays the
    # first person's link, so the link printed before accounts existed still works
    def set_token(self, user_id: int, token: str) -> None:
        with self.__connect() as connection, connection:
            connection.execute(f"UPDATE {self.USERS} SET token = ? WHERE id = ?",
                               (token, user_id))

    # ---------- households ----------

    def rename_household(self, household_id: int, name: str) -> Household:
        name = _clean_name(name, "household name")
        with self.__connect() as connection, connection:
            connection.execute(f"UPDATE {self.HOUSEHOLDS} SET name = ? WHERE id = ?",
                               (name, household_id))
        return self.household(household_id)

    # a new invite code; the old one stops working
    def new_invite_code(self, household_id: int) -> Household:
        with self.__connect() as connection, connection:
            connection.execute(f"UPDATE {self.HOUSEHOLDS} SET invite_code = ? WHERE id = ?",
                               (self.__free_code(connection), household_id))
        return self.household(household_id)

    def household_for_code(self, code: str) -> Household | None:
        with self.__connect() as connection:
            row = connection.execute(
                f"SELECT id, name, invite_code, personal_of FROM {self.HOUSEHOLDS} "
                "WHERE invite_code = ?", (clean_code(code),)).fetchone()
        return Household(*row) if row else None

    # moves the person into the household with this invite code.
    # Returns (the household they were in, the one they're in now)
    def join(self, user_id: int, code: str) -> tuple[int, int]:
        person = self.person(user_id)
        household = self.household_for_code(code)
        if household is None:
            raise ValueError("That invite code isn't right. Check it with the person "
                             "who gave it to you.")
        if household.id == person.household:
            raise ValueError("You're already in this household.")
        self.__move(user_id, household.id)
        return person.household, household.id

    # back to their own personal space, as it was before they joined.
    # Returns (the household they left, their personal one)
    def leave(self, user_id: int) -> tuple[int, int]:
        person = self.person(user_id)
        if person.household == person.personal_household:
            raise ValueError("This is your own space, so there's nothing to leave.")
        self.__move(user_id, person.personal_household)
        return person.household, person.personal_household

    # another member sends someone back to their own space (e.g. they moved out)
    def remove_member(self, by_user: int, user_id: int) -> tuple[int, int]:
        by, person = self.person(by_user), self.person(user_id)
        if by.household != person.household:
            raise LookupError("That person isn't in your household.")
        if by_user == user_id:
            return self.leave(user_id)
        if person.household == person.personal_household:
            raise ValueError("This is their own space: they can't be removed from it.")
        return self.leave(user_id)

    def __move(self, user_id, household_id):
        with self.__connect() as connection, connection:
            connection.execute(
                f"UPDATE {self.MEMBERS} SET household_id = ?, joined_at = ? WHERE user_id = ?",
                (household_id, _now(), user_id))

    # ---------- settings ----------

    def setting(self, key: str, default: str | None = None) -> str | None:
        with self.__connect() as connection:
            row = connection.execute(f"SELECT value FROM {self.SETTINGS} WHERE key = ?",
                                     (key,)).fetchone()
        return row[0] if row else default

    def set_setting(self, key: str, value: str) -> None:
        with self.__connect() as connection, connection:
            connection.execute(
                f"INSERT INTO {self.SETTINGS} VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (key, str(value)))

    # who uses the desktop app on this computer (the first person until changed)
    def desktop_user(self) -> int:
        try:
            user_id = int(self.setting("desktop_user", FIRST_USER))
            self.person(user_id)
            return user_id
        except (ValueError, LookupError):
            return FIRST_USER

    def set_desktop_user(self, user_id: int) -> None:
        self.person(user_id)
        self.set_setting("desktop_user", user_id)
