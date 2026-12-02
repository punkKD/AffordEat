import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from Meals.ingredient import Ingredient
from Meals.meal import Meal
from Meals.servings import format_amount, format_number, scale_factor, scaled_amount
from Recipes.recipe_store import RecipeStore


class ScaledAmountTests(unittest.TestCase):
    def test_weights_and_volumes_scale_and_round_sensibly(self):
        self.assertEqual(scaled_amount(100, "g", 2), "200 g")
        self.assertEqual(scaled_amount(70, "g", 3), "210 g")
        self.assertEqual(scaled_amount(233 / 3, "ml", 3), "235 ml")     # nearest 5
        self.assertEqual(scaled_amount(2.5, "g", 3), "7½ g")
        self.assertEqual(scaled_amount(0.5, "kg", 3), "1½ kg")

    def test_spoons_use_kitchen_fractions(self):
        self.assertEqual(scaled_amount(1, "tbsp", 2), "2 tbsp")
        self.assertEqual(scaled_amount(0.5, "tsp", 3), "1½ tsp")
        self.assertEqual(scaled_amount(1, "tsp", 0.5), "½ tsp")
        self.assertEqual(scaled_amount(0.25, "cup", 0.5), "¼ cup")    # never shown as 0

    def test_things_you_count_have_no_half_eggs(self):
        self.assertEqual(scaled_amount(1, "", 1.5), "2 pcs")
        self.assertEqual(scaled_amount(3, "cloves", 2), "6 cloves")
        self.assertEqual(scaled_amount(0.5, "", 3), "1½ pcs")         # half an onion x3
        self.assertEqual(scaled_amount(2, "pieces", 1), "2 pcs")
        self.assertEqual(scaled_amount(1, "pc", 1), "1 pc")

    def test_unmeasured_and_unknown_amounts_stay(self):
        self.assertEqual(scaled_amount(1, "pinch", 4), "1 pinch")
        self.assertEqual(scaled_amount(None, "g", 2), "")
        self.assertEqual(scaled_amount(100, "g", 1), "100 g")

    def test_factor_uses_the_recipes_own_servings(self):
        self.assertEqual(scale_factor(1, 3), 3)
        self.assertEqual(scale_factor(2, 4), 2)
        self.assertEqual(scale_factor(0, 2), 2)       # a broken recipe counts as 1


class FractionDisplayTests(unittest.TestCase):
    def test_halves_and_quarters_show_as_fractions_in_every_unit(self):
        self.assertEqual(format_amount(0.5, "kg"), "½ kg")
        self.assertEqual(format_amount(1.5, "l"), "1½ l")
        self.assertEqual(format_amount(0.75, "cup"), "¾ cup")
        self.assertEqual(format_amount(1.5, "pinch"), "1½ pinch")
        self.assertEqual(format_amount(0.5, ""), "½ pc")
        self.assertEqual(format_amount(250, "g"), "250 g")

    def test_other_decimals_stay_exact(self):
        self.assertEqual(format_amount(0.3, "kg"), "0.3 kg")      # not rounded to ¼
        self.assertEqual(format_number(2.75), "2¾")
        self.assertEqual(format_number(0.3), "0.3")
        self.assertEqual(format_number(3), "3")


class RememberedServingsTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.store = RecipeStore(str(Path(folder.name) / "affordeat"))
        self.meal = Meal("Egg Fried Rice", [Ingredient("rice", "Rice", 3.0, quantity=100,
                                                       unit="g")], steps=["Cook."])
        self.store.record([self.meal])

    def test_servings_are_remembered_per_user_without_changing_the_recipe(self):
        self.assertIsNone(self.store.servings_for("Egg Fried Rice"))
        self.assertTrue(self.store.set_servings("egg fried rice", 3))
        self.assertEqual(self.store.servings_for("Egg Fried Rice"), 3)
        self.store.set_servings("Egg Fried Rice", 2)
        self.assertEqual(self.store.servings_for("Egg Fried Rice"), 2)
        self.assertEqual(self.store.servings_for("Egg Fried Rice", user_id=2), None)
        (recipe,) = self.store.library()
        self.assertEqual(recipe.servings, 1)                  # the original is unchanged
        self.assertEqual(recipe.ingredients[0].quantity, 100)

    def test_choice_survives_the_ai_updating_the_recipe(self):
        self.store.set_servings("Egg Fried Rice", 4)
        self.store.record([self.meal])                        # generated again
        self.assertEqual(self.store.servings_for("Egg Fried Rice"), 4)

    def test_unknown_recipes_and_bad_numbers(self):
        self.assertFalse(self.store.set_servings("Nothing", 2))
        with self.assertRaises(ValueError):
            self.store.set_servings("Egg Fried Rice", 0)


if __name__ == "__main__":
    unittest.main()
