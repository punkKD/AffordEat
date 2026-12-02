import unittest
from datetime import date, timedelta

from Logic.expiring_first_rule import ExpiringFirstRule
from Meals.meal_plan_request import MealPlanRequest


class ExpiringFirstRuleTests(unittest.TestCase):
    def test_prioritises_meals_when_pantry_and_recipe_spellings_differ(self):
        expiry = date.today() + timedelta(days=2)
        other_meal = {"ingredients": [{"name": "rice"}]}

        for pantry_name, recipe_name in (("tomato", "tomatoes"), ("eggs", "egg")):
            with self.subTest(pantry_name=pantry_name, recipe_name=recipe_name):
                matching_meal = {"ingredients": [{"name": recipe_name}]}
                request = MealPlanRequest(
                    30, 2, [pantry_name], [], pantry_expiry_dates={pantry_name: expiry}
                )

                self.assertEqual(
                    ExpiringFirstRule().apply([other_meal, matching_meal], request),
                    [matching_meal, other_meal],
                )

    def test_keeps_earliest_expiry_when_pantry_contains_both_spellings(self):
        today = date.today()
        request = MealPlanRequest(
            30,
            2,
            ["tomato", "tomatoes", "onion"],
            [],
            pantry_expiry_dates={
                "tomato": today + timedelta(days=1),
                "tomatoes": today + timedelta(days=5),
                "onion": today + timedelta(days=3),
            },
        )
        onion_meal = {"ingredients": [{"name": "onion"}]}
        tomato_meal = {"ingredients": [{"name": "tomatoes"}]}

        self.assertEqual(
            ExpiringFirstRule().apply([onion_meal, tomato_meal], request),
            [tomato_meal, onion_meal],
        )
