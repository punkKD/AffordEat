import json
import sqlite3
from contextlib import closing
from dataclasses import dataclass, field
from datetime import datetime

from Accounts import session
from Meals.meal_plan_validator import MealPlanValidator
from Meals.recipe_levels import SPICE_NAMES
from Profile.user_profile import UserProfile

# people a household cooks for who don't use AffordEat themselves, e.g. Grandma who
# visits on Sundays: a name, diet, allergies and spice level, saved once and ticked
# under "Who's eating?" when they come. Shared by the household; no login.
# A guest's allergies count only in plans they're eating

MAX_GUESTS = 20
MAX_NAME = 40


def _now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


@dataclass(frozen=True)
class Guest:
    id: int
    name: str
    dietary_requirements: list = field(default_factory=list)
    allergies: list = field(default_factory=list)
    spice_tolerance: int = 3

    def to_json(self):
        return {"id": self.id, "name": self.name,
                "dietary_requirements": list(self.dietary_requirements),
                "diet_text": ", ".join(MealPlanValidator.DIETARY_OPTIONS[d]
                                       for d in self.dietary_requirements),
                "allergies": list(self.allergies),
                "allergy_text": ", ".join(UserProfile.allergy_label(a) for a in self.allergies),
                "spice_tolerance": self.spice_tolerance,
                "spice_text": SPICE_NAMES[self.spice_tolerance]}


# checks what was typed; returns (name, diets, allergies, spice) or raises ValueError
def clean_guest(name, dietary_requirements=(), allergies=(), spice_tolerance=3):
    name = " ".join(str(name or "").split())
    if not name:
        raise ValueError("Give the guest a name, e.g. Grandma.")
    if len(name) > MAX_NAME:
        raise ValueError(f"A name can be up to {MAX_NAME} characters.")
    diets = [d for d in MealPlanValidator.DIETARY_OPTIONS if d in set(dietary_requirements or [])]
    MealPlanValidator.validate_dietary_requirements(diets)
    if isinstance(spice_tolerance, bool) or spice_tolerance not in SPICE_NAMES:
        raise ValueError("Choose how spicy they like it.")
    return name, diets, UserProfile.clean_allergies(list(allergies or [])), spice_tolerance


class GuestStore:
    TABLE = "household_guests"

    def __init__(self, db_name: str):
        self.__db_path = f"{db_name}.db"
        with self.__connect() as connection, connection:
            connection.execute(f"""
                CREATE TABLE IF NOT EXISTS {self.TABLE} (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    household_id INTEGER NOT NULL,
                    name TEXT NOT NULL,
                    dietary_requirements TEXT NOT NULL DEFAULT '[]',
                    allergies TEXT NOT NULL DEFAULT '[]',
                    spice_tolerance INTEGER NOT NULL DEFAULT 3,
                    added_by INTEGER,
                    updated_at TEXT NOT NULL
                )""")

    def __connect(self):
        return closing(sqlite3.connect(self.__db_path))

    @staticmethod
    def __from_row(row):
        try:
            return Guest(row[0], row[1], json.loads(row[2]), json.loads(row[3]), row[4])
        except (TypeError, ValueError):
            return Guest(row[0], row[1])

    # the household's guests, by name
    def list(self, household_id: int | None = None) -> "list[Guest]":
        with self.__connect() as connection:
            rows = connection.execute(
                f"SELECT id, name, dietary_requirements, allergies, spice_tolerance "
                f"FROM {self.TABLE} WHERE household_id = ? ORDER BY name COLLATE NOCASE, id",
                (session.household_id(household_id),)).fetchall()
        return [self.__from_row(row) for row in rows]

    # only the household's own guests: an id from another household is ignored
    def find(self, guest_ids) -> "list[Guest]":
        wanted = set(guest_ids or [])
        return [guest for guest in self.list() if guest.id in wanted]

    def add(self, name, dietary_requirements=(), allergies=(), spice_tolerance=3) -> Guest:
        name, diets, allergies, spice = clean_guest(name, dietary_requirements, allergies,
                                                    spice_tolerance)
        if len(self.list()) >= MAX_GUESTS:
            raise ValueError(f"A household can save up to {MAX_GUESTS} guests.")
        with self.__connect() as connection, connection:
            guest_id = connection.execute(
                f"""INSERT INTO {self.TABLE} (household_id, name, dietary_requirements,
                        allergies, spice_tolerance, added_by, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (session.household_id(), name, json.dumps(diets), json.dumps(allergies),
                 spice, session.user_id(), _now())).lastrowid
        return Guest(guest_id, name, diets, allergies, spice)

    def update(self, guest_id, name, dietary_requirements=(), allergies=(),
               spice_tolerance=3) -> Guest:
        name, diets, allergies, spice = clean_guest(name, dietary_requirements, allergies,
                                                    spice_tolerance)
        with self.__connect() as connection, connection:
            cursor = connection.execute(
                f"""UPDATE {self.TABLE} SET name = ?, dietary_requirements = ?, allergies = ?,
                        spice_tolerance = ?, updated_at = ?
                    WHERE id = ? AND household_id = ?""",
                (name, json.dumps(diets), json.dumps(allergies), spice, _now(), guest_id,
                 session.household_id()))
        if cursor.rowcount == 0:
            raise LookupError("That guest isn't saved in your household.")
        return Guest(guest_id, name, diets, allergies, spice)

    def remove(self, guest_id) -> bool:
        with self.__connect() as connection, connection:
            cursor = connection.execute(
                f"DELETE FROM {self.TABLE} WHERE id = ? AND household_id = ?",
                (guest_id, session.household_id()))
        return cursor.rowcount > 0
