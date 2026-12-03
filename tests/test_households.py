import os
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient

from Accounts import households, session
from Accounts.account_store import AccountStore, clean_code
from app_context import PROJECT_DIR, AppPaths, build_app_context
from Data.DataManager import create_history_table
from Meals.meal import Meal
from Pantry.pantry_item import PantryItem
from Profile.custom_restriction import CustomRestriction
from Profile.user_profile import UserProfile
from Recipes.recipe_store import RecipeStore
from server.app import TOKEN_HEADER, create_app
from tests.test_recipes import recipe
from tests.test_server import FakeAI, ServerTestCase


class StoreTestCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        data = Path(folder.name)
        self.context = build_app_context(
            AppPaths(data, data / "scans", PROJECT_DIR / "ai_providers.toml"), env={})
        self.accounts = self.context.account_store
        self.recipes = self.context.recipe_store

    def acting(self, person):
        return session.acting_as(self.accounts.who(person.id))


class AccountStoreTests(StoreTestCase):
    def test_first_person_owns_the_data_from_before(self):
        me = self.accounts.person(1)
        self.assertEqual((me.household, me.personal_household), (1, 1))
        self.assertEqual(self.accounts.who(1), session.Who(1, 1, (1,)))
        self.assertEqual(len(self.accounts.household(1).invite_code), 6)

    def test_add_join_and_leave(self):
        mum = self.accounts.add_person("  Mum ")
        self.assertEqual(mum.name, "Mum")
        self.assertNotEqual(mum.household, 1)                 # her own space first
        code = self.accounts.household(1).invite_code
        self.accounts.join(mum.id, f" {code.lower()} ")       # forgiving about case/spaces
        self.assertEqual(self.accounts.who(1).members, (1, mum.id))
        with self.assertRaises(ValueError):
            self.accounts.join(mum.id, code)                  # already in it
        with self.assertRaises(ValueError):
            self.accounts.leave(1)                            # can't leave your own space
        self.assertEqual(self.accounts.leave(mum.id), (1, mum.personal_household))
        self.assertEqual(self.accounts.who(1).members, (1,))

    def test_codes_links_and_names(self):
        with self.assertRaises(ValueError):
            self.accounts.join(1, "NOPE00")
        old = self.accounts.household(1).invite_code
        self.assertNotEqual(self.accounts.new_invite_code(1).invite_code, old)
        token = self.accounts.person(1).token
        self.assertNotEqual(self.accounts.new_login(1).token, token)
        self.assertIsNone(self.accounts.person_for_token(token))   # old link stops working
        with self.assertRaises(ValueError):
            self.accounts.rename_person(1, "   ")
        self.assertEqual(clean_code("ab-c 12"), "ABC12")

    def test_desktop_person(self):
        dad = self.accounts.add_person("Dad")
        self.assertEqual(self.accounts.desktop_user(), 1)
        self.accounts.set_desktop_user(dad.id)
        self.assertEqual(AccountStore(str(self.context.paths.db_name)).desktop_user(), dad.id)


