import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from IO.PromptParser.budget_text import get_budget_range


# the budget part of a one-sentence request, e.g. "$30 to $50 for 4 meals"
class BudgetTextTests(unittest.TestCase):
    def test_single_amounts(self):
        for typed, expected in (("budget 5.5", 5.5), ("budget $40", 40.0), ("$50 for 4 meals", 50.0)):
            with self.subTest(typed=typed):
                self.assertEqual(get_budget_range(typed), expected)

    def test_ranges_become_their_middle(self):
        for typed in ("$30 to $50", "$30-$50", "30 - 50", "30 dollars - 50 dollars"):
            with self.subTest(typed=typed):
                self.assertEqual(get_budget_range(f"budget {typed}"), 40.0)

    def test_periods_are_kept(self):
        self.assertEqual(get_budget_range("$50 a week"), {"week": (50.0, 50.0)})
        self.assertEqual(get_budget_range("cheap meals for the week"), {"week": (52.5, 84)})

    def test_no_amount(self):
        self.assertIsNone(get_budget_range("some cheap meals please"))


if __name__ == "__main__":
    unittest.main()
