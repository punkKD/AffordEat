import os
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient

from Data.backups import DAILY, MANUAL, START, STARTUP_KEPT, Backups
from Meals.meal_plan_request import MealPlanRequest
from Profile.guest_store import MAX_GUESTS
from Profile.user_profile import UserProfile
from tests.test_family_meals import AskedAI
from tests.test_households import StoreTestCase
from tests.test_recipes import recipe
from tests.test_server import ServerTestCase


class GuestStoreTests(StoreTestCase):
    def setUp(self):
        super().setUp()
        self.guests = self.context.guest_store
        self.me = self.accounts.person(1)
        self.friend = self.accounts.add_person("Friend")      # in her own household

    def test_add_change_and_remove(self):
        with self.acting(self.me):
            grandma = self.guests.add("  Grandma ", ["vegetarian", "nonsense"],
                                      ["Peanuts", "peanuts"], 1)
            self.assertEqual((grandma.name, grandma.dietary_requirements, grandma.spice_tolerance),
                             ("Grandma", ["vegetarian"], 1))
            self.assertEqual(len(grandma.allergies), 1)
            self.guests.update(grandma.id, "Grandma Lim", ["vegan"], [], 0)
            self.assertEqual(self.guests.list()[0].name, "Grandma Lim")
            self.assertEqual(self.guests.list()[0].to_json()["spice_text"], "Not spicy")
            self.assertTrue(self.guests.remove(grandma.id))
            self.assertEqual(self.guests.list(), [])

    def test_checks_what_was_typed(self):
        with self.acting(self.me):
            for bad in (("",), ("x" * 41,), ("Grandma", [], [], 5), ("Grandma", [], [], True)):
                with self.assertRaises(ValueError):
                    self.guests.add(*bad)
            for number in range(MAX_GUESTS):
                self.guests.add(f"Guest {number}")
            with self.assertRaises(ValueError):
                self.guests.add("One too many")

    def test_another_household_cant_see_or_change_them(self):
        with self.acting(self.me):
            grandma = self.guests.add("Grandma")
        with self.acting(self.friend):
            self.assertEqual(self.guests.list(), [])
            self.assertEqual(self.guests.find([grandma.id]), [])
            with self.assertRaises(LookupError):
                self.guests.update(grandma.id, "Mine now")
            self.assertFalse(self.guests.remove(grandma.id))
        with self.acting(self.me):
            self.assertEqual(self.guests.list()[0].name, "Grandma")

    def test_a_guest_eating_counts_in_the_plan(self):
        profiles = self.context.profile_store
        with self.acting(self.me):
            profiles.save(UserProfile(["halal"], [], cooking={"spice_tolerance": 3}))
            grandma = self.guests.add("Grandma", ["vegetarian"], ["shellfish"], 0)
            eating = profiles.apply_to(MealPlanRequest(50, 3, [], [], guests=[grandma.id]))
            not_eating = profiles.apply_to(MealPlanRequest(50, 3, [], []))
        self.assertEqual(eating.dietary_requirements, ["halal", "vegetarian"])
        self.assertIn("shellfish", eating.allergies)
        self.assertEqual(eating.cooking_preferences.spice_tolerance, 0)
        self.assertEqual(eating.guests, [grandma.id])
        self.assertEqual(not_eating.dietary_requirements, ["halal"])
        self.assertNotIn("shellfish", not_eating.allergies)
        self.assertEqual(not_eating.cooking_preferences.spice_tolerance, 3)

    def test_copies_keep_the_guests(self):
        request = MealPlanRequest(50, 3, [], [], guests=[4, 5])
        self.assertEqual(request.copy_with(allergies=["eggs"]).guests, [4, 5])


