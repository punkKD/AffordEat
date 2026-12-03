import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from AI.ai_provider_error import AIProviderError
from Kitchen import features
from Kitchen.appliance import Appliance
from Kitchen.appliance_lookup import ApplianceLookup, ApplianceNotFoundError
from Kitchen.appliance_store import ApplianceStore
from Logic.appliance_rule import ApplianceRule
from Meals.meal_plan_request import MealPlanRequest
from Profile.cooking_preferences import CookingPreferences

CONVECTION = {"found": True, "name": "Panasonic NN-CD87 Convection Microwave",
              "kind": "microwave", "best_for": ["microwave", "bake", "grill"],
              "can_do": ["defrost", "bake", "roast", "teleport"],
              "capacity_litres": "34", "power_watts": 1000,
              "source_urls": ["https://example.com/nn-cd87", "not a url"]}


def bake_recipe():
    return {"name": "Baked Salmon", "ingredients": [], "equipment": ["oven", "baking tray"]}


class FeatureTest(unittest.TestCase):
    def test_clean_keeps_known_features_in_order(self):
        self.assertEqual(features.clean(["Stir-fry", "bake", "fly", "bake"]),
                         ["stir_fry", "bake"])
        self.assertEqual(features.categories(["bake", "toast", "steam"]), {"oven", "steamer"})

    def test_appliance_lists_each_feature_in_its_best_tier(self):
        appliance = Appliance("microwave", best_for=["bake"], can_do=["bake", "defrost"])
        self.assertEqual(appliance.can_do, ["defrost"])
        self.assertEqual(appliance.categories(), {"microwave", "oven"})
        self.assertEqual(Appliance("other", name="Bread maker").categories(), set())
        with self.assertRaises(ValueError):
            Appliance("spaceship")

    def test_generic_and_describe(self):
        rice = Appliance.generic("rice_cooker")
        self.assertEqual(rice.display_name, "Rice cooker")
        self.assertIn("cook_rice", rice.best_for)
        text = Appliance("microwave", "Panasonic", "NN-CD87", capacity_litres=34,
                         best_for=["microwave", "bake"]).describe()
        self.assertEqual(text, "Panasonic NN-CD87 (microwave, 34 L): best for bake, microwave")


class StoreTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.store = ApplianceStore(os.path.join(self.folder.name, "test.db"))

    def tearDown(self):
        self.folder.cleanup()

    def test_add_list_remove(self):
        bread = self.store.add(Appliance("other", name="Bread maker", source="manual"))
        self.store.add(Appliance("oven", "Tefal", "OF-1", best_for=["bake"], source="web"))
        self.assertEqual([a.display_name for a in self.store.list()],
                         ["Bread maker", "Tefal OF-1"])
        self.assertTrue(self.store.remove(bread))
        self.assertFalse(self.store.remove(bread))
        self.assertEqual(len(self.store.list()), 1)
        self.assertEqual(self.store.list(household_id=2), [])   # another household's kitchen

    def test_user_edits_are_kept_for_them_only(self):
        found = Appliance(**{**Appliance("microwave", "Panasonic", "NN-CD87",
                                         best_for=["microwave", "bake"], source="web")
                            .to_dict()})
        model_id = self.store.save_model(found)
        cached = self.store.find_model("panasonic", "nn-cd87")
        self.assertEqual(cached.id, model_id)
        self.store.add(cached.with_features(["microwave"], ["defrost"]))
        mine = self.store.list()[0]
        self.assertEqual((mine.best_for, mine.can_do), (["microwave"], ["defrost"]))
        # the catalogue still has what was found online
        self.assertEqual(self.store.find_model("Panasonic", "NN-CD87").best_for,
                         ["bake", "microwave"])

    def test_only_looked_up_models_are_cached(self):
        self.store.add(Appliance("oven", "Tefal", "OF-1", best_for=["bake"], source="manual"))
        self.assertIsNone(self.store.find_model("Tefal", "OF-1"))

    def test_apply_to_widens_the_users_appliances(self):
        self.store.add(Appliance("microwave", "Panasonic", "NN-CD87",
                                 best_for=["microwave", "bake"], source="web"))
        request = MealPlanRequest(30, 5, [], [], cooking_preferences=CookingPreferences(
            ["stovetop", "microwave"]))
        cooking = self.store.apply_to(request).cooking_preferences
        self.assertIn("oven", cooking.appliances)
        self.assertIn("Panasonic NN-CD87", cooking.to_prompt()["kitchen"][0])
        # a convection microwave counts as an oven, so baking recipes are allowed
        kept = ApplianceRule().apply([bake_recipe()], self.store.apply_to(request))
        self.assertEqual(len(kept), 1)
        self.assertEqual(ApplianceRule().apply([bake_recipe()], request), [])

    def test_apply_to_keeps_any_appliance_when_none_picked(self):
        self.store.add(Appliance("microwave", best_for=["microwave"], source="manual"))
        cooking = self.store.apply_to(MealPlanRequest(30, 5, [], [])).cooking_preferences
        self.assertEqual(cooking.appliances, [])   # still "any"
        self.assertEqual(len(cooking.to_prompt()["kitchen"]), 1)
        empty = MealPlanRequest(30, 5, [], [])
        self.assertIs(ApplianceStore(os.path.join(self.folder.name, "b.db")).apply_to(empty),
                      empty)


class LookupTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.store = ApplianceStore(os.path.join(self.folder.name, "test.db"))
        self.calls = []

    def tearDown(self):
        self.folder.cleanup()

    def ask(self, prompt):
        self.calls.append(prompt)
        return "```json\n" + json.dumps(CONVECTION) + "\n```"

    def test_a_model_is_looked_up_once(self):
        lookup = ApplianceLookup(self.store, self.ask)
        (found,), used_ai = lookup.lookup("microwave", "Panasonic", "NN-CD87")
        self.assertTrue(used_ai)
        self.assertIn("NN-CD87", self.calls[0])
        self.assertEqual(found.best_for, ["bake", "grill", "microwave"])
        self.assertEqual(found.can_do, ["roast", "defrost"])         # "teleport" dropped
        self.assertEqual((found.capacity_litres, found.power_watts), (34.0, 1000))
        self.assertEqual(found.source_urls, ["https://example.com/nn-cd87"])
        self.assertTrue(found.verified)
        (again,), used_ai = lookup.lookup("microwave", " panasonic ", "nn-cd87")
        self.assertFalse(used_ai)
        self.assertEqual(len(self.calls), 1)                         # no second AI call
        self.assertEqual(again.id, found.id)

    def test_model_spelling_variants_reuse_one_lookup(self):
        lookup = ApplianceLookup(self.store, self.ask)
        (found,), used_ai = lookup.lookup("microwave", "Panasonic", "NN-CD87")
        self.assertTrue(used_ai)
        for brand, model in (("Panasonic", "NNCD87"), ("panasonic", "nn cd87"),
                             ("PANASONIC", "NN.CD-87")):
            with self.subTest(model=model):
                (again,), used_ai = lookup.lookup("microwave", brand, model)
                self.assertFalse(used_ai)
                self.assertEqual(again.id, found.id)
        self.assertEqual(len(self.calls), 1)
        self.assertIsNone(self.store.find_model("Panasonic", "NN-CD88"))
        self.assertIsNone(self.store.find_model("Panasonic", "--"))

    def test_no_model_needs_no_lookup(self):
        (appliance,), used_ai = ApplianceLookup(self.store, self.ask).lookup("oven")
        self.assertEqual((appliance.display_name, used_ai), ("Oven", False))
        self.assertEqual(self.calls, [])

    def test_answers_without_web_pages_are_not_verified(self):
        reply = json.dumps({**CONVECTION, "source_urls": []})
        self.assertEqual(ApplianceLookup.parse(reply, "microwave", "P", "X")[0].source, "ai")

    def test_not_found_and_bad_answers(self):
        with self.assertRaises(ApplianceNotFoundError):
            ApplianceLookup.parse('{"found": false}', "oven", "A", "B")
        with self.assertRaises(ApplianceNotFoundError):
            ApplianceLookup.parse('{"matches": []}', "oven", "A", "B")
        with self.assertRaises(ApplianceNotFoundError):
            ApplianceLookup.parse('{"found": true, "best_for": ["fly"]}', "oven", "A", "B")
        with self.assertRaises(RuntimeError):
            ApplianceLookup.parse("sorry", "oven", "A", "B")

    def test_failures_are_not_cached(self):
        def broken(_prompt):
            raise AIProviderError("all providers failed")
        with self.assertRaises(RuntimeError):
            ApplianceLookup(self.store, broken).lookup("oven", "A", "B")
        self.assertIsNone(self.store.find_model("A", "B"))
        lookup = ApplianceLookup(self.store)
        self.assertFalse(lookup.available)
        with self.assertRaises(RuntimeError):
            lookup.lookup("oven", "A", "B")


