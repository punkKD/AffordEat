import os
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from IO.io_manager import IOManager


SAMPLES = [
    ("rice, eggs, garlic", [], ["rice", "eggs", "garlic"]),
    ("  Rice ,  EGGS ,garlic  ", [], ["rice", "eggs", "garlic"]),
    ("rice, EGGS, rice, garlic, eggs", [], ["rice", "eggs", "garlic"]),
    ("rice,, garlic,", ["rice, garlic"], ["rice", "garlic"]),
    ("none", [], []),
    ("No", [], []),
    ("n/a", [], []),
    ("\n", ["   ", "rice, eggs"], ["rice", "eggs"]),
    ("123", ["rice"], ["rice"]),
    ("rice2, eggs", ["rice, eggs"], ["rice", "eggs"]),
    ("rice, 5, eggs", ["rice, eggs"], ["rice", "eggs"]),
    ("3 eggs, 500g rice", ["eggs, rice"], ["eggs", "rice"]),
    ("123", ["456", "rice7", "garlic"], ["garlic"]),
]


class GetIngredientsTests(unittest.TestCase):
    def setUp(self):
        self.io = IOManager()

    def test_validates_and_normalizes_user_entries(self):
        for first_answer, retries, expected in SAMPLES:
            with self.subTest(first_answer=first_answer), patch(
                "builtins.input",
                side_effect=[first_answer, *retries],
            ):
                self.assertEqual(self.io.get_ingredients(), expected)


if __name__ == "__main__":
    unittest.main()
