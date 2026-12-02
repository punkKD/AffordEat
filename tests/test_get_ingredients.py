import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from IO.ingredient_input import parse_ingredients

# typed text -> ingredients (used by the planner form's "ingredients at home")
VALID = [
    ("rice, eggs, garlic", ["rice", "eggs", "garlic"]),
    ("  Rice ,  EGGS ,garlic  ", ["rice", "eggs", "garlic"]),
    ("rice, EGGS, rice, garlic, eggs", ["rice", "eggs", "garlic"]),
    ("none", []),
    ("No", []),
    ("n/a", []),
]
INVALID = ["", "   ", "rice,, garlic", "rice,", "123", "rice2, eggs", "rice, 5, eggs",
           "3 eggs, 500g rice", "rice eggs garlic chicken", "rice; eggs"]


class ParseIngredientsTests(unittest.TestCase):
    def test_validates_and_normalizes_user_entries(self):
        for typed, expected in VALID:
            with self.subTest(typed=typed):
                self.assertEqual(parse_ingredients(typed)[0], expected)

    def test_invalid_entries_are_rejected(self):
        for typed in INVALID:
            with self.subTest(typed=typed), self.assertRaises(ValueError):
                parse_ingredients(typed)

    def test_unknown_words_are_reported(self):
        self.assertEqual(parse_ingredients("rice, zorblax")[1], ["zorblax"])


if __name__ == "__main__":
    unittest.main()
