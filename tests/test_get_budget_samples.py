import io
import os
import sys
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from IO.io_manager import IOManager


class TestGetBudget(unittest.TestCase):
    def setUp(self):
        self.io = IOManager()

    def test_preserves_decimal_value(self):
        with patch("builtins.input", return_value="5.5"):
            self.assertEqual(self.io.get_budget(), 5.5)

    def test_retries_values_below_minimum(self):
        with patch("builtins.input", side_effect=["4.99", "5"]):
            output = io.StringIO()
            with redirect_stdout(output):
                self.assertEqual(self.io.get_budget(), 5.0)
        self.assertIn("Invalid input.", output.getvalue())

    def test_zero_requires_budget_of_at_least_five(self):
        with patch("builtins.input", side_effect=["0", "5"]):
            output = io.StringIO()
            with redirect_stdout(output):
                self.assertEqual(self.io.get_budget(), 5.0)
        self.assertIn("Invalid input.", output.getvalue())

    def test_rejects_negative_budgets(self):
        for typed in ("-1", "-50", "$-50", "SGD -50", "minus $50", "$30 to -$50", "$30--$50", "\u221250"):
            with self.subTest(typed=typed):
                output = io.StringIO()
                with patch("builtins.input", side_effect=[typed, "5"]), redirect_stdout(output):
                    self.assertEqual(self.io.get_budget(), 5.0)
                self.assertIn("Invalid input.", output.getvalue())

    def test_preserves_positive_budget_ranges(self):
        for typed in ("$30 to $50", "$30-$50", "30 - 50", "30 dollars - 50 dollars"):
            with self.subTest(typed=typed), patch("builtins.input", return_value=typed):
                self.assertEqual(self.io.get_budget(), 40.0)

    def test_retries_non_numeric_input(self):
        with patch("builtins.input", side_effect=["five", "nan", "12.75"]):
            output = io.StringIO()
            with redirect_stdout(output):
                self.assertEqual(self.io.get_budget(), 12.75)
        self.assertEqual(output.getvalue().count("Invalid input."), 2)


if __name__ == "__main__":
    unittest.main()
