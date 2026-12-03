import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from Accounts import session
from Meals.family_meals import (DEFAULT_DISHES, FAMILY, clean_dishes, clean_skips,
                                combine_diets, style_prompt)
from Meals.meal import Meal
from Meals.meal_plan_request import MealPlanRequest
from meal_plan_service import MealPlanService
from Profile.custom_restriction import CustomRestriction
from Profile.user_profile import UserProfile
from tests.test_households import StoreTestCase
from tests.test_recipes import recipe
from tests.test_server import ServerTestCase


# vegetarian and halal, so it suits everyone in the tests' household
def spread(name="Braised Tofu, Garlic Kailan & Tomato Egg Soup", servings=3):
    return recipe(name, ("tofu", "kailan", "eggs", "tomato", "rice"), servings=servings,
                  steps=["Soup: Simmer the tomato.", "Tofu: Braise the tofu.",
                         "Vegetable: Stir-fry the kailan."],
                  dishes=[{"name": "Braised Tofu", "kind": "tofu"},
                          {"name": "Garlic Kailan", "kind": "vegetable"},
                          {"name": "Tomato Egg Soup", "kind": "soup"}])


# remembers what it was asked, and answers with spreads
class AskedAI:
    def __init__(self, meals):
        self.meals, self.asked = meals, None

    def generate_meal_plan(self, information, on_switch=None):
        self.asked = information
        return {"meals": self.meals}

    def close(self):
        pass


class FamilyRulesTests(unittest.TestCase):
    def test_dishes_default_to_meat_vegetable_and_soup(self):
        self.assertEqual(clean_dishes([]), DEFAULT_DISHES)
        self.assertEqual(clean_dishes(["soup", "tofu", "nonsense"]), ["soup", "tofu"])
        with self.assertRaises(ValueError):
            clean_dishes(["meat", "seafood", "vegetable", "soup", "egg"])
        request = MealPlanRequest(50, 3, [], [], meal_style=FAMILY)
        self.assertEqual(request.family_dishes, DEFAULT_DISHES)
        self.assertEqual(MealPlanRequest(50, 3, [], [], family_dishes=["tofu"]).family_dishes, [])

    def test_everyones_diets_with_the_strictest_main_diet(self):
        self.assertEqual(combine_diets(["vegetarian", "halal"], ["vegan"], ["halal"]),
                         ["halal", "vegan"])
        self.assertEqual(combine_diets(["pescatarian"], ["gluten_free"]),
                         ["pescatarian", "gluten_free"])

    def test_people_and_copies_keep_every_field(self):
        with self.assertRaises(ValueError):
            MealPlanRequest(50, 3, [], [], people=0)
        request = MealPlanRequest(50, 3, [], [], people=4, eaters=[1, 2], meal_style=FAMILY,
                                  family_dishes=["soup", "egg"])
        copy = request.with_ratings({"x": 1}).copy_with(allergies=["eggs"])
        self.assertEqual((copy.people, copy.eaters, copy.meal_style, copy.family_dishes),
                         (4, [1, 2], FAMILY, ["soup", "egg"]))
        self.assertIn("4 people", style_prompt(FAMILY, ["soup"], 4))

    def test_a_spread_keeps_its_dishes(self):
        meal = Meal.from_dict(spread())
        self.assertTrue(meal.is_spread)
        self.assertEqual(Meal.from_dict(meal.to_dict()).dishes[2],
                         {"name": "Tomato Egg Soup", "kind": "soup"})
        self.assertFalse(Meal.from_dict(recipe()).is_spread)
        self.assertNotIn("dishes", Meal.from_dict(recipe()).to_dict())


