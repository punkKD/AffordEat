import json
import os
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app_context import build_logic_manager
from Logic.appliance_rule import ApplianceRule
from Logic.difficulty_rule import DifficultyRule
from Logic.spice_rule import SpiceRule
from meal_plan_service import MealPlanService
from Meals import cooking_difficulty, recipe_levels
from Meals.ingredient import Ingredient
from Meals.meal import Meal
from Meals.meal_plan_request import MealPlanRequest
from Profile.cooking_preferences import CookingPreferences, appliances_needed, missing_equipment
from Profile.profile_store import ProfileStore
from Profile.user_profile import UserProfile
from Recipes.recipe_store import RecipeStore

ICON_DIR = Path(__file__).resolve().parent.parent / "GUI" / "assets" / "icons"


def recipe(name="Garlic Chicken Stir-Fry", ingredients=("chicken breast", "rice"), **fields):
    data = {"name": name, "ingredients": [
        {"name": item, "product": f"{item} pack", "estimated_price_sgd": 3.0,
         "quantity": 150, "unit": "g"} for item in ingredients]}
    data.update({"total_minutes": 25, "steps": ["Cook rice.", "Stir-fry chicken."],
                 "equipment": ["wok", "rice cooker"], "techniques": ["stir-fry"],
                 "difficulty": 1, "spice_level": 0})
    data.update(fields)
    return data


class CookingDifficultyTests(unittest.TestCase):
    def test_the_hardest_technique_decides_not_the_number_of_steps(self):
        self.assertEqual(cooking_difficulty.rate(["boil", "stir-fry", "steam"], ["rice"])[0], 1)
        self.assertEqual(cooking_difficulty.rate(["boil", "pan-fry"], ["rice"])[0], 2)
        level, reasons = cooking_difficulty.rate(["boil", "deep-fry"], ["rice"])
        self.assertEqual(level, 3)
        self.assertIn("Deep-frying", reasons[0])

    def test_ingredients_count_too(self):
        self.assertEqual(cooking_difficulty.rate(["steam"], ["whole fish", "ginger"])[0], 3)
        self.assertEqual(cooking_difficulty.rate(["stir-fry"], ["sotong"])[0], 3)
        self.assertEqual(cooking_difficulty.rate(["boil"], ["clams"])[0], 2)
        # easy lookalikes don't count as the hard ingredient
        self.assertEqual(cooking_difficulty.rate(["boil"], ["crab stick", "fish balls"])[0], 1)

    def test_steps_are_read_and_the_ai_rating_is_a_floor(self):
        self.assertEqual(cooking_difficulty.rate([], ["eggs"], ["Deep fry the tofu."])[0], 3)
        level, reasons = cooking_difficulty.rate([], ["eggs"], ai_level=2)
        self.assertEqual(level, 2)
        self.assertTrue(reasons)


class RecipeLevelTests(unittest.TestCase):
    def test_time_steps_and_equipment_levels(self):
        for minutes, level in ((10, 1), (30, 1), (31, 2), (60, 2), (61, 3)):
            self.assertEqual(recipe_levels.time_badge(minutes).level, level)
        for count, level in ((1, 1), (5, 1), (6, 2), (10, 2), (11, 3)):
            self.assertEqual(recipe_levels.steps_badge(["x"] * count).level, level)
        for count, level in ((1, 1), (2, 2), (3, 3), (5, 3)):
            self.assertEqual(recipe_levels.equipment_badge(["pot"] * count).level, level)
        self.assertEqual(recipe_levels.time_badge(75).label, "1 h 15 min")
        self.assertEqual(recipe_levels.time_badge(120).label, "2 h")

    def test_spice_and_prep_badges_only_when_needed(self):
        self.assertIsNone(recipe_levels.spice_badge(0))
        self.assertEqual(recipe_levels.spice_badge(3).icon_name, "spice_3")
        self.assertIsNone(recipe_levels.prep_badge(120))
        self.assertEqual(recipe_levels.prep_badge(180).label, "Prep 3 h ahead")
        self.assertEqual(recipe_levels.prep_badge(720).label, "Prep overnight")

    def test_every_badge_has_an_icon(self):
        names = ["prep", "agar_agar"] + [f"{kind}_{level}" for kind in
                            ("time", "steps", "equipment", "spice", "difficulty")
                            for level in (1, 2, 3)]
        for name in names:
            with self.subTest(name):
                self.assertTrue((ICON_DIR / f"{name}.svg").is_file())

    def test_badges_for_a_meal(self):
        meal = Meal.from_dict(recipe(spice_level=2, advance_prep_minutes=600))
        kinds = [badge.kind for badge in recipe_levels.badges_for(meal)]
        self.assertEqual(kinds, ["time", "steps", "equipment", "spice", "difficulty", "prep",
                                 "nutrition"])
        self.assertEqual([badge.label for badge in recipe_levels.badges_for(meal)][3:5],
                         ["Medium", "Easy"])


