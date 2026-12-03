import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from Meals import nutrition
from Meals.meal import Meal
from tests.test_recipes import recipe


def meal(*ingredients, servings=1):
    return Meal.from_dict(recipe(servings=servings, ingredients=()) | {"ingredients": [
        {"name": name, "product": "", "estimated_price_sgd": 1, "quantity": quantity,
         "unit": unit} for name, quantity, unit in ingredients]})


class NutritionTests(unittest.TestCase):
    def test_the_main_word_names_the_food(self):
        self.assertEqual(nutrition.find_food("Light Soy Sauce"), "soy sauce")
        self.assertEqual(nutrition.find_food("dark soy sauce"), "dark soy sauce")
        self.assertEqual(nutrition.find_food("rice vinegar"), "vinegar")
        self.assertEqual(nutrition.find_food("Jasmine Rice"), "rice")
        self.assertEqual(nutrition.find_food("Eggs"), "egg")
        self.assertEqual(nutrition.find_food("sesame oil"), "oil")
        self.assertEqual(nutrition.find_food("scallions"), "spring onion")
        self.assertIsNone(nutrition.find_food("dragon fruit"))

    def test_amounts_become_grams(self):
        egg, oil, garlic = (nutrition.FOODS[k] for k in ("egg", "oil", "garlic"))
        self.assertEqual(nutrition.grams(egg, 2, ""), 110)                  # 2 eggs
        self.assertEqual(nutrition.grams(egg, 2, "pcs"), 110)
        self.assertAlmostEqual(nutrition.grams(oil, 1, "tbsp"), 13.8)       # 15 ml of oil
        self.assertEqual(nutrition.grams(garlic, 2, "cloves"), 10)
        self.assertEqual(nutrition.grams(egg, 0.2, "kg"), 200)
        self.assertEqual(nutrition.grams(oil, 1, "pinch"), 0.4)
        self.assertIsNone(nutrition.grams(oil, None, "ml"))                 # no amount
        self.assertIsNone(nutrition.grams(nutrition.FOODS["milk"], 1, "pcs"))

    def test_per_serving_and_what_was_left_out(self):
        found = nutrition.estimate(meal(("rice", 100, "g"), ("eggs", 2, ""),
                                        ("dragon fruit", 1, ""), servings=2))
        self.assertAlmostEqual(found.kcal, (360 + 2 * 55 * 1.43) / 2)
        self.assertAlmostEqual(found.protein, (7 + 110 * 0.126) / 2)
        self.assertEqual((found.counted, found.missing), (2, ("dragon fruit",)))
        self.assertEqual(found.label, "≈260 kcal")
        self.assertIn("Leaves out dragon fruit", found.detail)
        self.assertEqual(found.to_dict()["kcal"], 259)
        self.assertIsNone(nutrition.estimate(meal(("dragon fruit", 1, ""))))


class PlanNutritionTests(unittest.TestCase):
    def test_a_plan_adds_up_each_persons_share(self):
        rice = meal(("rice", 100, "g"))                         # 360 kcal, 1 serving
        shared = meal(("rice", 200, "g"), servings=2)            # 360 kcal each
        unknown = Meal.from_dict(recipe("dragon fruit bowl", ("dragon fruit",)))
        found = nutrition.plan_estimate([rice, shared, unknown])
        self.assertAlmostEqual(found.kcal, 720)
        self.assertEqual(found.meals_counted, 2)
        self.assertEqual(found.meals_left_out, ("dragon fruit bowl",))
        data = found.to_dict()
        self.assertEqual(data["per_meal"]["kcal"], 360)
        self.assertEqual(data["total"]["kcal"], 720)
        self.assertEqual(sum(data["energy_split"].values()), 100)
        self.assertIn("Across 2 meals", found.detail)
        self.assertIn("Leaves out Dragon Fruit Bowl", found.describe(str.title))
        self.assertIsNone(nutrition.plan_estimate([unknown]))
        self.assertIsNone(nutrition.plan_estimate([]))

    def test_energy_split(self):
        found = nutrition.PlanNutrition(0, 25, 50, 0, 1, (), 0)       # 100 + 200 kcal
        self.assertEqual(found.energy_split, (33, 67, 0))
        self.assertEqual(nutrition.PlanNutrition(0, 0, 0, 0, 1, (), 0).energy_split, (0, 0, 0))


class PlanNutritionOnScreenTests(unittest.TestCase):
    def test_the_phone_and_the_desktop_show_it(self):
        from PySide6.QtWidgets import QApplication, QLabel
        from GUI.pages.meal_results_page import MealResultsMixin
        from Meals.meal_plan import MealPlan
        from Meals.meal_plan_request import MealPlanRequest
        from server.to_json import plan_json
        app = QApplication.instance() or QApplication([])
        meals = [Meal.from_dict(recipe("egg rice", ("eggs", "rice"))),
                 Meal.from_dict(recipe("chicken rice"))]
        plan = MealPlan(meals, [], MealPlanRequest(40, 2, [], []))
        data = plan_json(plan)["nutrition"]
        self.assertEqual(data["meals_counted"], 2)
        card = MealResultsMixin._plan_nutrition_card(None, nutrition.plan_estimate(meals))
        texts = " ".join(label.text() for label in card.findChildren(QLabel))
        self.assertIn("Across 2 meals", texts)
        self.assertIn(f"{round(data['per_meal']['kcal'] / 10) * 10:,}", texts)
        self.assertIsNotNone(app)


class NutritionOnThePhoneTests(unittest.TestCase):
    def test_recipes_carry_it(self):
        from tests.test_server import ServerTestCase
        case = ServerTestCase()
        case.setUp()
        try:
            case.context.recipe_store.record([Meal.from_dict(recipe("Egg Rice", ("eggs", "rice")))])
            detail = case.client.get("/api/recipes/Egg Rice").json()
            self.assertEqual(detail["nutrition"]["counted"], 2)
            self.assertTrue(detail["nutrition"]["label"].endswith("kcal"))
            listed = case.client.get("/api/recipes").json()["recipes"][0]
            self.assertEqual(listed["facts"]["kcal"], detail["nutrition"]["kcal"])
        finally:
            case.doCleanups()


if __name__ == "__main__":
    unittest.main()
