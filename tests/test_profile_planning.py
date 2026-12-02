import builtins
import os
import sys
import unittest
from contextlib import redirect_stdout
from io import StringIO
from unittest.mock import Mock, patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import main
from IO.io_manager import IOManager
from Meals.meal_plan_request import MealPlanRequest


# planning never asks for the diet: it always comes from the saved profile
class OneMessageDietTests(unittest.TestCase):
    def test_a_diet_in_the_message_is_not_asked_or_used(self):
        draft = {"budget": 40.0, "number_of_meals": 5, "ingredients_at_home": ["rice"],
                 "dietary_requirements": ["vegan"]}
        output = StringIO()
        # only one question: "Is this correct?"
        with patch.object(builtins, "input", side_effect=["y"]), redirect_stdout(output):
            request = IOManager().confirm_inputs(draft, [], {})
        self.assertEqual(request.dietary_requirements, [])
        self.assertIn("from your saved profile", output.getvalue())
        self.assertNotIn("Dietary requirements", output.getvalue())


class PlanNeedsProfileTests(unittest.TestCase):
    def make_app(self, profile):
        context = Mock()
        app = main.SmartGrocerApp(context)
        profile_io = Mock()
        profile_io.ensure_profile.return_value = profile
        app._SmartGrocerApp__profile_io = profile_io
        return app, context, profile_io

    def test_no_profile_and_not_set_up_means_no_plan(self):
        app, context, profile_io = self.make_app(None)
        with redirect_stdout(StringIO()):
            app.generate_plan(MealPlanRequest(30, 3, [], []))
        profile_io.ensure_profile.assert_called_once()
        context.meal_plan_service.generate_plan.assert_not_called()

    def test_saved_profile_is_used_without_asking(self):
        app, context, profile_io = self.make_app(Mock())
        context.meal_plan_service.generate_plan.side_effect = RuntimeError("stop")
        context.pantry_manager.get_ingredient_names.return_value = []
        context.pantry_manager.items = []
        with redirect_stdout(StringIO()):
            app.generate_plan(MealPlanRequest(30, 3, [], []))
        context.meal_plan_service.generate_plan.assert_called_once()


if __name__ == "__main__":
    unittest.main()