SERIES = {"matches": [
    {"brand": "Philips", "model": "HD9252", "name": "Philips HD9252 Air Fryer",
     "kind": "air_fryer", "best_for": ["air_fry"], "can_do": ["bake", "roast"],
     "source_urls": ["https://example.com/hd9252"]},
    {"brand": "Philips", "model": "HD9255", "name": "Philips HD9255 Air Fryer with grill",
     "kind": "air_fryer", "best_for": ["air_fry", "grill"], "can_do": ["bake"],
     "source_urls": ["https://example.com/hd9255"]},
    {"brand": "Philips", "model": "HD9255", "best_for": ["air_fry"]},     # repeated
    {"brand": "Philips", "model": "HD9999", "best_for": ["fly"]},          # says nothing
]}


class SeveralMatchesTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.store = ApplianceStore(os.path.join(self.folder.name, "test.db"))
        self.calls = []
        self.lookup = ApplianceLookup(self.store, self.ask)

    def tearDown(self):
        self.folder.cleanup()

    def ask(self, prompt):
        self.calls.append(prompt)
        return json.dumps(SERIES)

    def test_every_match_is_saved_but_none_joins_the_kitchen(self):
        found, used_ai = self.lookup.lookup("air_fryer", "Philips", "HD925")
        self.assertTrue(used_ai)
        self.assertEqual([a.model for a in found], ["HD9252", "HD9255"])
        self.assertTrue(all(a.id for a in found))
        self.assertEqual(self.store.list(), [])            # nothing is theirs yet
        self.store.add(found[1])                           # "This is mine"
        self.assertEqual([a.model for a in self.store.list()], ["HD9255"])

    def test_the_series_is_offered_from_the_catalogue_next_time(self):
        self.lookup.lookup("air_fryer", "Philips", "HD925")
        found, used_ai = self.lookup.lookup("air_fryer", "philips", "hd-925")
        self.assertFalse(used_ai)
        self.assertEqual(len(found), 2)
        (exact,), _ = self.lookup.lookup("air_fryer", "Philips", "HD 9255")
        self.assertEqual(exact.model, "HD9255")             # exact match only
        self.assertEqual(len(self.calls), 1)
        # "not in this list": one more search online
        self.lookup.lookup("air_fryer", "Philips", "HD925", online=True)
        self.assertEqual(len(self.calls), 2)

    def test_short_parts_and_other_brands_do_not_match(self):
        self.lookup.lookup("air_fryer", "Philips", "HD925")
        self.assertEqual(self.store.find_models("Philips", "HD"), [])
        self.assertEqual(self.store.find_models("Tefal", "HD9255"), [])
        self.assertEqual(len(self.store.find_models("", "HD9255")), 1)   # brand left blank

    def test_brands_and_models_for_the_drop_downs(self):
        self.lookup.lookup("air_fryer", "Philips", "HD925")
        self.store.add(Appliance("oven", "Tefal", "OF-1", best_for=["bake"], source="manual"))
        self.assertEqual(self.store.brands(), ["Philips"])                # looked up only
        self.assertEqual(self.store.models("philips"), ["HD9252", "HD9255"])
        self.assertEqual(self.store.models("Tefal"), [])


if __name__ == "__main__":
    unittest.main()
