import builtins
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from IO.io_manager import IOManager
from Logic.allergy_rule import AllergyRule
from Meals.meal_plan_request import MealPlanRequest
from meal_plan_service import MealPlanService
from Profile.cooking_preferences import CookingPreferences
from Profile.profile_io import ProfileIO
from Profile.profile_store import ProfileStore
from Profile.user_profile import UserProfile


class UserProfileTests(unittest.TestCase):
    def test_allergies_are_tidied_and_validated(self):
        self.assertEqual(UserProfile.parse_allergies(" Peanuts, shellfish ;peanuts,  Tree  Nuts"),
                         ["peanuts", "shellfish", "tree_nuts"])   # known ones saved by key
        self.assertEqual(UserProfile.parse_allergies("prawns, kiwi"), ["crustaceans", "kiwi"])
        self.assertEqual(UserProfile.parse_allergies("none"), [])
        with self.assertRaises(ValueError):
            UserProfile.parse_allergies("peanuts, 123")
        with self.assertRaises(ValueError):
            UserProfile(["vegetarian", "vegan"])          # one main diet only

    def test_apply_to_replaces_diet_and_adds_allergies_but_keeps_the_rest(self):
        request = MealPlanRequest(30, 5, ["rice"], ["halal"], pantry_expiry_dates={"rice": "x"})
        applied = UserProfile(["vegetarian"], ["peanuts"]).apply_to(request)
        self.assertEqual(applied.dietary_requirements, ["vegetarian"])
        self.assertEqual(applied.allergies, ["peanuts"])
        self.assertEqual((applied.budget, applied.number_of_meals, applied.ingredients_at_home),
                         (30, 5, ["rice"]))
        self.assertEqual(applied.pantry_expiry_dates, {"rice": "x"})


class ProfileStoreTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.db_name = str(Path(self.folder.name) / "smart_grocer")

    def test_profile_is_saved_and_survives_a_restart(self):
        self.assertIsNone(ProfileStore(self.db_name).load())
        ProfileStore(self.db_name).save(UserProfile(["halal"], ["shellfish"]))
        ProfileStore(self.db_name).save(UserProfile(["halal", "vegan"], ["shellfish"]))
        self.assertEqual(ProfileStore(self.db_name).load(),
                         UserProfile(["vegan", "halal"], ["shellfish"]))

    def test_without_a_profile_requests_are_unchanged(self):
        request = MealPlanRequest(30, 5, [], ["halal"])
        self.assertIs(ProfileStore(self.db_name).apply_to(request), request)


class ProfileIOTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.store = ProfileStore(str(Path(self.folder.name) / "smart_grocer"))
        self.profile_io = ProfileIO(IOManager())

    def answer(self, *answers):
        with patch.object(builtins, "input", side_effect=list(answers)), \
                redirect_stdout(StringIO()):
            return self.profile_io.ensure_profile(self.store)

    def test_first_run_asks_once_and_saves(self):
        profile = self.answer("1, 4", "peanuts, prawns", "1, 4", "2", "1")
        self.assertEqual(profile, UserProfile(
            ["vegetarian", "halal"], ["peanuts", "crustaceans"], [],
            CookingPreferences(["stovetop", "rice_cooker"], 2, 1)))
        self.assertEqual(self.store.load(), profile)
        # second run: nothing is asked (input would raise StopIteration if it were)
        self.assertEqual(self.answer(), profile)

    def test_invalid_allergy_is_asked_again(self):
        self.assertEqual(self.answer("0", "nuts!!", "nuts", "0", "3", "3").allergies,
                         ["tree_nuts"])

    def test_invalid_cooking_answers_are_asked_again(self):
        profile = self.answer("0", "none", "9", "abc", "0", "5", "0", "0", "2")
        self.assertEqual(profile.cooking, CookingPreferences([], 0, 2))


class FakeAIManager:
    def __init__(self, meals):
        self.meals = meals
        self.received = None

    def generate_meal_plan(self, user_information):
        self.received = user_information
        return {"meals": self.meals}

    def close(self):
        pass


class MealPlanServiceProfileTests(unittest.TestCase):
    def test_every_plan_uses_the_saved_diet_and_allergies(self):
        from app_context import build_logic_manager

        def meal(name, ingredient, product):
            return {"name": name, "ingredients": [
                {"name": ingredient, "product": product, "estimated_price_sgd": 3.0}]}

        with tempfile.TemporaryDirectory() as folder:
            store = ProfileStore(str(Path(folder) / "smart_grocer"))
            store.save(UserProfile([], ["peanuts"]))
            ai = FakeAIManager([meal("Satay Rice", "satay sauce", "Ayam Satay Sauce"),
                                meal("Tomato Egg", "eggs", "Pasar Eggs")])
            service = MealPlanService(ai, build_logic_manager(), data_manager=None,
                                      profile_store=store)
            plan = service.generate_plan(MealPlanRequest(30, 1, [], []), persist=False)

        # sent to the AI with the foods that contain it
        self.assertEqual(len(ai.received["allergies"]), 1)
        self.assertTrue(ai.received["allergies"][0].startswith("Peanuts: peanuts"))
        self.assertIn("satay sauce", ai.received["allergies"][0])
        self.assertEqual([m.name for m in plan.meals], ["Tomato Egg"])   # and filtered
        self.assertEqual(plan.request.allergies, ["peanuts"])     # kept for meal swaps


class AllergyRuleTests(unittest.TestCase):
    def setUp(self):
        self.rule = AllergyRule()

    def meals_left(self, allergies, *ingredients):
        meals = [{"name": f"Meal {number}", "ingredients": [ingredient]}
                 for number, ingredient in enumerate(ingredients, start=1)]
        request = MealPlanRequest(30, 5, [], [], allergies=allergies)
        return [meal["ingredients"][0]["name"] for meal in self.rule.apply(meals, request)]

    @staticmethod
    def item(name, product=""):
        return {"name": name, "product": product, "estimated_price_sgd": 2.0}

    def test_common_allergies_remove_hidden_ingredients(self):
        self.assertEqual(self.meals_left(["peanuts"], self.item("satay sauce"),
                                         self.item("rice")), ["rice"])
        self.assertEqual(self.meals_left(["shellfish"], self.item("dried shrimp"),
                                         self.item("oyster sauce"), self.item("chicken")),
                         ["chicken"])
        self.assertEqual(self.meals_left(["gluten"], self.item("soy sauce"),
                                         self.item("rice noodles"), self.item("bread")),
                         ["rice noodles"])

    def test_product_name_is_checked_too(self):
        self.assertEqual(self.meals_left(["peanut"], self.item("spread", "Skippy Peanut Butter"),
                                         self.item("jam")), ["jam"])

    def test_safe_lookalike_words_are_kept(self):
        self.assertEqual(self.meals_left(["eggs"], self.item("eggplant"), self.item("eggs")),
                         ["eggplant"])
        self.assertEqual(self.meals_left(["dairy"], self.item("coconut milk", "Kara Coconut Milk"),
                                         self.item("cheddar cheese")), ["coconut milk"])
        self.assertEqual(self.meals_left(["tree nuts"], self.item("coconut"),
                                         self.item("nutmeg"), self.item("cashews")),
                         ["coconut", "nutmeg"])

    def test_unlisted_allergy_matches_its_own_name(self):
        self.assertEqual(self.meals_left(["kiwi"], self.item("kiwis"), self.item("apple")),
                         ["apple"])

    def test_no_allergies_keeps_every_meal(self):
        self.assertEqual(self.meals_left([], self.item("peanuts")), ["peanuts"])


if __name__ == "__main__":
    unittest.main()