class WhosEatingTests(StoreTestCase):
    def setUp(self):
        super().setUp()
        self.me = self.accounts.person(1)
        self.mum = self.accounts.add_person("Mum")
        self.accounts.join(self.mum.id, self.accounts.household(1).invite_code)
        self.friend = self.accounts.add_person("Friend")       # not in the household
        profiles = self.profiles = self.context.profile_store
        with self.acting(self.me):
            profiles.save(UserProfile(["halal"], [], cooking={"spice_tolerance": 3,
                                                              "max_difficulty": 3}))
        with self.acting(self.mum):
            profiles.save(UserProfile(["vegetarian"], ["peanuts"], [
                CustomRestriction("No beef", ["beef"], kind="diet")],
                cooking={"spice_tolerance": 1, "max_difficulty": 1}))
        with self.acting(self.friend):
            profiles.save(UserProfile(["vegan"], [], cooking={"spice_tolerance": 0}))

    def request(self, eaters):
        with self.acting(self.me):
            return self.profiles.apply_to(MealPlanRequest(50, 3, [], [], eaters=eaters))

    def test_the_others_eating_count(self):
        request = self.request([1, self.mum.id])
        self.assertEqual(request.dietary_requirements, ["halal", "vegetarian"])
        self.assertEqual([r.name for r in request.custom_restrictions], ["No beef"])
        self.assertEqual(request.cooking_preferences.spice_tolerance, 1)   # the mildest
        self.assertEqual(request.cooking_preferences.max_difficulty, 3)    # the cook's

    def test_not_eating_only_her_allergies_count(self):
        request = self.request([1])
        self.assertEqual(request.dietary_requirements, ["halal"])
        self.assertEqual(request.allergies, ["peanuts"])
        self.assertEqual(request.cooking_preferences.spice_tolerance, 3)

    def test_someone_outside_the_household_is_ignored(self):
        request = self.request([1, self.friend.id])
        self.assertEqual(request.dietary_requirements, ["halal"])

    def service(self, ai):
        c = self.context
        return MealPlanService(ai, c.logic_manager, c.data_manager, c.profile_store,
                               c.recipe_store, c.appliance_store, c.price_store)

    def test_the_ai_is_told_and_a_spread_comes_back(self):
        ai = AskedAI([spread(f"Spread {n}") for n in range(1, 7)])
        with self.acting(self.mum):
            self.context.recipe_store.record([Meal.from_dict(recipe("Beef Rendang"))])
            self.context.recipe_store.set_rating("Beef Rendang", -1)
        with self.acting(self.me):
            plan = self.service(ai).generate_plan(MealPlanRequest(
                80, 3, [], [], people=3, eaters=[1, self.mum.id], meal_style=FAMILY),
                persist=False)
        self.assertEqual(ai.asked["people_eating"], 3)
        self.assertEqual(ai.asked["family_dishes"], ["meat", "vegetable", "soup"])
        self.assertIn("family-style spread", ai.asked["meal_style"])
        self.assertEqual(ai.asked["recipe_feedback"], {"disliked": ["Beef Rendang"]})
        self.assertTrue(all(meal.is_spread for meal in plan.meals))
        self.assertEqual(plan.meals[0].servings, 3)

    def test_planning_from_my_recipes_uses_spreads_for_a_family_plan(self):
        recipes = [Meal.from_dict(spread()), Meal.from_dict(recipe("Egg Rice", ("eggs", "rice")))]
        with self.acting(self.me):
            service = self.service(AskedAI([]))
            family = service.generate_plan_from_saved(
                MealPlanRequest(80, 1, [], [], meal_style=FAMILY), recipes, persist=False)
            single = service.generate_plan_from_saved(
                MealPlanRequest(80, 1, [], []), recipes, persist=False)
            with self.assertRaises(RuntimeError):
                service.generate_plan_from_saved(MealPlanRequest(
                    80, 1, [], [], meal_style=FAMILY), recipes[1:], persist=False)
        self.assertEqual([m.name for m in family.meals], [recipes[0].name])
        self.assertEqual([m.name for m in single.meals], ["Egg Rice"])


# a beef, kailan and soup spread, each ingredient tagged with its dish
def beef_spread(name="Black Pepper Beef, Garlic Kailan & Tofu Soup", beef_dish="meat",
                extra=(), veg_spice=0):
    data = recipe(name, (), servings=3, spice_level=1,
                  dishes=[{"name": "Black Pepper Beef", "kind": "meat", "spice_level": 3},
                          {"name": "Garlic Kailan", "kind": "vegetable", "spice_level": veg_spice},
                          {"name": "Tofu Soup", "kind": "soup", "spice_level": 0}])
    data["ingredients"] = [
        {"name": name, "product": "", "estimated_price_sgd": 2.0, "quantity": 100, "unit": "g",
         "dish": dish}
        for name, dish in (("beef", beef_dish), ("kailan", "vegetable"), ("tofu", "soup"),
                           ("rice", ""), *extra)]
    return data


