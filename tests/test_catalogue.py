import io
import json
import os
import statistics
import sys
import tempfile
import unittest
import urllib.error
import urllib.parse
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from Catalogue.cloud_catalogue import (CatalogueError, CatalogueState, CatalogueSync,
                                       SupabaseClient, shareable_recipe)
from Kitchen.appliance import Appliance
from Kitchen.appliance_lookup import ApplianceLookup
from Kitchen.appliance_store import ApplianceStore
from Meals.meal import Meal
from Prices.price_store import PriceStore
from Recipes.recipe_store import RecipeStore
from tests.test_prices import ai_meals
from tests.test_recipes import recipe
from tests.test_server import ServerTestCase

URL = "https://example.supabase.co"


class Reply(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


# Supabase as Catalogue/supabase.sql sets it up, in memory: the tables, the view and
# the three functions, so no test ever reaches the internet
class FakeSupabase:
    def __init__(self):
        self.recipes, self.appliances, self.prices = {}, {}, {}
        self.clock = 0
        self.requests = []
        self.fail = None

    def stamp(self):
        self.clock += 1
        return f"2026-12-03T10:00:{self.clock:02d}+00:00"

    def __call__(self, request, timeout=None):
        self.requests.append(request)
        if self.fail is not None:
            raise self.fail
        parts = urllib.parse.urlsplit(request.full_url)
        path = parts.path.removeprefix("/rest/v1/")
        query = dict(urllib.parse.parse_qsl(parts.query))
        if request.get_method() == "POST":
            body = json.loads(request.data)
            answer = getattr(self, path.replace("rpc/", "rpc_"))(**(body or {}))
        else:
            answer = self.select(path, query)
        return Reply(json.dumps(answer).encode())

    def rpc_add_recipes(self, p_install, p_recipes):
        added = 0
        for entry in p_recipes:
            if entry["name_key"] not in self.recipes:
                self.recipes[entry["name_key"]] = {**entry, "install": p_install,
                                                   "added_at": self.stamp()}
                added += 1
        return added

    def rpc_add_appliances(self, p_install, p_appliances):
        for entry in p_appliances:
            self.appliances.setdefault(entry["lookup_key"], {**entry, "added_at": self.stamp()})
        return len(p_appliances)

    def rpc_set_prices(self, p_install, p_prices):
        self.prices = {k: v for k, v in self.prices.items() if k[0] != p_install}
        for row in p_prices:
            self.prices[(p_install, row["ingredient_key"], row["store"], row["channel"])] = row
        return len(p_prices)

    def rpc_price_figures(self):
        groups = {}
        for row in self.prices.values():
            groups.setdefault((row["ingredient_key"], row["store"].lower(), row["channel"]),
                              []).append(row)
        return [{**rows[0], "price": statistics.median(r["price"] for r in rows),
                 "low": min(r["price"] for r in rows), "high": max(r["price"] for r in rows),
                 "people": sum(r["people"] for r in rows), "copies": len(rows),
                 "latest": "2026-12-03"} for rows in groups.values()]

    def select(self, table, query):
        rows = {"catalogue_recipes": self.recipes,
                "catalogue_appliances": self.appliances}[table].values()
        since = query["added_at"].removeprefix("gt.")
        found = sorted((row for row in rows if row["added_at"] > since),
                       key=lambda row: row["added_at"])
        return found[:int(query["limit"])]


class Copy:
    """One copy of AffordEat: its own database, joined to the fake Supabase."""

    def __init__(self, folder, name, supabase):
        db = str(Path(folder) / name)
        self.recipes, self.appliances = RecipeStore(db), ApplianceStore(db)
        self.prices, self.state = PriceStore(db), CatalogueState(db)
        self.sync = CatalogueSync(SupabaseClient(URL, "sb_publishable_test", opener=supabase),
                                  self.state, self.recipes, self.appliances, self.prices)


MICROWAVE = Appliance("microwave", "Panasonic", "NN-CD87", "Panasonic NN-CD87 Convection",
                      ["microwave", "bake"], ["grill"], 34, 1000, "web",
                      ["https://www.panasonic.com/sg"])


class CatalogueTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.supabase = FakeSupabase()
        self.mine = Copy(folder.name, "mine", self.supabase)
        self.friend = Copy(folder.name, "friend", self.supabase)

    def test_nothing_personal_goes_in(self):
        data = recipe("Family Spread", ("chicken", "kailan"), dishes=[
            {"name": "Soy Chicken", "kind": "meat", "not_for": ["Mum"]}])
        data["ingredients"][0]["already_at_home"] = True          # in this household's pantry
        meal = Meal.from_dict(data)
        shared = shareable_recipe(meal)
        self.assertNotIn("not_for", shared["dishes"][0])
        self.assertFalse(shared["ingredients"][0]["already_at_home"])

        self.mine.recipes.record([Meal.from_dict(recipe("Egg Rice", ("eggs", "rice")))])
        self.mine.recipes.save_own(Meal.from_dict(recipe("Grandma's Secret Soup", ("pork",))))
        self.mine.sync.sync()
        self.assertEqual(list(self.supabase.recipes), ["egg rice"])        # not her own

    def test_two_copies_share_recipes_appliances_and_prices(self):
        self.mine.recipes.record([Meal.from_dict(recipe("Egg Rice", ("eggs", "rice")))])
        self.mine.appliances.save_model(MICROWAVE)
        for price, person in ((3.0, 1), (3.2, 2), (3.1, 3)):
            self.mine.prices.report("eggs", "Pasar Eggs", price, "FairPrice", "in_store",
                                    user_id=person, household_id=person)
        done = self.mine.sync.sync()
        self.assertEqual((done["recipes_sent"], done["appliances_sent"], done["prices_sent"]),
                         (1, 1, 1))
        self.assertEqual(self.mine.sync.sync()["recipes_sent"], 0)          # sent once only

        got = self.friend.sync.sync()
        self.assertEqual((got["recipes_added"], got["appliances_added"]), (1, 1))
        self.assertEqual([m.name for m in self.friend.recipes.library()], ["Egg Rice"])
        self.assertEqual(self.friend.appliances.find_models("panasonic", "nncd87")[0].can_do,
                         ["grill"])
        meals = ai_meals()                      # the friend has no prices of their own
        self.friend.prices.apply_to_meals(meals, household_id=1)
        self.assertEqual(meals[0]["ingredients"][1]["estimated_price_sgd"], 3.1)
        figure = self.friend.prices.shared_in_use(household_id=1)["egg"]
        self.assertEqual((figure.origin, figure.label, figure.people),
                         ("catalogue", "Catalogue price", 3))
        self.assertIn("shared catalogue", figure.to_json()["text"])
        self.assertIn("Sent 0 recipes", self.friend.sync.status()["summary"])
        self.assertEqual(self.friend.sync.sync()["recipes_added"], 0)       # nothing new

    def test_this_servers_own_figures_come_before_the_catalogue(self):
        self.friend.prices.set_catalogue_prices([
            {"ingredient_key": "egg", "ingredient": "eggs", "store": "FairPrice",
             "channel": "in_store", "price": 9, "low": 9, "high": 9, "people": 3},
            {"ingredient_key": "x", "store": "Giant", "channel": "nowhere", "price": 1,
             "low": 1, "high": 1, "people": 3},                          # bad: skipped
            {"ingredient_key": "rice", "store": "Giant", "channel": "in_store", "price": 1,
             "low": 1, "high": 1, "people": 2}])                         # too few people
        self.assertEqual(list(self.friend.prices.catalogue_prices()), ["egg"])
        for price, person in ((3.0, 1), (3.2, 2), (3.1, 3)):
            self.friend.prices.report("eggs", "", price, "FairPrice", "in_store",
                                      user_id=person, household_id=person)
        self.assertEqual(self.friend.prices.shared_in_use(household_id=9)["egg"].price, 3.1)
        self.assertEqual([f.origin for f in self.friend.prices.shared_for("eggs")], ["here"])

    def test_the_appliance_lookup_asks_the_catalogue_before_the_ai(self):
        self.mine.appliances.save_model(MICROWAVE)
        self.mine.sync.sync()

        def no_ai(_prompt):
            raise AssertionError("the AI shouldn't be asked")

        lookup = ApplianceLookup(self.friend.appliances, no_ai, catalogue=self.friend.sync)
        found, used_ai = lookup.lookup("microwave", "Panasonic", "NN-CD87")
        self.assertEqual((found[0].model, used_ai), ("NN-CD87", False))

        # a model the AI finds goes to the catalogue straight away
        reply = json.dumps({"matches": [{"brand": "Philips", "model": "HD9252",
                                         "kind": "air_fryer", "best_for": ["air_fry"],
                                         "source_urls": ["https://philips.com"]}]})
        lookup = ApplianceLookup(self.friend.appliances, lambda _p: reply,
                                 catalogue=self.friend.sync)
        self.assertTrue(lookup.lookup("air_fryer", "Philips", "HD9252")[1])
        self.assertIn("air_fryer|philips|hd9252", self.supabase.appliances)

    def test_problems_are_explained_and_remembered(self):
        self.supabase.fail = urllib.error.URLError("timed out")
        with self.assertRaises(CatalogueError) as caught:
            self.mine.sync.sync()
        self.assertIn("restore it in the Supabase dashboard", str(caught.exception))
        self.assertIn("Couldn't reach Supabase", self.mine.sync.status()["last_error"])
        self.supabase.fail = urllib.error.HTTPError(URL, 401, "no", {}, io.BytesIO(b"{}"))
        with self.assertRaises(CatalogueError) as caught:
            self.mine.sync.sync()
        self.assertIn("SUPABASE_KEY", str(caught.exception))
        # a table the key may not read is not a key problem: say what Supabase said
        denied = b'{"code":"42501","message":"permission denied for table catalogue_prices"}'
        self.supabase.fail = urllib.error.HTTPError(URL, 401, "no", {}, io.BytesIO(denied))
        with self.assertRaises(CatalogueError) as caught:
            self.mine.sync.sync()
        self.assertIn("permission denied for table catalogue_prices", str(caught.exception))
        self.assertIn("latest Catalogue/supabase.sql", str(caught.exception))
        self.supabase.fail = None
        self.mine.sync.sync()
        self.assertIsNone(self.mine.sync.status()["last_error"])

    def test_keys_and_settings(self):
        self.assertIsNone(CatalogueSync.from_env("x", None, None, None, env={}))
        self.mine.sync.sync()
        headers = dict(self.supabase.requests[0].header_items())
        self.assertEqual(headers["Apikey"], "sb_publishable_test")
        self.assertNotIn("Authorization", headers)              # new keys aren't JWTs
        legacy = SupabaseClient(URL, "eyJhbGciOi.legacy", opener=self.supabase)
        legacy.select("catalogue_recipes", added_at="gt.0", limit="1")
        self.assertEqual(dict(self.supabase.requests[-1].header_items())["Authorization"],
                         "Bearer eyJhbGciOi.legacy")
        install = self.mine.state.install_id()
        self.assertEqual(self.mine.state.install_id(), install)        # kept


class ServerCatalogueTests(ServerTestCase):
    def test_status_and_sync_for_the_owner(self):
        self.assertEqual(self.client.get("/api/catalogue").json(), {"set_up": False})
        self.assertEqual(self.client.post("/api/catalogue/sync").status_code, 400)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        supabase = FakeSupabase()
        c = self.context
        c.catalogue = CatalogueSync(SupabaseClient(URL, "sb_publishable_test", opener=supabase),
                                    CatalogueState(str(Path(folder.name) / "state")),
                                    c.recipe_store, c.appliance_store, c.price_store)
        self.use_ai(self.ai)
        self.make_plan()                        # the AI's recipes go into the library
        done = self.client.post("/api/catalogue/sync").json()
        self.assertTrue(done["set_up"])
        self.assertTrue(done["summary"].startswith("Sent 4 recipes"))
        self.assertEqual(len(supabase.recipes), 4)
        self.assertIsNotNone(self.client.get("/api/catalogue").json()["last_sync"])


class DesktopCatalogueTests(ServerTestCase):
    def test_the_household_page_syncs_for_the_owner(self):
        from PySide6.QtCore import QEventLoop, QTimer
        from PySide6.QtWidgets import QApplication
        from GUI.pages.household_page import HouseholdPage
        app = QApplication.instance() or QApplication([])
        c = self.context
        page = HouseholdPage(c.account_store, c.recipe_store, c.profile_store)
        self.assertIn("Not set up", page.catalogue_status.text())
        self.assertTrue(page.catalogue_button.isHidden())

        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        sync = CatalogueSync(SupabaseClient(URL, "sb_publishable_test", opener=FakeSupabase()),
                             CatalogueState(str(Path(folder.name) / "state")),
                             c.recipe_store, c.appliance_store, c.price_store)
        page = HouseholdPage(c.account_store, c.recipe_store, c.profile_store, catalogue=sync)
        self.assertEqual(page.catalogue_status.text(), "Not synced yet.")
        page._sync_catalogue()
        loop = QEventLoop()
        page._sync_worker.finished.connect(loop.quit)
        QTimer.singleShot(5000, loop.quit)
        loop.exec()
        app.processEvents()
        self.assertTrue(page.catalogue_status.text().startswith("Sent 0 recipes"))
        self.assertTrue(page.catalogue_button.isEnabled())


if __name__ == "__main__":
    unittest.main()
