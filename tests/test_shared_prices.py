import os
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from Prices.price_store import PriceStore
from Prices.shared_prices import Vote, publish
from tests.test_prices import ai_meals
from tests.test_server import ServerTestCase

NOW = datetime(2026, 12, 3, 12, 0).astimezone()


def vote(price, person, household, days_ago=1, store="FairPrice", promo=False, name="eggs"):
    return Vote(name, name, "Pasar Eggs", store, "in_store", price, person, household,
                (NOW - timedelta(days=days_ago)).isoformat(), promo)


class AgreementTests(unittest.TestCase):
    def test_three_people_from_two_households_who_agree(self):
        found = publish([vote(3.0, 1, 1), vote(3.2, 2, 1), vote(3.4, 3, 2)], NOW)["eggs"][0]
        self.assertEqual((found.price, found.low, found.high, found.people, found.households),
                         (3.2, 3.0, 3.4, 3, 2))
        self.assertEqual(found.to_json()["text"], "3 people paid $3.00 to $3.40 at FairPrice, in store")

    def test_not_enough_agreement(self):
        self.assertEqual(publish([vote(3.0, 1, 1), vote(3.2, 2, 2)], NOW), {})      # 2 people
        self.assertEqual(publish([vote(3.0, 1, 1), vote(3.1, 2, 1), vote(3.2, 3, 1)], NOW),
                         {})                                                       # 1 household
        # a typo is ignored, but then only 2 agree
        self.assertEqual(publish([vote(3.0, 1, 1), vote(3.1, 2, 2), vote(31, 3, 3)], NOW), {})

    def test_odd_ones_out_promotions_and_old_prices_are_left_out(self):
        votes = [vote(3.0, 1, 1), vote(3.1, 2, 2), vote(3.2, 3, 3), vote(0.3, 4, 4),
                 vote(1.5, 5, 5, promo=True), vote(9.0, 6, 6, days_ago=90)]
        found = publish(votes, NOW)["eggs"][0]
        self.assertEqual((found.price, found.people), (3.1, 3))

    def test_one_vote_per_person_their_latest(self):
        votes = [vote(9.0, 1, 1, days_ago=10), vote(3.0, 1, 1, days_ago=2),
                 vote(9.0, 1, 1, days_ago=5), vote(3.1, 2, 2), vote(3.2, 3, 2)]
        self.assertEqual(publish(votes, NOW)["eggs"][0].people, 3)
        # the same person three times is still one person
        self.assertEqual(publish([vote(3.0, 1, 1), vote(3.0, 1, 1), vote(3.0, 1, 1),
                                  vote(3.0, 2, 2)], NOW), {})

    def test_each_shop_separately_cheapest_first(self):
        votes = [vote(p, person, person, store=store) for person, (p, store) in enumerate(
            [(3.0, "Giant"), (3.0, "Giant"), (3.1, "Giant"),
             (2.6, "Sheng Siong"), (2.7, "Sheng Siong"), (2.8, "Sheng Siong")], start=1)]
        found = publish(votes, NOW)["eggs"]
        self.assertEqual([(f.store, f.price) for f in found],
                         [("Sheng Siong", 2.7), ("Giant", 3.0)])


class WithStore:
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = str(Path(folder.name) / "affordeat")
        self.store = PriceStore(self.db)

    def report(self, price, user, household, ingredient="eggs"):
        self.store.report(ingredient, "Pasar Eggs", price, "FairPrice", "in_store",
                          user_id=user, household_id=household)


