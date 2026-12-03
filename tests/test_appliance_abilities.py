import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from Kitchen import features
from Kitchen.appliance import Appliance
from Kitchen.appliance_store import ApplianceStore
from Logic.appliance_rule import ApplianceRule
from Meals.meal_plan_request import MealPlanRequest
from Profile.cooking_preferences import CookingPreferences


def recipe(*equipment):
    return {"name": "Test", "ingredients": [], "equipment": list(equipment)}


def request(cooking):
    return MealPlanRequest(30, 5, [], [], cooking_preferences=cooking)


class AbilityTests(unittest.TestCase):
    def test_what_can_be_added(self):
        self.assertIn("bake", features.extra_choices("air_fryer"))
        self.assertNotIn("air_fry", features.extra_choices("air_fryer"))  # it does that anyway
        self.assertNotIn("toast", features.extra_choices("air_fryer"))    # covers nothing
        self.assertEqual(features.usually_can("air_fryer"), ["bake", "roast"])

    def test_an_air_fryer_that_bakes_counts_as_an_oven(self):
        plain = CookingPreferences(["air_fryer"])
        baking = CookingPreferences(["air_fryer"], abilities={"air_fryer": ["bake", "steam"]})
        rule = ApplianceRule()
        self.assertEqual(rule.apply([recipe("oven")], request(plain)), [])
        self.assertEqual(len(rule.apply([recipe("oven")], request(baking))), 1)
        self.assertEqual(len(rule.apply([recipe("electric steamer")], request(baking))), 1)
        self.assertEqual(rule.apply([recipe("rice cooker")], request(baking)), [])
        self.assertEqual(baking.covered_appliances(), {"air_fryer", "oven", "steamer"})
        self.assertEqual(rule.reason_for([recipe("rice cooker")], request(baking)),
                         "need a Rice cooker, which My Kitchen doesn't list")

    def test_only_ticked_appliances_count_but_their_abilities_are_kept(self):
        cooking = CookingPreferences(["stovetop"], abilities={"air_fryer": ["bake"]})
        self.assertEqual(cooking.covered_appliances(), {"stovetop"})
        self.assertEqual(cooking.abilities, {"air_fryer": ["bake"]})
        self.assertEqual(cooking.describe_abilities(), [])
        again = cooking.with_changes(appliances=["stovetop", "air_fryer"])
        self.assertIn("oven", again.covered_appliances())
        self.assertEqual(again.describe_abilities(), ["Air fryer: can also bake"])
        self.assertEqual(again.to_prompt()["appliance_abilities"], ["Air fryer: can also bake"])

    def test_saved_and_loaded_with_the_profile(self):
        cooking = CookingPreferences(["air_fryer"], abilities={
            "air_fryer": ["roast", "bake", "air_fry", "teleport"]})
        self.assertEqual(cooking.abilities, {"air_fryer": ["bake", "roast"]})
        self.assertEqual(CookingPreferences.from_dict(cooking.to_dict()), cooking)
        self.assertEqual(CookingPreferences.from_dict({"appliances": ["oven"]}).abilities, {})
        with self.assertRaises(ValueError):
            CookingPreferences(abilities={"toaster": ["bake"]})


class ModelAbilityTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.store = ApplianceStore(os.path.join(folder.name, "a"))

    def test_edit_a_models_abilities_after_adding_it(self):
        model_id = self.store.add(Appliance("microwave", "Sharp", "R-1", best_for=["microwave"],
                                            can_do=["defrost"], source="web"))
        edited = self.store.update_features(model_id, ["microwave"], ["defrost", "bake"])
        self.assertEqual(edited.can_do, ["bake", "defrost"])
        mine = self.store.list()[0]
        self.assertIn("oven", mine.categories())
        self.assertEqual(self.store.find_model("Sharp", "R-1").can_do, ["defrost"])  # catalogue
        # the edit now covers an oven in meal plans
        cooking = self.store.apply_to(request(CookingPreferences(["stovetop"])))
        self.assertEqual(len(ApplianceRule().apply([recipe("oven")], cooking)), 1)
        # back to the catalogue's features: no edit kept
        self.store.update_features(model_id, ["microwave"], ["defrost"])
        self.assertEqual(self.store.list()[0].can_do, ["defrost"])
        with self.assertRaises(LookupError):
            self.store.update_features(999, [], [])


class PhoneAndDesktopTests(unittest.TestCase):
    def test_the_phone_routes(self):
        from tests.test_server import ServerTestCase
        case = ServerTestCase()
        case.setUp()
        try:
            client = case.client
            client.put("/api/kitchen/cooking", json={"appliances": ["air_fryer"]})
            fryer = next(a for a in client.get("/api/kitchen").json()["appliances"]
                         if a["key"] == "air_fryer")
            self.assertEqual(fryer["usually"], ["bake", "roast"])
            self.assertIn({"key": "steam", "label": "Steam"}, fryer["choices"])
            kitchen = client.put("/api/kitchen/abilities", json={
                "appliance": "air_fryer", "features": ["steam", "bake"]}).json()
            fryer = next(a for a in kitchen["appliances"] if a["key"] == "air_fryer")
            self.assertEqual((fryer["abilities"], fryer["ability_labels"]),
                             (["bake", "steam"], ["Bake", "Steam"]))
            self.assertIn("oven", case.context.profile_store.load().cooking.covered_appliances())
            self.assertEqual(client.put("/api/kitchen/abilities", json={
                "appliance": "toaster", "features": []}).status_code, 400)

            model_id = case.context.appliance_store.add(Appliance(
                "microwave", "Sharp", "R-1", best_for=["microwave"], source="web"))
            kitchen = client.put(f"/api/kitchen/appliances/{model_id}/features",
                                 json={"can_do": ["grill"]}).json()
            self.assertEqual(kitchen["models"][0]["can_do"], ["Grill / broil"])
            self.assertNotIn("microwave", [c["key"] for c in kitchen["models"][0]["choices"]])
            self.assertEqual(client.put("/api/kitchen/appliances/999/features",
                                        json={"can_do": []}).status_code, 404)
        finally:
            case.doCleanups()

    def test_the_desktop_page_lists_ticked_appliances(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication, QLabel
        from GUI.pages.kitchen_page import KitchenPage
        from Profile.profile_store import ProfileStore
        from Profile.user_profile import UserProfile
        QApplication.instance() or QApplication([])
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        db = os.path.join(folder.name, "k")
        profiles = ProfileStore(db)
        profiles.save(UserProfile().with_cooking(CookingPreferences(
            ["stovetop", "air_fryer"], abilities={"air_fryer": ["bake"]})))
        page = KitchenPage(profiles, ApplianceStore(db))
        texts = [page.abilities_list.itemAt(i).widget().findChild(QLabel).text()
                 for i in range(page.abilities_list.count())]
        self.assertEqual(len(texts), 2)
        self.assertIn("just what it usually does", texts[0])
        self.assertIn("also bake", texts[1])


if __name__ == "__main__":
    unittest.main()