class DesktopGuestTests(StoreTestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def test_ticking_a_guest_adds_a_person(self):
        from GUI.pages.meal_planner_page import MealPlannerPage
        c = self.context
        with self.acting(self.accounts.person(1)):
            grandma = c.guest_store.add("Grandma", ["vegetarian"])
            page = MealPlannerPage(c.meal_plan_service, c.pantry_manager, c.data_manager,
                                   profile_store=c.profile_store, recipe_store=c.recipe_store,
                                   members=lambda: [(1, "Me", True)], guests=c.guest_store.list)
        self.assertFalse(page.eaters_title.isHidden())             # shown for the guest
        self.assertFalse(page.guest_boxes[grandma.id].isChecked())
        page.guest_boxes[grandma.id].setChecked(True)
        self.assertEqual(page.people_input.value(), 2)
        self.assertEqual(page.people_input.minimum(), 2)
        self.assertEqual(page._read_family()["guests"], [grandma.id])
        page.guest_boxes[grandma.id].setChecked(False)
        self.assertEqual(page.people_input.value(), 1)

    def test_household_page_lists_guests(self):
        from GUI.pages.household_page import HouseholdPage
        c = self.context
        with self.acting(self.accounts.person(1)):
            c.guest_store.add("Grandma", [], ["peanuts"], 1)
            page = HouseholdPage(c.account_store, c.recipe_store, c.profile_store,
                                 backups=Backups(c.paths.data_dir))
            self.assertEqual(page.guests_box.count(), 1)
            self.assertTrue(page.backups_card.isVisibleTo(page))   # the first person


class ServerGuestTests(ServerTestCase):
    def test_guests_from_the_phone(self):
        added = self.client.post("/api/household/guests", json={
            "name": "Grandma", "dietary_requirements": ["vegetarian"],
            "allergies": ["shellfish"], "spice_tolerance": 0})
        self.assertEqual(added.status_code, 200, added.text)
        guest = added.json()["household"]["guests"][0]
        self.assertEqual((guest["name"], guest["spice_text"]), ("Grandma", "Not spicy"))
        self.assertEqual(self.client.get("/api/profile").json()["guests"][0]["id"], guest["id"])

        ai = AskedAI([recipe(f"Veg {n}", ("tofu", "rice")) for n in range(1, 4)])
        self.use_ai(ai)
        job = self.make_plan(people=2, guests=[guest["id"]])
        self.assertEqual(job["status"], "done", job)
        self.assertIn("vegetarian", ai.asked["dietary_requirements"])
        self.assertIn("shellfish", " ".join(ai.asked["allergies"]))

        changed = self.client.put(f"/api/household/guests/{guest['id']}", json={
            "name": "Grandma Lim", "spice_tolerance": 1})
        self.assertEqual(changed.json()["household"]["guests"][0]["name"], "Grandma Lim")
        self.assertIn(self.client.post("/api/household/guests", json={"name": " "})
                      .status_code, (400, 422))
        gone = self.client.delete(f"/api/household/guests/{guest['id']}")
        self.assertEqual(gone.json()["household"]["guests"], [])

    def test_only_the_first_person_sees_backups(self):
        self.assertIsNone(self.client.get("/api/backups").json()["latest"])
        taken = self.client.post("/api/backups").json()
        self.assertEqual((taken["count"], taken["latest"]["kind"]), (1, MANUAL))
        added = self.client.post("/api/household/people", json={"name": "Mum"}).json()
        mum = TestClient(self.client.app)
        mum.get(added["login_path"])
        self.assertEqual(mum.get("/api/backups").status_code, 404)
        self.assertEqual(mum.post("/api/backups").status_code, 404)


class BackupTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.data = Path(folder.name)
        self.backups = Backups(self.data)
        with closing(sqlite3.connect(self.data / "affordeat.db")) as connection, connection:
            connection.execute("CREATE TABLE pantry (name TEXT)")
            connection.execute("INSERT INTO pantry VALUES ('eggs')")

    def test_nothing_to_back_up_yet(self):
        self.assertIsNone(Backups(self.data / "empty").take())

    def test_a_whole_copy(self):
        backup = self.backups.take(START)
        with closing(sqlite3.connect(backup.path)) as copy:
            self.assertEqual(copy.execute("SELECT name FROM pantry").fetchall(), [("eggs",)])
        self.assertEqual(self.backups.latest().kind, START)
        self.assertEqual(list(self.backups.folder.glob("*.partial")), [])
        with self.assertRaises(ValueError):
            self.backups.take("hourly")

    def test_one_daily_copy_a_day(self):
        day = datetime(2026, 12, 3, 9, 0)
        self.assertIsNotNone(self.backups.take_daily(day))
        self.assertIsNone(self.backups.take_daily(day + timedelta(hours=5)))
        self.assertEqual([b.kind for b in self.backups.list()], [DAILY])

    def test_old_copies_are_pruned(self):
        start = datetime(2026, 11, 1, 9, 0)
        with mock.patch.dict(os.environ, {"AFFORDEAT_BACKUP_DAYS": "3"}):
            for day in range(6):
                self.backups.take_daily(start + timedelta(days=day))
                os.utime(self.backups.list()[0].path, (day, day + 1000))   # in order
            for minute in range(STARTUP_KEPT + 2):
                self.backups.take(START, start + timedelta(minutes=minute))
        kinds = [b.kind for b in self.backups.list()]
        self.assertEqual(kinds.count(DAILY), 3)
        self.assertEqual(kinds.count(START), STARTUP_KEPT)
        (self.backups.folder / "notes.db").write_text("mine")              # left alone
        self.backups.take(MANUAL)
        self.assertTrue((self.backups.folder / "notes.db").exists())


if __name__ == "__main__":
    unittest.main()