class MealRecipeTests(unittest.TestCase):
    def test_old_saved_meals_still_load_without_a_recipe(self):
        meal = Meal.from_dict({"name": "Egg Rice", "ingredients": [
            {"name": "eggs", "product": "Pasar Eggs", "estimated_price_sgd": 2.5}]})
        self.assertFalse(meal.has_recipe)
        self.assertEqual(recipe_levels.badges_for(meal), [])
        self.assertEqual(meal.to_dict(), {"name": "Egg Rice", "ingredients": [
            {"name": "eggs", "product": "Pasar Eggs", "estimated_price_sgd": 2.5,
             "already_at_home": False}]})

    def test_messy_ai_values_are_tidied(self):
        meal = Meal.from_dict(recipe(total_minutes="25 min", spice_level=9, difficulty="two",
                                     servings=0, steps=["Boil.", " ", 3], equipment="wok"))
        self.assertEqual((meal.total_minutes, meal.spice_level, meal.difficulty, meal.servings),
                         (25, 3, None, 1))
        self.assertEqual(meal.steps, ["Boil.", "3"])
        self.assertEqual(meal.equipment, [])

    def test_recipe_round_trips(self):
        meal = Meal.from_dict(recipe())
        again = Meal.from_dict(json.loads(json.dumps(meal.to_dict())))
        self.assertEqual(again.to_dict(), meal.to_dict())
        self.assertEqual(again.ingredients[0].amount_text(), "150 g")

    def test_agar_agar_ingredients_get_a_badge(self):
        data = recipe()
        data["ingredients"][0]["agar_agar"] = "true"
        meal = Meal.from_dict(data)
        self.assertEqual(meal.agar_agar_ingredients(), ["chicken breast"])
        agar = next(b for b in recipe_levels.badges_for(meal) if b.kind == "agar_agar")
        self.assertEqual(agar.icon_name, "agar_agar")
        self.assertIn("chicken breast", agar.detail)
        self.assertEqual(agar.label, "Agar-agar")
        self.assertTrue(Meal.from_dict(meal.to_dict()).ingredients[0].agar_agar)
        # nothing to eyeball: no badge, and the flag isn't saved
        plain = Meal.from_dict(recipe())
        self.assertNotIn("agar_agar", [b.kind for b in recipe_levels.badges_for(plain)])
        self.assertNotIn("agar_agar", plain.to_dict()["ingredients"][0])

    def test_ingredient_amount_text(self):
        self.assertEqual(Ingredient("eggs", "", 2.0, quantity=2.0).amount_text(), "2 pcs")
        self.assertEqual(Ingredient("carrot", "", 1.0, quantity=0.5).amount_text(), "½ pc")
        self.assertEqual(Ingredient("oil", "", 2.0, quantity=1.5, unit="tbsp").amount_text(),
                         "1½ tbsp")
        self.assertEqual(Ingredient("salt", "", 1.0).amount_text(), "")