class DishSkipTests(WhosEatingTests):
    def family(self, skips, eaters=None):
        with self.acting(self.me):
            return self.profiles.apply_to(MealPlanRequest(
                80, 3, [], [], eaters=eaters or [1, self.mum.id], meal_style=FAMILY,
                dish_skips=skips))

    def test_skips_are_checked(self):
        dishes = ["meat", "vegetable", "soup"]
        self.assertEqual(clean_skips({"meat": ["user:2", "user:2"], "egg": ["user:2"],
                                      "soup": []}, dishes), {"meat": ["user:2"]})
        with self.assertRaises(ValueError):                        # nothing left for Mum
            clean_skips({d: ["user:2"] for d in dishes}, dishes)
        single = MealPlanRequest(50, 3, [], [], dish_skips={"meat": ["user:2"]})
        self.assertEqual(single.dish_skips, {})                    # not a spread
        request = MealPlanRequest(50, 3, [], [], meal_style=FAMILY,
                                  dish_skips={"meat": ["user:2"]})
        self.assertEqual(request.copy_with(people=2).dish_skips, {"meat": ["user:2"]})

    def test_a_dish_mum_skips_only_suits_the_rest(self):
        request = self.family({"meat": [f"user:{self.mum.id}"]})
        rule = request.dish_rules["meat"]
        self.assertEqual((rule.not_for, rule.diets, rule.skipped_restrictions, rule.spice),
                         (("Mum",), ("halal",), ("No beef",), 3))
        self.assertEqual(request.dietary_requirements, ["halal", "vegetarian"])   # the rest
        self.assertEqual(request.cooking_preferences.spice_tolerance, 1)
        with self.assertRaises(ValueError):                        # nobody would eat it
            self.family({"meat": ["user:1", f"user:{self.mum.id}"]})
        self.assertEqual(self.family({"meat": ["user:99"]}).dish_rules, {})   # not eating

    def test_a_guest_can_skip_a_dish(self):
        with self.acting(self.me):
            grandma = self.context.guest_store.add("Grandma", ["vegan"], [], 0)
            request = self.profiles.apply_to(MealPlanRequest(
                80, 3, [], [], eaters=[1], guests=[grandma.id], meal_style=FAMILY,
                dish_skips={"meat": [f"guest:{grandma.id}"]}))
        self.assertEqual(request.dish_rules["meat"].not_for, ("Grandma",))
        self.assertEqual(request.dish_rules["meat"].diets, ("halal",))   # just mine
        self.assertEqual(request.dietary_requirements, ["halal", "vegan"])

    def test_the_rules_check_each_dish(self):
        from Logic.allergy_rule import AllergyRule
        from Logic.dietary_rule import DietaryRule
        from Logic.spice_rule import SpiceRule
        skipping = self.family({"meat": [f"user:{self.mum.id}"]})
        everyone = self.family({})

        def passes(meal, request):
            meals = [meal]
            for rule in (DietaryRule(), AllergyRule(), SpiceRule()):
                meals = rule.apply(meals, request)
            return bool(meals)

        self.assertTrue(passes(beef_spread(), skipping))
        self.assertFalse(passes(beef_spread(), everyone))                  # Mum's veg
        self.assertFalse(passes(beef_spread(beef_dish=""), skipping))      # shared beef
        self.assertFalse(passes(beef_spread(beef_dish="vegetable"), skipping))
        self.assertFalse(passes(beef_spread(extra=(("peanuts", "meat"),)), skipping))  # allergy
        self.assertFalse(passes(beef_spread(veg_spice=2), skipping))       # Mum eats the veg
        meal = Meal.from_dict(beef_spread())                               # kept when saved
        self.assertEqual(meal.to_dict()["ingredients"][0]["dish"], "meat")
        self.assertEqual(meal.dishes[0]["spice_level"], 3)
        self.assertTrue(passes(meal.to_dict(), skipping))

    def test_the_ai_is_told_and_the_dish_is_labelled(self):
        ai = AskedAI([beef_spread(f"Spread {n}") for n in range(1, 7)])
        with self.acting(self.me):
            plan = self.service(ai).generate_plan(MealPlanRequest(
                80, 3, [], [], people=2, eaters=[1, self.mum.id], meal_style=FAMILY,
                dish_skips={"meat": [f"user:{self.mum.id}"]}), persist=False)
            exceptions = ai.asked["dish_exceptions"]
            self.assertEqual(exceptions["meat"]["not_for"], ["Mum"])
            self.assertEqual(exceptions["meat"]["ignore_custom_restrictions"], ["No beef"])
            self.assertEqual(plan.meals[0].dishes[0]["not_for"], ["Mum"])
            self.assertNotIn("not_for", plan.meals[0].dishes[1])
            # planned again from saved spreads without the skip: the old label goes
            saved = [Meal.from_dict(beef_spread("Veg Only", beef_dish="meat"))]
            saved[0].dishes[0]["not_for"] = ["Mum"]
            with self.assertRaises(RuntimeError):                         # beef for Mum
                self.service(ai).generate_plan_from_saved(MealPlanRequest(
                    80, 1, [], [], eaters=[1, self.mum.id], meal_style=FAMILY),
                    saved, persist=False)


