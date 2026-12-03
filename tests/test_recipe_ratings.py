import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from Logic.rating_rule import RatingRule
from Meals.meal import Meal
from Meals.meal_plan_request import MealPlanRequest
from Recipes.recipe_store import RecipeStore


def meal(name, price=1.0):
    return Meal.from_dict({"name": name, "ingredients": [
        {"name": "rice", "product": "Rice", "estimated_price_sgd": price}]})


class StoreTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.store = RecipeStore(os.path.join(folder.name, "r"))

    def test_rate_change_and_clear(self):
        self.store.record([meal("Egg Fried Rice"), meal("Tofu Soup")])
        self.assertEqual(self.store.rating_for("Egg Fried Rice"), 0)
        self.assertTrue(self.store.set_rating("egg fried rice", 1))
        self.assertTrue(self.store.set_rating("Tofu Soup", -1))
        self.assertEqual(self.store.ratings(), {"egg fried rice": 1, "tofu soup": -1})
        self.store.set_rating("Egg Fried Rice", -1)
        self.assertEqual(self.store.rating_for("Egg Fried Rice"), -1)
        self.store.set_rating("Egg Fried Rice", 0)
        self.assertEqual(self.store.rating_for("Egg Fried Rice"), 0)
        self.assertFalse(self.store.set_rating("Unknown", 1))
        with self.assertRaises(ValueError):
            self.store.set_rating("Tofu Soup", 5)

    def test_a_plan_meal_not_in_the_library_is_added(self):
        self.assertTrue(self.store.set_rating(meal("Laksa"), 1))
        self.assertEqual(self.store.rated(), [("Laksa", 1)])

    def test_an_own_recipe_keeps_its_rating_when_renamed(self):
        self.store.save_own(meal("My Curry"))
        self.store.set_rating("My Curry", 1)
        self.store.save_own(meal("My Best Curry"), replacing="My Curry")
        self.assertEqual(self.store.rating_for("My Best Curry"), 1)
        self.store.archive_own("My Best Curry")
        self.assertEqual(self.store.rated(), [])


class RuleTests(unittest.TestCase):
    def test_liked_first_disliked_last_order_kept_otherwise(self):
        meals = [{"name": n, "ingredients": []} for n in ("A", "B", "C", "D")]
        request = MealPlanRequest(30, 4, [], [], recipe_ratings={"d": 1, "a": -1})
        self.assertEqual([m["name"] for m in RatingRule().apply(meals, request)],
                         ["D", "B", "C", "A"])
        self.assertEqual(RatingRule().apply(meals, MealPlanRequest(30, 4, [], [])), meals)

    def test_ratings_survive_the_profile_and_kitchen(self):
        from Profile.user_profile import UserProfile
        request = MealPlanRequest(30, 4, [], []).with_ratings({"a": 1})
        self.assertEqual(UserProfile().apply_to(request).recipe_ratings, {"a": 1})


class ServiceTests(unittest.TestCase):
    def setUp(self):
        from app_context import build_logic_manager
        from meal_plan_service import MealPlanService
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.store = RecipeStore(os.path.join(folder.name, "r"))
        self.asked = []
        outer = self

        class FakeAI:
            def generate_meal_plan(self, info, on_switch=None):
                outer.asked.append(info)
                return {"meals": [meal(n).to_dict() for n in ("Cheap", "Pricey", "Middle")]}

        class Data:
            pass

        self.service = MealPlanService(FakeAI(), build_logic_manager(), Data(),
                                       recipe_store=self.store)

    def test_plans_from_my_recipes_pick_liked_first(self):
        recipes = [meal("Cheap", 1), meal("Middle", 2), meal("Pricey", 3)]
        self.store.record(recipes)
        self.store.set_rating("Pricey", 1)
        self.store.set_rating("Cheap", -1)
        plan = self.service.generate_plan_from_saved(MealPlanRequest(30, 2, [], []), recipes,
                                                     persist=False)
        self.assertEqual([m.name for m in plan.meals], ["Pricey", "Middle"])
        self.assertEqual([m.name for m in plan.spare_meals], ["Cheap"])

    def test_the_ai_is_told_what_was_liked(self):
        self.store.record([meal("Laksa"), meal("Bitter Gourd")])
        self.store.set_rating("Laksa", 1)
        self.store.set_rating("Bitter Gourd", -1)
        self.service.generate_plan(MealPlanRequest(30, 2, [], []), persist=False)
        self.assertEqual(self.asked[-1]["recipe_feedback"],
                         {"liked": ["Laksa"], "disliked": ["Bitter Gourd"]})

    def test_nothing_rated_tells_the_ai_nothing(self):
        self.service.generate_plan(MealPlanRequest(30, 2, [], []), persist=False)
        self.assertNotIn("recipe_feedback", self.asked[-1])


class DesktopTests(unittest.TestCase):
    def setUp(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication
        QApplication.instance() or QApplication([])
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.store = RecipeStore(os.path.join(folder.name, "r"))

    def test_thumbs_on_the_recipe_view(self):
        from GUI.components.recipe_view import RecipeView
        view = RecipeView(self.store)
        view.show_meal(meal("Laksa"))
        view.like_button.click()
        self.assertEqual(self.store.rating_for("Laksa"), 1)
        view.dislike_button.click()
        self.assertEqual(self.store.rating_for("Laksa"), -1)
        self.assertFalse(view.like_button.isChecked())
        view.dislike_button.click()                       # again: cleared
        self.assertEqual(self.store.rating_for("Laksa"), 0)

    def test_how_were_they_after_finishing(self):
        from GUI.dialogs.rate_meals_dialog import RateMealsDialog
        meals = [meal("Laksa"), meal("Tofu Soup"), meal("Congee")]
        dialog = RateMealsDialog(meals, self.store)
        groups = dialog._groups
        groups[0].button(1).click()
        groups[1].button(1).click()
        groups[1].button(2).click()                      # only one thumb at a time
        dialog._save()
        self.assertEqual(self.store.ratings(), {"laksa": 1, "tofu soup": -1})


class PhoneTests(unittest.TestCase):
    def test_the_phone_routes(self):
        from tests.test_server import ServerTestCase
        case = ServerTestCase()
        case.setUp()
        try:
            client = case.client
            store = case.context.recipe_store
            store.record([meal("Laksa"), meal("Tofu Soup")])
            self.assertEqual(client.put("/api/recipes/Laksa/rating",
                                        json={"rating": 1}).status_code, 204)
            self.assertEqual(client.get("/api/recipes/Laksa").json()["rating"], 1)
            listed = {r["name"]: r["rating"] for r in client.get("/api/recipes").json()["recipes"]}
            self.assertEqual(listed["Laksa"], 1)
            self.assertEqual(listed["Tofu Soup"], 0)
            self.assertEqual(client.put("/api/recipes/Laksa/rating",
                                        json={"rating": 3}).status_code, 422)
            self.assertEqual(client.post("/api/recipes/ratings", json={"ratings": [
                {"name": "Laksa", "rating": 0}, {"name": "Tofu Soup", "rating": -1},
                {"name": "Gone", "rating": 1}]}).status_code, 204)
            self.assertEqual(store.ratings(), {"tofu soup": -1})
        finally:
            case.doCleanups()


if __name__ == "__main__":
    unittest.main()