class CookingPreferenceRuleTests(unittest.TestCase):
    @staticmethod
    def request(appliances=(), spice=3, skill=3):
        return MealPlanRequest(30, 5, [], [], cooking_preferences=CookingPreferences(
            list(appliances), spice, skill))

    def test_equipment_maps_to_appliances(self):
        self.assertEqual(appliances_needed("Wok"), {"stovetop"})
        self.assertEqual(appliances_needed("instant pot"), {"slow_cooker"})
        self.assertEqual(appliances_needed("roasting pan"), {"oven"})
        self.assertEqual(appliances_needed("chopping board"), set())
        # a steaming rack in a wok works without a steamer
        self.assertEqual(missing_equipment(["steamer", "oven"], ["stovetop"]), ["oven"])
        self.assertEqual(missing_equipment(["oven"], []), [])

    def test_appliance_rule(self):
        meals = [recipe("Stir-Fry"), recipe("Bake", equipment=["oven", "baking tray"])]
        kept = ApplianceRule().apply(meals, self.request(["stovetop", "rice_cooker"]))
        self.assertEqual([m["name"] for m in kept], ["Stir-Fry"])
        self.assertEqual(len(ApplianceRule().apply(meals, self.request())), 2)   # not set
        self.assertEqual(len(ApplianceRule().apply(meals, MealPlanRequest(30, 5, [], []))), 2)

    def test_cookware_is_its_own_list_with_stand_ins(self):
        from Profile.cooking_preferences import cookware_needed
        self.assertEqual(cookware_needed("Wok"), {"wok"})
        self.assertEqual(cookware_needed("roasting pan"), {"baking_tray"})
        self.assertEqual(cookware_needed("instant pot"), set())      # comes with it
        self.assertEqual(cookware_needed("clay pot"), {"claypot"})
        self.assertEqual(appliances_needed("bamboo steamer"), {"stovetop"})
        meals = [recipe("Stir-Fry"), recipe("Soup", equipment=["pot"]),
                 recipe("Claypot Rice", equipment=["claypot"])]
        request = MealPlanRequest(30, 5, [], [], cooking_preferences=CookingPreferences(
            ["stovetop", "rice_cooker"], cookware=["frying_pan", "pot"]))
        # the wok dish works in a frying pan, the claypot rice in a pot
        self.assertEqual(len(ApplianceRule().apply(meals, request)), 3)
        request = MealPlanRequest(30, 5, [], [], cooking_preferences=CookingPreferences(
            ["stovetop", "rice_cooker"], cookware=["frying_pan"]))
        self.assertEqual([m["name"] for m in ApplianceRule().apply(meals, request)],
                         ["Stir-Fry"])
        self.assertIn("Pot / saucepan", ApplianceRule().reason_for(meals[1:], request))
        # cookware not set: nothing filtered by it
        self.assertEqual(len(ApplianceRule().apply(
            meals, self.request(["stovetop", "rice_cooker"]))), 3)

    def test_cookware_is_saved_and_kept_when_other_settings_change(self):
        cooking = CookingPreferences(["oven"], 2, 1, cookware=["wok"])
        self.assertEqual(CookingPreferences.from_dict(cooking.to_dict()), cooking)
        self.assertEqual(cooking.with_changes(spice_tolerance=0).cookware, ["wok"])
        self.assertEqual(CookingPreferences.from_dict({"appliances": ["oven"]}).cookware, [])
        self.assertEqual(cooking.with_kitchen({"microwave"}, []).cookware, ["wok"])
        with self.assertRaises(ValueError):
            CookingPreferences(cookware=["spork"])

    def test_spice_rule(self):
        meals = [recipe("Mild", spice_level=1), recipe("Hot", spice_level=3)]
        self.assertEqual([m["name"] for m in SpiceRule().apply(meals, self.request(spice=1))],
                         ["Mild"])

    def test_difficulty_rule_uses_techniques_and_ingredients(self):
        meals = [recipe("Easy"), recipe("Fried", techniques=["deep-fry"]),
                 recipe("Squid", ingredients=("squid", "rice"))]
        kept = DifficultyRule().apply(meals, self.request(skill=1))
        self.assertEqual([m["name"] for m in kept], ["Easy"])
        self.assertEqual(len(DifficultyRule().apply(meals, self.request(skill=3))), 3)

    def test_preferences_are_validated(self):
        for bad in ((["dishwasher"], 3, 3), ([], 4, 3), ([], 1, 0), ([], True, 3)):
            with self.subTest(bad), self.assertRaises(ValueError):
                CookingPreferences(*bad)


