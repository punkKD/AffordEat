import json
import sqlite3
from contextlib import closing
from datetime import datetime

from Accounts import session
from Meals.family_meals import Eater, combine_diets, dish_rules, person_key
from Profile.cooking_preferences import CookingPreferences
from Profile.guest_store import GuestStore
from Profile.user_profile import UserProfile

# what the household shares in "My Kitchen"; the rest of CookingPreferences (cooking
# skill and spice) is each person's own
KITCHEN_KEYS = ("appliances", "cookware", "abilities")


# the names of someone's diet-type custom restrictions, e.g. ("No beef",)
def _diet_restrictions(restrictions):
    return tuple(r.name for r in restrictions if r.kind == "diet")


def _now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


# saves each person's diet, allergies, cooking skill and spice in the same SQLite
# database as the pantry, and each household's kitchen (appliances, cookware and what
# they can do):
#   user_profiles       one row per person
#   household_kitchens  one row per household
#   user_profile        the single profile from before accounts (moved to person 1)
# The stores ask Accounts/session.py who is using the app
class ProfileStore:
    TABLE = "user_profiles"
    KITCHENS = "household_kitchens"
    OLD_TABLE = "user_profile"

    def __init__(self, db_name: str):
        self.__db_path = f"{db_name}.db"   # same naming as DBStorage: "affordeat" -> affordeat.db
        self.__create_tables()
        self.guests = GuestStore(db_name)   # people cooked for who have no account

    def __create_tables(self):
        with closing(sqlite3.connect(self.__db_path)) as connection, connection:
            connection.executescript(f"""
                CREATE TABLE IF NOT EXISTS {self.TABLE} (
                    user_id INTEGER PRIMARY KEY,
                    dietary_requirements TEXT NOT NULL,
                    allergies TEXT NOT NULL,
                    custom_restrictions TEXT NOT NULL DEFAULT '[]',
                    cooking TEXT NOT NULL DEFAULT '{{}}',
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS {self.KITCHENS} (
                    household_id INTEGER PRIMARY KEY,
                    cooking TEXT NOT NULL DEFAULT '{{}}',
                    updated_at TEXT NOT NULL
                );
            """)
            self.__move_old_profile(connection)

    # the single profile from before accounts becomes person 1's, and its kitchen
    # household 1's
    def __move_old_profile(self, connection):
        found = connection.execute("SELECT name FROM sqlite_master WHERE type = 'table' "
                                   "AND name = ?", (self.OLD_TABLE,)).fetchone()
        if not found:
            return
        columns = [row[1] for row in connection.execute(f"PRAGMA table_info({self.OLD_TABLE})")]
        restrictions = "custom_restrictions" if "custom_restrictions" in columns else "'[]'"
        cooking = "cooking" if "cooking" in columns else "'{}'"
        row = connection.execute(
            f"SELECT dietary_requirements, allergies, {restrictions}, {cooking}, updated_at "
            f"FROM {self.OLD_TABLE} WHERE id = 1").fetchone()
        if row is not None:
            connection.execute(f"INSERT OR IGNORE INTO {self.TABLE} VALUES (1, ?, ?, ?, ?, ?)",
                               row)
            connection.execute(f"INSERT OR IGNORE INTO {self.KITCHENS} VALUES (1, ?, ?)",
                               (row[3], row[4]))
        connection.execute(f"DROP TABLE {self.OLD_TABLE}")

    # ---------- one person ----------

    # the person's profile with their household's kitchen, or None if they haven't set
    # one up yet. A damaged row also returns None, so the person is simply asked again
    def load(self, user_id: int | None = None,
             household_id: int | None = None) -> UserProfile | None:
        user_id = session.user_id(user_id)
        household_id = session.household_id(household_id)
        with closing(sqlite3.connect(self.__db_path)) as connection:
            row = connection.execute(
                f"SELECT dietary_requirements, allergies, custom_restrictions, cooking "
                f"FROM {self.TABLE} WHERE user_id = ?", (user_id,)).fetchone()
            kitchen = connection.execute(
                f"SELECT cooking FROM {self.KITCHENS} WHERE household_id = ?",
                (household_id,)).fetchone()
        if row is None:
            return None
        try:
            cooking = json.loads(row[3]) or {}
            shared = json.loads(kitchen[0]) if kitchen else {}
            cooking.update({key: shared[key] for key in KITCHEN_KEYS if key in shared})
            return UserProfile(json.loads(row[0]), json.loads(row[1]), json.loads(row[2]),
                               cooking)
        except (TypeError, ValueError, AttributeError):
            return None

    # the saved profile, or a blank one with the household's kitchen, for someone who
    # hasn't set theirs up yet (e.g. they just joined): editing it keeps the kitchen
    def load_or_blank(self) -> UserProfile:
        profile = self.load()
        if profile is not None:
            return profile
        with closing(sqlite3.connect(self.__db_path)) as connection:
            kitchen = connection.execute(
                f"SELECT cooking FROM {self.KITCHENS} WHERE household_id = ?",
                (session.household_id(),)).fetchone()
        try:
            shared = json.loads(kitchen[0]) if kitchen else {}
            return UserProfile(cooking={key: shared[key] for key in KITCHEN_KEYS
                                        if key in shared})
        except (TypeError, ValueError, AttributeError):
            return UserProfile()

    # the person's part goes in their row, the kitchen in the household's. A first
    # profile with an empty kitchen (e.g. "skip" on the first run) leaves the
    # household's kitchen as it is
    def save(self, profile: UserProfile, user_id: int | None = None,
             household_id: int | None = None) -> None:
        user_id = session.user_id(user_id)
        household_id = session.household_id(household_id)
        cooking = profile.cooking.to_dict()
        kitchen = {key: cooking.pop(key) for key in KITCHEN_KEYS if key in cooking}
        now = _now()
        with closing(sqlite3.connect(self.__db_path)) as connection, connection:
            first = connection.execute(f"SELECT 1 FROM {self.TABLE} WHERE user_id = ?",
                                       (user_id,)).fetchone() is None
            keep_kitchen = first and not any(kitchen.values())
            connection.execute(
                f"""INSERT INTO {self.TABLE}
                        (user_id, dietary_requirements, allergies, custom_restrictions,
                         cooking, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    ON CONFLICT(user_id) DO UPDATE SET
                        dietary_requirements = excluded.dietary_requirements,
                        allergies = excluded.allergies,
                        custom_restrictions = excluded.custom_restrictions,
                        cooking = excluded.cooking,
                        updated_at = excluded.updated_at""",
                (user_id, json.dumps(profile.dietary_requirements),
                 json.dumps(profile.allergies),
                 json.dumps([restriction.to_dict() for restriction in profile.custom_restrictions]),
                 json.dumps(cooking), now),
            )
            connection.execute(
                f"""INSERT INTO {self.KITCHENS} (household_id, cooking, updated_at)
                    VALUES (?, ?, ?)
                    ON CONFLICT(household_id) DO UPDATE SET
                        cooking = excluded.cooking, updated_at = excluded.updated_at
                    WHERE NOT ?""",
                (household_id, json.dumps(kitchen), now, keep_kitchen))

    # ---------- the household ----------

    # what the other people in the household can't eat: (allergies, custom allergies,
    # {person: what they can't eat}). Their diets (e.g. vegetarian) aren't included
    def household_allergies(self, user_id: int | None = None, members=None):
        user_id = session.user_id(user_id)
        members = session.who().members if members is None else members
        allergies, restrictions = [], []
        for member in members:
            if member == user_id:
                continue
            profile = self.load(member)
            if profile is None:
                continue
            allergies += [a for a in profile.allergies if a not in allergies]
            restrictions += [r for r in profile.custom_restrictions
                             if r.kind == "allergy" and r not in restrictions]
        return allergies, restrictions

    # the saved profile with the request's diet and allergies applied, plus:
    #   - everyone else's allergies in the household: a shared plan must be safe for all
    #   - for the others eating (request.eaters) and saved guests (request.guests):
    #     their diets and dietary restrictions too, and the mildest spice tolerance.
    #     Cooking skill stays the cook's
    #   - for a spread's dishes some people skip (request.dish_skips): what each of those
    #     dishes must suit instead (request.dish_rules, Meals/family_meals.py)
    # Without a saved profile, only the others' parts are added
    def apply_to(self, request):
        profile = self.load()
        request = request if profile is None else profile.apply_to(request)
        who = session.who()
        cooking = request.cooking_preferences
        me = Eater(person_key("user", who.user_id), self.person_name(who.user_id),
                   tuple(request.dietary_requirements),
                   _diet_restrictions(request.custom_restrictions),
                   cooking.spice_tolerance if cooking is not None else None)
        eaters = [me]
        diets = [request.dietary_requirements]
        restrictions = list(request.custom_restrictions)
        for user_id in request.eaters:
            if user_id == who.user_id or user_id not in who.members:
                continue
            other = self.load(user_id)
            if other is None:
                continue
            diets.append(other.dietary_requirements)
            restrictions += [r for r in other.custom_restrictions if r not in restrictions]
            eaters.append(Eater(person_key("user", user_id), self.person_name(user_id),
                                tuple(other.dietary_requirements),
                                _diet_restrictions(other.custom_restrictions),
                                other.cooking.spice_tolerance))
        allergies, household = self.household_allergies()
        restrictions += [r for r in household if r not in restrictions]
        # saved guests eating this time: their diet, allergies and spice too
        for guest in self.guests.find(request.guests):
            diets.append(guest.dietary_requirements)
            allergies += [a for a in guest.allergies if a not in allergies]
            eaters.append(Eater(person_key("guest", guest.id), guest.name,
                                tuple(guest.dietary_requirements), (), guest.spice_tolerance))
        spices = [eater.spice for eater in eaters if eater.spice is not None]
        spice = min(spices) if spices else None
        rules = dish_rules(request.dish_skips, eaters)
        if profile is None and len(diets) == 1 and not allergies and not rules \
               and restrictions == request.custom_restrictions and spice is None:
            return request                  # nothing to add
        if spice is not None and (cooking is None or spice != cooking.spice_tolerance):
            cooking = (cooking or CookingPreferences()).with_changes(spice_tolerance=spice)
        return request.copy_with(
            dietary_requirements=combine_diets(*diets),
            allergies=request.allergies + [a for a in allergies if a not in request.allergies],
            custom_restrictions=restrictions, cooking_preferences=cooking, dish_rules=rules)

    # a person's name, for "not for Mum" ("" when they can't be found)
    def person_name(self, user_id) -> str:
        try:
            with closing(sqlite3.connect(self.__db_path)) as connection:
                row = connection.execute("SELECT name FROM users WHERE id = ?",
                                         (user_id,)).fetchone()
        except sqlite3.Error:
            return ""
        return row[0] if row else ""