class SharedDataTests(StoreTestCase):
    def setUp(self):
        super().setUp()
        self.mum = self.accounts.add_person("Mum")
        self.accounts.join(self.mum.id, self.accounts.household(1).invite_code)
        self.friend = self.accounts.add_person("Friend")      # in her own space

    def test_pantry_kitchen_plans_and_prices_are_the_households(self):
        pantry, prices = self.context.pantry_manager, self.context.price_store
        with self.acting(self.accounts.person(1)):
            pantry.add_item(PantryItem("eggs", 6, "pcs", "2026-12-01"))
            prices.report("eggs", "", 3.2, "FairPrice", "in_store")
        with self.acting(self.mum):
            self.assertEqual(pantry.get_ingredient_names(), ["eggs"])
            self.assertEqual(prices.my_price("eggs").price, 3.2)
            self.assertEqual(prices.my_price("eggs").ingredient, "eggs")
        with self.acting(self.friend):
            self.assertEqual(pantry.get_ingredient_names(), [])
            self.assertIsNone(prices.my_price("eggs"))
            pantry.add_item(PantryItem("milk", 1, "l", "2026-12-01"))
        with self.acting(self.mum):
            self.assertEqual(pantry.get_ingredient_names(), ["eggs"])

    def test_diet_is_personal_and_the_kitchen_is_shared(self):
        profiles = self.context.profile_store
        with self.acting(self.accounts.person(1)):
            profiles.save(UserProfile(["vegetarian"], [], cooking={
                "appliances": ["oven"], "spice_tolerance": 0}))
        with self.acting(self.mum):
            self.assertIsNone(profiles.load())                # her own diet isn't set yet
            self.assertEqual(profiles.load(self.mum.id, 1), None)
            # she adds a microwave to the shared kitchen
            profiles.save(UserProfile([], ["peanuts"], cooking={
                "spice_tolerance": 3, "appliances": ["oven", "microwave"]}))
            self.assertEqual(profiles.load().dietary_requirements, [])
        with self.acting(self.accounts.person(1)):
            mine = profiles.load()
            self.assertEqual(mine.dietary_requirements, ["vegetarian"])
            self.assertEqual(mine.cooking.spice_tolerance, 0)
            self.assertEqual(mine.cooking.appliances, ["oven", "microwave"])

    def test_someone_new_keeps_the_households_kitchen(self):
        from Profile.first_run import finish_setup
        profiles = self.context.profile_store
        with self.acting(self.accounts.person(1)):
            profiles.save(UserProfile(cooking={"appliances": ["oven", "microwave"]}))
        with self.acting(self.mum):
            self.assertEqual(profiles.load_or_blank().cooking.appliances, ["oven", "microwave"])
            finish_setup(profiles)                   # "skip" on her first run
            profiles.save(profiles.load().with_allergies(["peanuts"]))
        with self.acting(self.accounts.person(1)):
            self.assertEqual(profiles.load().cooking.appliances, ["oven", "microwave"])

    def test_plans_avoid_everyones_allergies(self):
        from Meals.meal_plan_request import MealPlanRequest
        profiles = self.context.profile_store
        with self.acting(self.mum):
            profiles.save(UserProfile([], ["peanuts"], [
                CustomRestriction("Kiwi allergy", ["kiwi"]),
                CustomRestriction("No beef", ["beef"], kind="diet")]))
        with self.acting(self.accounts.person(1)):
            profiles.save(UserProfile(["halal"], ["eggs"]))
            request = profiles.apply_to(MealPlanRequest(30, 3, [], []))
        self.assertEqual(request.dietary_requirements, ["halal"])     # diets stay personal
        self.assertEqual(set(request.allergies), {"eggs", "peanuts"})
        self.assertEqual([r.name for r in request.custom_restrictions], ["Kiwi allergy"])
        with self.acting(self.friend):                    # not in that household
            self.assertEqual(profiles.apply_to(MealPlanRequest(30, 3, [], [])).allergies, [])

    def test_own_recipes_are_shared_and_favourites_and_ratings_are_not(self):
        me = self.accounts.person(1)
        with self.acting(me):
            self.recipes.save_own(Meal.from_dict(recipe("Mum's Soup")), notes="More ginger")
            self.recipes.record([Meal.from_dict(recipe("Egg Rice"))])
            self.recipes.save(Meal.from_dict(recipe("Egg Rice")))
            self.recipes.set_rating("Egg Rice", 1)
        with self.acting(self.mum):
            self.assertEqual([m.name for m in self.recipes.list()], ["Mum's Soup"])
            self.assertEqual(self.recipes.notes_for("Mum's Soup"), "More ginger")
            self.assertFalse(self.recipes.is_saved("Egg Rice"))
            self.assertEqual(self.recipes.ratings(), {})
            self.assertEqual(self.recipes.library_count(), 2)
        with self.acting(self.friend):
            self.assertEqual(self.recipes.list(), [])
            self.assertEqual(self.recipes.library_count(), 1)     # the AI library only
            # her own recipe can have the same name as another household's
            self.recipes.save_own(Meal.from_dict(recipe("Mum's Soup")))
            self.assertEqual(self.recipes.own_names(), {"mum's soup"})
            self.assertEqual(self.recipes.notes_for("Mum's Soup"), "")

    def test_an_ai_recipe_never_overwrites_a_households_own(self):
        with self.acting(self.accounts.person(1)):
            own = Meal.from_dict(recipe("Egg Rice", ("eggs", "rice", "spring onion")))
            self.recipes.save_own(own)
        with self.acting(self.friend):
            self.recipes.record([Meal.from_dict(recipe("Egg Rice", ("eggs", "rice")))])
        with self.acting(self.mum):
            found = next(m for m in self.recipes.library() if m.name == "Egg Rice")
            self.assertEqual(len(found.ingredients), 3)
            self.assertEqual(self.recipes.library_count(), 1)     # one Egg Rice, theirs

    def test_join_with_recipes_and_leave_with_the_ones_you_wrote(self):
        with self.acting(self.friend):
            self.recipes.save_own(Meal.from_dict(recipe("Friend's Laksa")))
            self.recipes.set_rating("Friend's Laksa", 1)
        code = self.accounts.household(1).invite_code
        self.assertEqual(households.join(self.accounts, self.recipes, self.friend.id, code,
                                         bring_recipes=True), 1)
        with self.acting(self.mum):
            self.recipes.save_own(Meal.from_dict(recipe("Mum's Soup")))
        with self.acting(self.accounts.person(self.friend.id)):
            self.assertEqual(self.recipes.own_names(), {"friend's laksa", "mum's soup"})
            self.assertEqual(self.recipes.ratings(), {"friend's laksa": 1})
            self.recipes.save_own(Meal.from_dict(recipe("Friend's Curry")))
        self.assertEqual(households.leave(self.accounts, self.recipes, self.friend.id), 1)
        with self.acting(self.accounts.person(self.friend.id)):
            # her space as she left it, plus the recipe she wrote while away
            self.assertEqual(self.recipes.own_names(), {"friend's laksa", "friend's curry"})
        with self.acting(self.mum):           # the household keeps everything
            self.assertIn("friend's curry", self.recipes.own_names())

    def test_join_without_recipes(self):
        with self.acting(self.friend):
            self.recipes.save_own(Meal.from_dict(recipe("Friend's Laksa")))
        households.join(self.accounts, self.recipes, self.friend.id,
                        self.accounts.household(1).invite_code)
        with self.acting(self.accounts.person(self.friend.id)):
            self.assertEqual(self.recipes.own_names(), set())

    def test_remove_a_member(self):
        with self.assertRaises(ValueError):
            households.remove(self.accounts, self.recipes, self.mum.id, 1)   # 1's own space
        households.remove(self.accounts, self.recipes, 1, self.mum.id)
        self.assertEqual(self.accounts.who(1).members, (1,))
        with self.assertRaises(LookupError):
            households.remove(self.accounts, self.recipes, 1, self.friend.id)