class ProfileCookingTests(unittest.TestCase):
    def test_saved_and_applied_to_requests(self):
        with tempfile.TemporaryDirectory() as folder:
            store = ProfileStore(str(Path(folder) / "affordeat"))
            cooking = CookingPreferences(["oven"], 1, 2)
            store.save(UserProfile(["halal"], [], [], cooking))
            self.assertEqual(store.load().cooking, cooking)
            request = store.apply_to(MealPlanRequest(30, 5, [], []))
            self.assertEqual(request.cooking_preferences, cooking)
            # changing the diet keeps the cooking preferences
            self.assertEqual(store.load().with_dietary_requirements([]).cooking, cooking)

    def test_database_from_before_cooking_preferences_is_upgraded(self):
        with tempfile.TemporaryDirectory() as folder:
            db_name = str(Path(folder) / "affordeat")
            connection = sqlite3.connect(f"{db_name}.db")
            connection.execute("""CREATE TABLE user_profile (
                id INTEGER PRIMARY KEY CHECK (id = 1), dietary_requirements TEXT NOT NULL,
                allergies TEXT NOT NULL, custom_restrictions TEXT NOT NULL DEFAULT '[]',
                updated_at TEXT NOT NULL)""")
            connection.execute("INSERT INTO user_profile VALUES (1, '[]', '[\"eggs\"]', '[]', 'x')")
            connection.commit()
            connection.close()
            profile = ProfileStore(db_name).load()
            self.assertEqual(profile.allergies, ["eggs"])
            self.assertEqual(profile.cooking, CookingPreferences())


class RecipeStoreTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.store = RecipeStore(str(Path(folder.name) / "affordeat"))

    def test_save_list_and_delete(self):
        self.store.save(Meal.from_dict(recipe("Chicken Rice")))
        self.store.save(Meal.from_dict(recipe("Tofu Stew")))
        self.assertTrue(self.store.is_saved("chicken rice"))
        self.assertEqual(self.store.count(), 2)
        # saving the same name again replaces it
        self.store.save(Meal.from_dict(recipe("CHICKEN RICE", spice_level=2)))
        self.assertEqual(self.store.count(), 2)
        self.assertEqual({r.name for r in self.store.list()}, {"CHICKEN RICE", "Tofu Stew"})
        self.assertTrue(self.store.delete("Tofu Stew"))
        self.assertFalse(self.store.delete("Tofu Stew"))
        self.assertEqual([r.name for r in self.store.list()], ["CHICKEN RICE"])
        # removing from saved keeps it in the library
        self.assertIn("Tofu Stew", [r.name for r in self.store.library()])

    def test_library_keeps_every_recipe_and_links_plans(self):
        plan = build_logic_manager().build_final_meal_plan(
            [recipe("Egg Rice", ("eggs", "rice")), recipe("Tofu Soup", ("tofu",)),
             recipe("Kangkong", ("kangkong",))], MealPlanRequest(30, 1, [], []))
        self.store.link_plan(7, plan)
        self.assertEqual(self.store.library_count(), 3)
        self.assertEqual(self.store.count(), 0)            # nothing saved by the user yet
        self.assertEqual([r.name for r in self.store.recipes_for_plan(7)],
                         [plan.meals[0].name])
        self.assertEqual(len(self.store.recipes_for_plan(7, "spare")), 2)
        self.store.record([Meal.from_dict(recipe("Egg Rice", ("eggs", "rice"), spice_level=1))])
        self.assertEqual(self.store.library_count(), 3)    # same name: updated, not repeated


class GeneratedRecipesAreKeptTests(unittest.TestCase):
    def test_planned_and_spare_recipes_go_to_the_library_but_unsafe_ones_do_not(self):
        class FakeAI:
            def generate_meal_plan(self, user_information, on_switch=None):
                return {"meals": [recipe("Egg Rice", ("eggs", "rice")),
                                  recipe("Tofu Soup", ("tofu",)),
                                  recipe("Satay Chicken", ("chicken", "satay sauce"))]}

        with tempfile.TemporaryDirectory() as folder:
            db_name = str(Path(folder) / "affordeat")
            profiles = ProfileStore(db_name)
            profiles.save(UserProfile([], ["peanuts"]))
            store = RecipeStore(db_name)
            service = MealPlanService(FakeAI(), build_logic_manager(), None, profiles, store)
            plan = service.generate_plan(MealPlanRequest(30, 1, [], []), persist=False)
            self.assertEqual(len(plan.meals), 1)
            self.assertEqual({r.name for r in store.library()}, {"Egg Rice", "Tofu Soup"})


