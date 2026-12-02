import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from AI.ai_manager import AIManager
from AI.ai_provider import AIProvider
from AI.ai_provider_error import AIProviderError


# stands in for a real provider (OpenRouter, Groq, Gemini, ...), so no live API is needed.
# It is a real AIProvider subclass, so AIManager can't tell the difference (LSP)
class FakeProvider(AIProvider):
    def __init__(self, name, reply=None, error=None):
        super().__init__(name, "fake-key")
        self.__reply = reply
        self.__error = error
        self.calls = 0

    def get_response(self, prompt):
        self.calls += 1
        if self.__error is not None:
            raise self.__error
        return self.__reply


class FakePromptBuilder:
    def build_prompt(self, user_information):
        return "prompt for " + json.dumps(user_information)


def plan(meal_name="Egg Fried Rice", price=3.2):
    return json.dumps({"meals": [{"name": meal_name, "ingredients": [
        {"name": "eggs", "product": "Pasar Eggs", "estimated_price_sgd": price,
         "already_at_home": False}]}]})


USER = {"weekly_grocery_budget_sgd": 30.0, "number_of_meals": 1,
        "ingredients_at_home": ["rice"], "dietary_requirements": []}


class AIManagerTests(unittest.TestCase):
    def make(self, *providers):
        manager = AIManager(list(providers), FakePromptBuilder())
        self.addCleanup(manager.close)
        return manager

    def test_uses_groq_when_its_answer_is_valid(self):
        manager = self.make(FakeProvider("groq", plan("Groq Rice")), FakeProvider("gemini", plan("Gemini Rice")))
        self.assertEqual(manager.generate_meal_plan(USER)["meals"][0]["name"], "Groq Rice")

    def test_falls_back_to_gemini_when_groq_fails(self):
        groq = FakeProvider("groq", error=AIProviderError("timeout"))
        manager = self.make(groq, FakeProvider("gemini", plan("Gemini Rice")))
        self.assertEqual(manager.generate_meal_plan(USER)["meals"][0]["name"], "Gemini Rice")

    def test_falls_back_when_groq_returns_invalid_json(self):
        manager = self.make(FakeProvider("groq", "Sure! {meals: oops"), FakeProvider("gemini", plan("Gemini Rice")))
        self.assertEqual(manager.generate_meal_plan(USER)["meals"][0]["name"], "Gemini Rice")

    def test_falls_back_when_a_price_is_missing_or_zero(self):
        manager = self.make(FakeProvider("groq", plan(price=0)), FakeProvider("gemini", plan("Gemini Rice")))
        self.assertEqual(manager.generate_meal_plan(USER)["meals"][0]["name"], "Gemini Rice")

    def test_raises_runtime_error_when_both_answers_are_unusable(self):
        manager = self.make(FakeProvider("groq", json.dumps(["not", "an", "object"])),
                            FakeProvider("gemini", json.dumps({"meals": []})))
        with self.assertRaises(RuntimeError):
            manager.generate_meal_plan(USER)

    def test_rejects_invalid_inputs_before_calling_any_provider(self):
        groq, gemini = FakeProvider("groq", plan()), FakeProvider("gemini", plan())
        manager = self.make(groq, gemini)
        with self.assertRaises(ValueError):
            manager.generate_meal_plan({**USER, "weekly_grocery_budget_sgd": -5})
        self.assertEqual(groq.calls + gemini.calls, 0)

    def test_tries_any_number_of_providers_in_order(self):
        first = FakeProvider("first", error=AIProviderError("down"))
        second = FakeProvider("second", "not json")
        third = FakeProvider("third", plan("Third Rice"))
        manager = self.make(first, second, third)
        self.assertEqual(manager.generate_meal_plan(USER)["meals"][0]["name"], "Third Rice")
        self.assertEqual((first.calls, second.calls, third.calls), (1, 1, 1))

    def test_skips_providers_without_a_key(self):
        no_key = FakeProvider("no-key", plan("Wrong"))
        no_key.get_api_key = lambda: ""
        manager = self.make(no_key, FakeProvider("gemini", plan("Gemini Rice")))
        self.assertEqual(manager.generate_meal_plan(USER)["meals"][0]["name"], "Gemini Rice")
        self.assertEqual(no_key.calls, 0)

    def test_no_configured_provider_raises_runtime_error(self):
        with self.assertRaises(RuntimeError):
            self.make().generate_meal_plan(USER)

    def test_reads_json_wrapped_in_a_code_fence(self):
        manager = self.make(FakeProvider("fenced", "```json\n" + plan("Fenced Rice") + "\n```"))
        self.assertEqual(manager.generate_meal_plan(USER)["meals"][0]["name"], "Fenced Rice")

    def test_rejects_allergies_that_are_not_a_list_of_text(self):
        provider = FakeProvider("groq", plan())
        with self.assertRaises(TypeError):
            self.make(provider).generate_meal_plan({**USER, "allergies": "peanuts"})
        self.assertEqual(provider.calls, 0)


if __name__ == "__main__":
    unittest.main()