class DesktopHouseholdTests(StoreTestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        super().setUp()
        from unittest import mock
        from PySide6.QtWidgets import QMessageBox
        for name in ("information", "warning"):
            patcher = mock.patch.object(QMessageBox, name)
            patcher.start()
            self.addCleanup(patcher.stop)
        patcher = mock.patch.object(QMessageBox, "question",
                                    return_value=QMessageBox.StandardButton.Yes)
        patcher.start()
        self.addCleanup(patcher.stop)
        session.set_default(self.accounts.who(1))
        self.addCleanup(session.set_default, session.Who())

    def page(self, can_change=None):
        from GUI.pages.household_page import HouseholdPage
        return HouseholdPage(self.accounts, self.recipes, self.context.profile_store,
                             address=lambda: "https://pc.example", can_change=can_change)

    def test_add_someone_and_copy_their_link(self):
        page = self.page()
        page.new_name_input.setText("Mum")
        page._add_person()
        mum = self.accounts.people()[-1]
        self.assertEqual(mum.household, 1)
        self.assertIn(f"https://pc.example/login?token={mum.token}", page.last_message)
        self.assertEqual(page.members_box.count(), 2)
        self.assertFalse(page.leave_card.isVisibleTo(page))     # it's my own space

    def test_join_and_switch_reload_the_app(self):
        friend = self.accounts.add_person("Friend")
        page = self.page()
        changed = []
        page.person_changed.connect(lambda: changed.append(True))
        page.code_input.setText(self.accounts.household(friend.household).invite_code)
        page._join()
        self.assertEqual(changed, [True])
        self.assertEqual(session.who().household_id, friend.household)
        page.refresh()
        self.assertTrue(page.leave_card.isVisibleTo(page))
        page._switch_person(page.person_picker.findData(friend.id))
        self.assertEqual(session.who().user_id, friend.id)
        self.assertEqual(self.accounts.desktop_user(), friend.id)

    def test_nothing_moves_while_a_plan_is_unsaved(self):
        page = self.page(can_change=lambda: "Save your plan first.")
        page.code_input.setText(self.accounts.household(
            self.accounts.add_person("Friend").household).invite_code)
        page._join()
        self.assertEqual(page.last_message, "Save your plan first.")
        self.assertEqual(self.accounts.person(1).household, 1)


class UpgradeTests(unittest.TestCase):
    # a database from before households: own recipes with a unique name, favourites
    # without a person, and plans and pantry items without a household
    def test_old_database_becomes_person_1s(self):
        with tempfile.TemporaryDirectory() as folder:
            db_name = str(Path(folder) / "affordeat")
            with closing(sqlite3.connect(f"{db_name}.db")) as connection, connection:
                connection.executescript("""
                    CREATE TABLE recipes (id INTEGER PRIMARY KEY AUTOINCREMENT,
                        name TEXT NOT NULL UNIQUE COLLATE NOCASE, recipe_json TEXT NOT NULL,
                        created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
                        source TEXT NOT NULL DEFAULT 'ai');
                    CREATE TABLE saved_recipes (recipe_id INTEGER PRIMARY KEY
                        REFERENCES recipes(id) ON DELETE CASCADE, saved_at TEXT NOT NULL);
                    CREATE TABLE user_appliances (user_id INTEGER NOT NULL DEFAULT 1,
                        appliance_id INTEGER NOT NULL, best_for TEXT, can_do TEXT,
                        added_at TEXT NOT NULL, PRIMARY KEY (user_id, appliance_id));
                """)
                import json
                for number, (name, source) in enumerate([("Egg Rice", "ai"),
                                                         ("Mum's Soup", "mine")], start=1):
                    connection.execute(
                        "INSERT INTO recipes VALUES (?, ?, ?, 'x', 'x', ?)",
                        (number, name, json.dumps(recipe(name)), source))
                    connection.execute("INSERT INTO saved_recipes VALUES (?, 'x')", (number,))
            create_history_table(db_name, "meal_plans")
            AccountStore(db_name)
            store = RecipeStore(db_name)
            with session.acting_as(session.Who(1, 1, (1,))):
                self.assertEqual({m.name for m in store.list()}, {"Egg Rice", "Mum's Soup"})
                self.assertEqual(store.own_names(), {"mum's soup"})
            with session.acting_as(session.Who(2, 2, (2,))):
                self.assertEqual(store.list(), [])
                self.assertEqual(store.library_count(), 1)
            with closing(sqlite3.connect(f"{db_name}.db")) as connection:
                self.assertEqual(connection.execute("PRAGMA foreign_key_check").fetchall(), [])


class ServerHouseholdTests(ServerTestCase):
    def setUp(self):
        super().setUp()
        added = self.client.post("/api/household/people", json={"name": "Mum"}).json()
        self.assertEqual(added["name"], "Mum")
        self.mum = TestClient(self.client.app)
        self.assertEqual(self.mum.get(added["login_path"], follow_redirects=False)
                         .status_code, 303)

    def test_each_person_sees_their_household(self):
        me = self.client.get("/api/household").json()
        self.assertEqual([m["name"] for m in me["household"]["members"]], ["Me", "Mum"])
        self.assertEqual(self.mum.get("/api/household").json()["me"]["name"], "Mum")
        self.client.post("/api/pantry", json={"name": "eggs", "quantity": 6, "unit": "pcs"})
        names = [item["name"] for item in self.mum.get("/api/pantry").json()["items"]]
        self.assertEqual(names, ["eggs"])

    def test_plans_are_shared_and_the_ai_runs_for_the_household(self):
        self.make_plan()
        self.assertIsNotNone(self.mum.get("/api/plan").json()["draft"])
        friend = self.client.post("/api/household/people",
                                  json={"name": "Friend", "join": False}).json()
        other = TestClient(self.client.app)
        other.get(friend["login_path"])
        self.assertIsNone(other.get("/api/plan").json()["draft"])

    def test_leave_and_join_by_code(self):
        code = self.client.get("/api/household").json()["household"]["invite_code"]
        left = self.mum.post("/api/household/leave").json()
        self.assertTrue(left["household"]["own_space"])
        self.assertEqual(self.client.get("/api/household").json()["household"]["members"][0]
                         ["name"], "Me")
        self.assertEqual(self.mum.post("/api/household/join", json={"code": "WRONG1"})
                         .status_code, 400)
        joined = self.mum.post("/api/household/join", json={"code": code}).json()
        self.assertFalse(joined["household"]["own_space"])

    def test_new_link_keeps_this_phone_signed_in(self):
        old = self.mum.get("/api/household").json()["me"]["login_path"]
        self.assertEqual(self.mum.post("/api/me/new-link").status_code, 200)
        self.assertEqual(self.mum.get("/api/household").status_code, 200)
        self.assertEqual(TestClient(self.client.app).get(old, follow_redirects=False)
                         .status_code, 401)

    def test_the_printed_link_is_the_first_persons(self):
        self.assertEqual(self.context.account_store.person(1).token, "test-token")
        self.assertEqual(TestClient(self.client.app, headers={TOKEN_HEADER: "nope"})
                         .get("/api/household").status_code, 401)


if __name__ == "__main__":
    unittest.main()