class StoreTests(WithStore, unittest.TestCase):
    def test_plans_use_the_shared_price_unless_the_household_has_its_own(self):
        for price, user, household in ((3.0, 1, 1), (3.2, 2, 2), (3.1, 3, 3)):
            self.report(price, user, household)
        meals = ai_meals()
        self.assertEqual(self.store.apply_to_meals(meals, household_id=9), 1)
        eggs = meals[0]["ingredients"][1]
        self.assertEqual((eggs["estimated_price_sgd"], eggs["product"]), (3.1, "Pasar Eggs"))
        self.assertEqual(self.store.shared_in_use(household_id=9)["egg"].people, 3)
        # household 1 has its own price: that comes first, and isn't "in use" as shared
        meals = ai_meals()
        self.store.apply_to_meals(meals, household_id=1)
        self.assertEqual(meals[0]["ingredients"][1]["estimated_price_sgd"], 3.0)
        self.assertNotIn("egg", self.store.shared_in_use(household_id=1))

    def test_people_can_stop_sharing(self):
        for price, user, household in ((3.0, 1, 1), (3.2, 2, 2), (3.1, 3, 3)):
            self.report(price, user, household)
        self.assertTrue(self.store.sharing(user_id=2))
        self.store.set_sharing(False, user_id=2)
        self.assertFalse(self.store.sharing(user_id=2))
        self.assertEqual(self.store.shared_for("eggs"), [])
        self.store.set_sharing(True, user_id=2)
        self.assertEqual(len(self.store.shared_for("Eggs")), 1)

    def test_older_reports_get_their_household(self):
        path = f"{self.db}_old.db"
        connection = sqlite3.connect(path)
        connection.executescript("""
            CREATE TABLE stores (id INTEGER PRIMARY KEY AUTOINCREMENT, chain TEXT NOT NULL,
                branch TEXT NOT NULL DEFAULT '', latitude REAL, longitude REAL,
                UNIQUE (chain, branch));
            CREATE TABLE price_reports (id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL DEFAULT 1, ingredient_key TEXT NOT NULL,
                ingredient TEXT NOT NULL, product TEXT NOT NULL DEFAULT '',
                pack_size TEXT NOT NULL DEFAULT '', store_id INTEGER NOT NULL,
                channel TEXT NOT NULL, price REAL NOT NULL,
                on_promotion INTEGER NOT NULL DEFAULT 0, reported_at TEXT NOT NULL);
            CREATE TABLE user_prices (household_id INTEGER NOT NULL DEFAULT 1,
                ingredient_key TEXT NOT NULL, report_id INTEGER NOT NULL,
                PRIMARY KEY (household_id, ingredient_key));
            INSERT INTO stores (chain) VALUES ('FairPrice');
            INSERT INTO price_reports (user_id, ingredient_key, ingredient, store_id, channel,
                price, reported_at) VALUES (4, 'egg', 'eggs', 1, 'in_store', 3, '2026-12-01');
            INSERT INTO user_prices VALUES (7, 'egg', 1);
        """)
        connection.commit()
        connection.close()
        PriceStore(f"{self.db}_old")
        with closing(sqlite3.connect(path)) as connection:
            self.assertEqual(connection.execute(
                "SELECT household_id FROM price_reports").fetchone()[0], 7)


class ServerSharedPriceTests(ServerTestCase):
    def test_shared_prices_on_the_shopping_list_and_price_sheet(self):
        self.make_plan()
        plan = self.client.post("/api/plan/draft/save").json()
        item = plan["shopping_list"][0]
        self.assertIsNone(item["shared_price"])
        for price, user, household in ((2.0, 50, 50), (2.2, 51, 51), (2.1, 52, 52)):
            self.context.price_store.report(item["name"], "Shared Brand", price, "Giant",
                                            "in_store", user_id=user, household_id=household)
        self.client.post("/api/price-sharing", json={"sharing": True})        # reprices
        current = self.client.get("/api/plan").json()["current"]
        found = next(i for i in current["shopping_list"] if i["name"] == item["name"])
        self.assertEqual(found["estimated_price_sgd"], 2.1)
        self.assertEqual(found["shared_price"]["people"], 3)
        self.assertIsNone(found["my_price"])
        sheet = self.client.get(f"/api/prices/{item['name']}").json()
        self.assertEqual(sheet["shared"][0]["store"], "Giant")

        # my own price wins, and the tag goes
        self.client.post("/api/prices", json={"ingredient": item["name"], "price": 5,
                                              "store": "FairPrice"})
        current = self.client.get("/api/plan").json()["current"]
        found = next(i for i in current["shopping_list"] if i["name"] == item["name"])
        self.assertEqual((found["estimated_price_sgd"], found["shared_price"]), (5, None))

        self.assertTrue(self.client.get("/api/price-sharing").json()["sharing"])
        self.assertFalse(self.client.post("/api/price-sharing",
                                          json={"sharing": False}).json()["sharing"])


class RepriceEveryoneTests(unittest.TestCase):
    def test_each_households_open_plans_are_repriced_as_that_household(self):
        from Accounts import session
        from server.plan_state import HouseholdPlans

        class Plans:
            def __init__(self):
                self.seen = []

            def reprice(self):
                self.seen.append(session.household_id())

        plans = HouseholdPlans(None, None, None)
        plans._states.update({1: Plans(), 2: Plans()})
        with session.acting_as(session.Who(5, 2, (5,))):
            plans.reprice_everyone()
            self.assertEqual(session.household_id(), 2)
        self.assertEqual((plans._states[1].seen, plans._states[2].seen), ([1], [2]))


class DesktopSharedPriceTests(WithStore, unittest.TestCase):
    def test_price_dialog_and_household_switch(self):
        from PySide6.QtWidgets import QApplication
        from GUI.dialogs.price_dialog import PriceDialog
        app = QApplication.instance() or QApplication([])
        for price, user, household in ((3.0, 11, 11), (3.2, 12, 12), (3.1, 13, 13)):
            self.report(price, user, household)
        dialog = PriceDialog(self.store, "eggs", "Pasar Eggs", 3.4)
        self.assertIn("3 people", dialog.shared_label.text())
        self.assertIn("Plans use the cheapest", dialog.shared_label.text())
        self.assertIsNone(PriceDialog(self.store, "rice", "", 2).shared_label)
        from PySide6.QtWidgets import QLabel
        using = PriceDialog(self.store, "eggs", "Pasar Eggs", 3.1)
        self.assertTrue(any("uses the shared price, $3.10" in label.text()
                            for label in using.findChildren(QLabel)))
        self.assertIsNotNone(app)


if __name__ == "__main__":
    unittest.main()
