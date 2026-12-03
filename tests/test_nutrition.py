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