class RecipeStoreUpgradeTests(unittest.TestCase):
    def test_saved_recipes_from_the_first_version_move_into_the_library(self):
        with tempfile.TemporaryDirectory() as folder:
            db_name = str(Path(folder) / "affordeat")
            connection = sqlite3.connect(f"{db_name}.db")
            connection.execute("""CREATE TABLE saved_recipes (
                id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE COLLATE NOCASE,
                recipe_json TEXT NOT NULL, saved_at TEXT NOT NULL)""")
            connection.execute("INSERT INTO saved_recipes (name, recipe_json, saved_at) "
                               "VALUES (?, ?, '2026-12-01')",
                               ("Egg Rice", json.dumps(recipe("Egg Rice"))))
            connection.commit()
            connection.close()

            store = RecipeStore(db_name)
            self.assertEqual([r.name for r in store.list()], ["Egg Rice"])
            self.assertEqual(store.library_count(), 1)
            self.assertEqual(RecipeStore(db_name).count(), 1)   # opening again changes nothing


class DifficultyLookalikeTests(unittest.TestCase):
    def test_everyday_words_in_steps_are_not_techniques(self):
        steps = ["Place the fish fillet on a heat-proof plate.", "Reduce the heat and simmer.",
                 "Top with ginger and spring onion, then steam for 10 minutes."]
        level, reasons = cooking_difficulty.rate(["steam"], ["white fish fillet", "ginger",
                                                             "kidney beans"], steps)
        self.assertEqual(level, 1)
        self.assertFalse(any("Yeast" in reason or "Deboning" in reason for reason in reasons))

    def test_the_real_techniques_still_count(self):
        self.assertEqual(cooking_difficulty.rate([], [], ["Fillet the fish."])[0], 3)
        self.assertEqual(cooking_difficulty.rate([], [], ["Leave to proof for 1 hour."])[0], 3)
        self.assertEqual(cooking_difficulty.rate([], [], ["Reduce the sauce by half."])[0], 2)


class RaisingAI:
    def generate_meal_plan(self, user_information, on_switch=None):
        raise AssertionError("planning from saved recipes must not call the AI")


class SavedRecipePlanTests(unittest.TestCase):
    def test_plans_from_saved_recipes_without_the_ai(self):
        with tempfile.TemporaryDirectory() as folder:
            profiles = ProfileStore(str(Path(folder) / "affordeat"))
            profiles.save(UserProfile([], ["peanuts"], [], CookingPreferences([], 1, 3)))
            service = MealPlanService(RaisingAI(), build_logic_manager(), None, profiles)
            recipes = [Meal.from_dict(recipe("Satay Chicken", ("chicken", "satay sauce"))),
                       Meal.from_dict(recipe("Mala Tofu", ("tofu",), spice_level=3)),
                       Meal.from_dict(recipe("Egg Rice", ("eggs", "rice")))]
            plan = service.generate_plan_from_saved(MealPlanRequest(30, 5, [], []), recipes,
                                                    persist=False)
            self.assertEqual([m.name for m in plan.meals], ["Egg Rice"])
            self.assertTrue(plan.meals[0].has_recipe)

            with self.assertRaises(RuntimeError):
                service.generate_plan_from_saved(MealPlanRequest(30, 5, [], []), [],
                                                 persist=False)
            with self.assertRaises(RuntimeError):
                service.generate_plan_from_saved(MealPlanRequest(30, 5, [], []), recipes[:2],
                                                 persist=False)

    def test_the_ai_is_told_the_cooking_preferences(self):
        class FakeAI:
            def generate_meal_plan(self, user_information, on_switch=None):
                self.received = user_information
                return {"meals": [recipe()]}

        with tempfile.TemporaryDirectory() as folder:
            profiles = ProfileStore(str(Path(folder) / "affordeat"))
            profiles.save(UserProfile([], [], [], CookingPreferences(["stovetop", "rice_cooker"], 0, 1)))
            ai = FakeAI()
            plan = MealPlanService(ai, build_logic_manager(), None, profiles).generate_plan(
                MealPlanRequest(30, 1, [], []), persist=False)
        self.assertEqual(ai.received["cooking"]["appliances_available"],
                         ["Stovetop / hob", "Rice cooker"])
        self.assertEqual(ai.received["cooking"]["max_difficulty"], "1 (Easy)")
        self.assertEqual(plan.meals[0].steps, ["Cook rice.", "Stir-fry chicken."])


if __name__ == "__main__":
    unittest.main()