class DesktopFormTests(StoreTestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def page(self, members):
        from GUI.pages.meal_planner_page import MealPlannerPage
        c = self.context
        return MealPlannerPage(c.meal_plan_service, c.pantry_manager, c.data_manager,
                               profile_store=c.profile_store, recipe_store=c.recipe_store,
                               members=lambda: members)

    def test_just_me(self):
        page = self.page([(1, "Me", True)])
        self.assertFalse(page.eaters_title.isVisibleTo(page))
        self.assertEqual(page._read_family(), {"people": 1, "eaters": [], "guests": [],
                                               "meal_style": "single", "family_dishes": [],
                                               "dish_skips": {}})

    def test_a_family_spread_for_the_household_and_a_guest(self):
        page = self.page([(1, "Me", True), (2, "Mum", False)])
        self.assertEqual(page.people_input.value(), 2)            # both ticked
        page.eater_boxes[2].setChecked(False)
        self.assertEqual(page.people_input.value(), 1)
        page.eater_boxes[1].setChecked(False)                      # someone has to eat
        self.assertTrue(page.eater_boxes[1].isChecked())
        page.eater_boxes[2].setChecked(True)
        self.assertEqual(page.people_input.value(), 2)            # counted once
        page.people_input.setValue(3)                              # a guest
        page.meal_style_buttons["family"].click()
        self.assertIn("meat, vegetables, soup", page.dishes_hint.text())
        page.dish_buttons["seafood"].click()
        self.assertEqual(page._read_family(), {"people": 3, "eaters": [1, 2], "guests": [],
                                               "meal_style": "family",
                                               "family_dishes": ["seafood"],
                                               "dish_skips": {}})

    def test_choosing_who_skips_a_dish(self):
        page = self.page([(1, "Me", True), (2, "Mum", False)])
        self.assertTrue(page.skips_toggle.isHidden())               # one dish per meal
        page.meal_style_buttons["family"].click()
        self.assertFalse(page.skips_toggle.isHidden())
        page.skips_toggle.setChecked(True)
        page._show_validation_error = lambda message: setattr(self, "said", message)
        page.skip_boxes[("meat", "user:2")].setChecked(True)
        self.assertEqual(page._read_family()["dish_skips"], {"meat": ["user:2"]})
        page.skip_boxes[("meat", "user:1")].setChecked(True)       # nobody left for it
        self.assertEqual(self.said, "Someone has to eat it.")
        page.skip_boxes[("vegetable", "user:2")].setChecked(True)
        page.skip_boxes[("soup", "user:2")].setChecked(True)       # nothing left for Mum
        self.assertEqual(self.said, "Leave them at least one dish.")
        self.assertEqual(page._read_family()["dish_skips"],
                         {"meat": ["user:2"], "vegetable": ["user:2"]})
        page.eater_boxes[2].setChecked(False)                      # Mum isn't eating
        self.assertEqual(page._read_family()["dish_skips"], {})
        self.assertTrue(page.skips_toggle.isHidden())


class ServerFamilyTests(ServerTestCase):
    def test_family_plan_from_the_phone(self):
        options = self.client.get("/api/profile").json()
        self.assertEqual([m["name"] for m in options["members"]], ["Me"])
        self.assertEqual(options["default_dishes"], ["meat", "vegetable", "soup"])
        ai = AskedAI([spread(f"Spread {n}") for n in range(1, 6)])
        self.use_ai(ai)
        job = self.make_plan(people=4, meal_style="family", family_dishes=["seafood", "soup"])
        self.assertEqual(job["status"], "done", job)
        meal = job["draft"]["meals"][0]
        self.assertEqual(len(meal["dishes"]), 3)
        self.assertEqual(ai.asked["family_dishes"], ["seafood", "soup"])
        self.assertEqual(ai.asked["people_eating"], 4)
        skipped = self.make_plan(people=2, meal_style="family", dish_skips={"meat": ["user:1"]})
        self.assertEqual(skipped["error"], "Someone has to eat the meat dish.")  # just me
        too_many = self.client.post("/api/plan/jobs", json={
            "budget": 40, "number_of_meals": 2, "meal_style": "family",
            "dish_skips": {d: ["user:1"] for d in ("meat", "vegetable", "soup")}})
        self.assertEqual(too_many.status_code, 400)
        bad = self.client.post("/api/plan/jobs", json={"budget": 40, "number_of_meals": 2,
                                                       "meal_style": "buffet"})
        self.assertEqual(bad.status_code, 400)


if __name__ == "__main__":
    unittest.main()
