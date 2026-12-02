import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from Logic.dietary_rule import DietaryRule
from Logic.duplicate_rule import DuplicateRule
from Logic.logic_manager import LogicManager
from Logic.rank_by_cost_rule import RankByCostRule
from Logic.remove_home_rule import RemoveHomeRule
from Logic.variety_rule import VarietyRule
from Meals.meal_plan_request import MealPlanRequest


def ingredient(name, price, already_at_home=False):
    return {
        "name": name,
        "product": f"{name.title()} pack",
        "estimated_price_sgd": price,
        "already_at_home": already_at_home,
    }


def meal(name, *ingredients):
    return {"name": name, "ingredients": list(ingredients)}


class LogicManagerTests(unittest.TestCase):
    def setUp(self):
        self.logic = LogicManager(
            meal_rules=[DietaryRule(), RankByCostRule(), VarietyRule()],
            grocery_rules=[RemoveHomeRule(), DuplicateRule()],
        )

    def test_builds_plan_with_rules_and_deduplicated_shopping_list(self):
        request = MealPlanRequest(20, 3, ["rice"], ["vegetarian"])
        meals = [
            meal("Tofu Bowl", ingredient("rice", 2), ingredient("tofu", 3)),
            meal("Tofu Salad", ingredient("tofu", 3), ingredient("tomato", 2)),
            meal("Chicken Rice", ingredient("chicken", 2), ingredient("rice", 2)),
            meal("tofu bowl", ingredient("tofu", 9)),
        ]

        plan = self.logic.build_final_meal_plan(meals, request)

        self.assertEqual([item.name for item in plan.meals], ["Tofu Bowl", "Tofu Salad"])
        self.assertEqual([item.name for item in plan.shopping_list], ["tofu", "tomato"])
        self.assertEqual(plan.total_cost(), 5)
        self.assertTrue(plan.is_within_budget())

    def test_drops_most_expensive_meals_until_plan_fits_budget(self):
        request = MealPlanRequest(4, 2, [], [])
        meals = [
            meal("Steak", ingredient("beef", 10)),
            meal("Eggs on Toast", ingredient("eggs", 3)),
        ]

        plan = self.logic.build_final_meal_plan(meals, request)

        self.assertEqual([item.name for item in plan.meals], ["Eggs on Toast"])
        self.assertEqual(plan.total_cost(), 3)
        self.assertTrue(plan.is_within_budget())

    def test_grocery_list_matches_pantry_plurals_and_preserves_related_items(self):
        pairs = (("blueberry", "blueberries"), ("blueberries", "blueberry"), ("bay leaf", "bay leaves"))
        for pantry_name, recipe_name in pairs:
            with self.subTest(pantry_name=pantry_name, recipe_name=recipe_name):
                request = MealPlanRequest(20, 1, [pantry_name, "rice", "garlic"], [])
                meals = [
                    meal(
                        "Rice Bowl",
                        ingredient(recipe_name, 4),
                        ingredient("rice", 2),
                        ingredient("rice vinegar", 3),
                        ingredient("garlic cloves", 2, already_at_home=True),
                    ),
                ]

                plan = self.logic.build_final_meal_plan(meals, request)

                self.assertEqual([item.name for item in plan.shopping_list], ["rice vinegar"])
                self.assertEqual(plan.total_cost(), 3)

    def test_grocery_list_counts_singular_and_plural_once(self):
        request = MealPlanRequest(20, 3, [], [])
        meals = [
            meal("Apple Snack", ingredient("Apple", 3)),
            meal("Baked Apples", ingredient("apples", 4)),
            meal("Apple Juice Drink", ingredient("apple juice", 5)),
        ]

        plan = self.logic.build_final_meal_plan(meals, request)

        self.assertEqual([item.name for item in plan.shopping_list], ["apple", "apple juice"])
        self.assertEqual(plan.shopping_list[0].product, "Apple pack")
        self.assertEqual(plan.shopping_list[0].estimated_price_sgd, 3)
        self.assertEqual(plan.total_cost(), 8)

    def test_returns_empty_plan_when_no_meal_passes_dietary_rules(self):
        request = MealPlanRequest(20, 1, [], ["vegan"])
        meals = [meal("Chicken Rice", ingredient("chicken", 5), ingredient("rice", 2))]

        plan = self.logic.build_final_meal_plan(meals, request)

        self.assertEqual(plan.meals, [])
        self.assertEqual(plan.shopping_list, [])


if __name__ == "__main__":
    unittest.main()
