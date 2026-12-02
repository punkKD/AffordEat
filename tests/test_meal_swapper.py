import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from Logic.dietary_rule import DietaryRule
from Logic.duplicate_rule import DuplicateRule
from Logic.logic_manager import LogicManager
from Logic.meal_swapper import MealSwapper
from Logic.rank_by_cost_rule import RankByCostRule
from Logic.remove_home_rule import RemoveHomeRule
from Logic.variety_rule import VarietyRule
from Meals.meal import Meal
from Meals.meal_plan import MealPlan
from Meals.meal_plan_request import MealPlanRequest


# makes a Meal object for testing, e.g. make_meal("Fried Rice", ("rice", 3), ("egg", 2))
def make_meal(name, *ingredients):
    return Meal.from_dict({
        "name": name,
        "ingredients": [
            {"name": item, "product": item + " pack", "estimated_price_sgd": price}
            for item, price in ingredients
        ],
    })


# tests for the meal swap feature (Trexi)
class TestMealSwapper(unittest.TestCase):
    # runs before every test, so each test starts with the same objects
    def setUp(self):
        self.logic = LogicManager(
            meal_rules=[DietaryRule(), RankByCostRule(), VarietyRule()],
            grocery_rules=[RemoveHomeRule(), DuplicateRule()],
        )
        self.swapper = MealSwapper(self.logic)
        self.fried_rice = make_meal("Fried Rice", ("rice", 3), ("egg", 2))
        self.egg_soup = make_meal("Egg Soup", ("egg", 2), ("tomato", 2))
        self.salad = make_meal("Salad", ("lettuce", 3), ("tomato", 2))
        self.chicken_curry = make_meal("Chicken Curry", ("chicken", 6), ("rice", 3))
        self.steak = make_meal("Steak", ("beef", 40))

    # builds a MealPlan the same way the app does
    def make_plan(self, meals, spare_meals, budget=50, dietary_requirements=None):
        request = MealPlanRequest(budget, len(meals), [], dietary_requirements or [])
        shopping_list = self.logic.build_shopping_list(meals, request)
        return MealPlan(meals, shopping_list, request, spare_meals)

    def meal_names(self, meals):
        return [meal.name for meal in meals]

    def test_swap_replaces_chosen_meal_with_spare(self):
        plan = self.make_plan([self.fried_rice, self.egg_soup], [self.salad])
        new_plan = self.swapper.swap(plan, 1)
        self.assertEqual(self.meal_names(new_plan.meals), ["Fried Rice", "Salad"])

    def test_swap_moves_old_meal_into_spares(self):
        plan = self.make_plan([self.fried_rice, self.egg_soup], [self.salad])
        new_plan = self.swapper.swap(plan, 1)
        self.assertEqual(self.meal_names(new_plan.spare_meals), ["Egg Soup"])

    def test_swap_rebuilds_shopping_list(self):
        plan = self.make_plan([self.fried_rice, self.egg_soup], [self.salad])
        new_plan = self.swapper.swap(plan, 1)
        names = [item.name for item in new_plan.shopping_list]
        self.assertEqual(names, ["rice", "egg", "lettuce", "tomato"])
        self.assertEqual(new_plan.total_cost(), 10)

    def test_swap_does_not_change_original_plan(self):
        plan = self.make_plan([self.fried_rice, self.egg_soup], [self.salad])
        self.swapper.swap(plan, 1)
        self.assertEqual(self.meal_names(plan.meals), ["Fried Rice", "Egg Soup"])

    def test_skips_spare_already_in_plan(self):
        duplicate = make_meal("fried rice", ("rice", 3), ("egg", 2))
        plan = self.make_plan([self.fried_rice, self.egg_soup], [duplicate, self.salad])
        new_plan = self.swapper.swap(plan, 1)
        self.assertEqual(self.meal_names(new_plan.meals), ["Fried Rice", "Salad"])

    def test_skips_spare_that_breaks_dietary_rule(self):
        plan = self.make_plan([self.fried_rice, self.egg_soup], [self.chicken_curry, self.salad],
                              dietary_requirements=["vegetarian"])
        new_plan = self.swapper.swap(plan, 1)
        self.assertEqual(self.meal_names(new_plan.meals), ["Fried Rice", "Salad"])

    def test_skips_spare_that_goes_over_budget(self):
        plan = self.make_plan([self.fried_rice, self.egg_soup], [self.steak, self.salad], budget=20)
        new_plan = self.swapper.swap(plan, 1)
        self.assertEqual(self.meal_names(new_plan.meals), ["Fried Rice", "Salad"])

    def test_returns_none_when_no_spare_fits(self):
        plan = self.make_plan([self.fried_rice, self.egg_soup], [self.steak], budget=20)
        self.assertIsNone(self.swapper.swap(plan, 1))

    def test_returns_none_when_no_spares(self):
        plan = self.make_plan([self.fried_rice, self.egg_soup], [])
        self.assertIsNone(self.swapper.swap(plan, 0))


if __name__ == "__main__":
    unittest.main()
