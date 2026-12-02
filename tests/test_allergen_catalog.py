import json
import os
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from Logic.allergy_rule import AllergyRule
from Meals.meal_plan_request import MealPlanRequest
from Profile import allergen_catalog
from Profile.custom_restriction import CustomRestriction
from Profile.profile_store import ProfileStore
from Profile.user_profile import UserProfile


class AllergenCatalogTests(unittest.TestCase):
    def test_search_finds_an_allergy_by_any_food_in_it(self):
        self.assertEqual(allergen_catalog.search("lobster")[0].key, "crustaceans")
        self.assertEqual(allergen_catalog.search("pra")[0].key, "crustaceans")
        self.assertEqual(allergen_catalog.search("lactose")[0].key, "milk")
        self.assertEqual(allergen_catalog.search("kaya")[0].key, "eggs")
        self.assertEqual(allergen_catalog.search("kiwi"), [])
        self.assertEqual(allergen_catalog.search(""), [])

    def test_short_text_does_not_match_hidden_sources(self):
        # "praline" is a hidden source of tree nuts, but "pra" means prawns
        self.assertNotIn("tree_nuts", [a.key for a in allergen_catalog.search("pra")])
        self.assertIn("tree_nuts", [a.key for a in allergen_catalog.search("praline")])

    def test_resolve_maps_what_people_type_to_entries(self):
        self.assertEqual([a.key for a in allergen_catalog.resolve("Prawns")], ["crustaceans"])
        self.assertEqual([a.key for a in allergen_catalog.resolve("tree_nuts")], ["tree_nuts"])
        self.assertEqual([a.key for a in allergen_catalog.resolve("shellfish")],
                         ["crustaceans", "molluscs"])
        self.assertEqual(allergen_catalog.resolve("kiwi"), [])

    def test_every_entry_is_complete(self):
        keys = [allergen.key for allergen in allergen_catalog.ALLERGENS]
        self.assertEqual(len(keys), len(set(keys)))
        for allergen in allergen_catalog.ALLERGENS:
            with self.subTest(allergen.key):
                self.assertTrue(allergen.summary.endswith("."))
                self.assertTrue(allergen.examples and allergen.avoid_words)
        for key in allergen_catalog.COMMON_KEYS:
            self.assertIsNotNone(allergen_catalog.get(key))


class CustomRestrictionTests(unittest.TestCase):
    def test_foods_are_tidied_and_validated(self):
        restriction = CustomRestriction("No beef", "Beef, steak ,beef, minced  beef", "diet")
        self.assertEqual(restriction.avoid, ["beef", "steak", "minced beef"])
        self.assertEqual(restriction.kind_label, "Dietary restriction")
        for bad in (("", "beef"), ("No beef", ""), ("No beef", "beef!"), ("X", "y", "other")):
            with self.subTest(bad), self.assertRaises(ValueError):
                CustomRestriction(*bad)

    def test_profile_rejects_two_restrictions_with_the_same_name(self):
        with self.assertRaises(ValueError):
            UserProfile(custom_restrictions=[CustomRestriction("No beef", "beef"),
                                             CustomRestriction("no beef", "steak")])


class AllergyRuleCustomTests(unittest.TestCase):
    @staticmethod
    def meal(name, ingredient):
        return {"name": name, "ingredients": [
            {"name": ingredient, "product": "", "estimated_price_sgd": 2.0}]}

    def test_custom_restrictions_remove_meals(self):
        request = MealPlanRequest(30, 3, [], [], custom_restrictions=[
            CustomRestriction("No beef", "beef, oxtail", "diet")])
        meals = [self.meal("Beef Rendang", "beef"), self.meal("Oxtail Soup", "oxtails"),
                 self.meal("Chicken Rice", "chicken")]
        self.assertEqual([m["name"] for m in AllergyRule().apply(meals, request)],
                         ["Chicken Rice"])

    def test_hidden_local_sources_are_caught(self):
        request = MealPlanRequest(30, 3, [], [], allergies=["crustaceans", "eggs"])
        meals = [self.meal("Sambal Kangkong", "belacan"), self.meal("Kaya Toast", "kaya"),
                 self.meal("Plain Rice", "rice")]
        self.assertEqual([m["name"] for m in AllergyRule().apply(meals, request)],
                         ["Plain Rice"])

    def test_matching_foods_flags_pantry_items(self):
        pantry = ["hae bee", "rice", "satay sauce", "coconut milk"]
        self.assertEqual(AllergyRule.matching_foods("crustaceans", pantry), ["hae bee"])
        self.assertEqual(AllergyRule.matching_foods("milk", pantry), [])
        self.assertEqual(AllergyRule.matching_foods(
            None, pantry, [CustomRestriction("No rice", "rice", "diet")]), ["rice"])


class ProfileStoreUpgradeTests(unittest.TestCase):
    def test_old_database_gets_the_new_column_and_keeps_its_profile(self):
        with tempfile.TemporaryDirectory() as folder:
            db_name = str(Path(folder) / "smart_grocer")
            connection = sqlite3.connect(f"{db_name}.db")
            connection.execute("""CREATE TABLE user_profile (
                id INTEGER PRIMARY KEY CHECK (id = 1), dietary_requirements TEXT NOT NULL,
                allergies TEXT NOT NULL, updated_at TEXT NOT NULL)""")
            connection.execute("INSERT INTO user_profile VALUES (1, ?, ?, '2026-12-01')",
                               (json.dumps(["halal"]), json.dumps(["peanuts"])))
            connection.commit()
            connection.close()

            store = ProfileStore(db_name)
            self.assertEqual(store.load(), UserProfile(["halal"], ["peanuts"]))
            store.save(store.load().with_custom_restrictions(
                [CustomRestriction("Kiwi allergy", "kiwi")]))
            self.assertEqual(ProfileStore(db_name).load().custom_restrictions[0].avoid, ["kiwi"])


if __name__ == "__main__":
    unittest.main()
