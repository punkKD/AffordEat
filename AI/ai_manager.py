import json
from json import JSONDecodeError
from typing import Any

from .ai_provider_error import AIProviderError, try_in_order


# asks the configured AI providers for a meal plan, in order, until one gives a usable answer.
# The providers and their order come from ai_providers.toml (see AI/provider_factory.py)
class AIManager:
    def __init__(self, providers, prompt_builder):
        self._providers = list(providers)
        self._prompt_builder = prompt_builder

    @property
    def providers(self):
        return list(self._providers)

    @staticmethod
    def _is_configured(provider) -> bool:
        return bool(provider.get_api_key().strip())

    def _get_plan(self, provider, prompt: str) -> dict[str, Any]:
        response = provider.get_response(prompt)
        if not isinstance(response, str) or not response.strip():
            raise AIProviderError(f"{provider.name} returned an empty or non-text response")

        # a bad reply raises AIProviderError, so generate_meal_plan() falls back to the
        # next provider instead of failing the whole plan (Kah Ding)
        try:
            result = json.loads(_strip_code_fence(response))
        except JSONDecodeError as error:
            raise AIProviderError(f"{provider.name} returned invalid JSON") from error

        if not isinstance(result, dict):
            raise AIProviderError(f"{provider.name} response must be a JSON object")
        self._validate_plan(result, provider.name)
        return result

    # checks the reply has the structure the prompt asks for, so a missing field or a
    # bad price never reaches the Logic Manager (Kah Ding)
    @staticmethod
    def _validate_plan(result: dict[str, Any], provider_name: str = "Provider") -> None:
        meals = result.get("meals")
        if not isinstance(meals, list) or not meals:
            raise AIProviderError(f"{provider_name} response has no list of meals")
        for meal in meals:
            if not isinstance(meal, dict) or not isinstance(meal.get("name"), str) \
                    or not meal["name"].strip():
                raise AIProviderError(f"{provider_name}: every meal needs a name")
            ingredients = meal.get("ingredients")
            if not isinstance(ingredients, list) or not ingredients:
                raise AIProviderError(f"{provider_name}: meal '{meal['name']}' has no ingredients")
            for ingredient in ingredients:
                if not isinstance(ingredient, dict) \
                        or not isinstance(ingredient.get("name"), str) \
                        or not isinstance(ingredient.get("product"), str):
                    raise AIProviderError(
                        f"{provider_name}: meal '{meal['name']}' has an ingredient without a name or product")
                price = ingredient.get("estimated_price_sgd")
                if isinstance(price, bool) or not isinstance(price, (int, float)) or not price > 0:
                    raise AIProviderError(
                        f"{provider_name}: '{ingredient['name']}' in '{meal['name']}' has a missing or invalid price")

    # on_switch(failed name, next name) is called when a provider fails and the next
    # one is tried, e.g. so the GUI can say so
    def generate_meal_plan(self, user_information: dict[str, Any],
                           on_switch=None) -> dict[str, Any]:
        _validate_inputs(
            user_information["weekly_grocery_budget_sgd"],
            user_information["number_of_meals"],
            user_information["ingredients_at_home"],
            user_information["dietary_requirements"],
            user_information.get("allergies", []),
            user_information.get("custom_restrictions", []),
        )

        providers = [provider for provider in self._providers if self._is_configured(provider)]
        if not providers:
            raise RuntimeError(
                "No AI provider is configured. Add an API key to .env "
                "(see ai_providers.toml for the providers you can use)."
            )

        prompt = self._prompt_builder.build_prompt(user_information)
        result, errors = try_in_order(
            providers, lambda provider: self._get_plan(provider, prompt), on_switch)
        if result is not None:
            return result
        raise RuntimeError("Could not get a meal plan from the AI. " + "; ".join(errors))

    # kept so callers can release resources; providers currently hold nothing to close
    def close(self) -> None:
        pass


# some models wrap JSON in ```json ... ``` even when asked not to
def _strip_code_fence(text: str) -> str:
    text = text.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1] if "\n" in text else ""
        if text.rstrip().endswith("```"):
            text = text.rstrip()[:-3]
    return text.strip()


# rejects invalid meal-plan input before making an API request
def _validate_inputs(
    weekly_grocery_budget: float,
    number_of_meals: int,
    ingredients_at_home: list[str],
    dietary_requirements: list[str],
    allergies: list[str],
    custom_restrictions: list[dict] = (),
) -> None:
    if (
        isinstance(weekly_grocery_budget, bool)
        or not isinstance(weekly_grocery_budget, (int, float))
        or weekly_grocery_budget <= 0
    ):
        raise ValueError("weekly_grocery_budget must be a positive number")
    if (
        isinstance(number_of_meals, bool)
        or not isinstance(number_of_meals, int)
        or number_of_meals <= 0
    ):
        raise ValueError("number_of_meals must be a positive integer")
    for field, values in (("ingredients_at_home", ingredients_at_home),
                          ("dietary_requirements", dietary_requirements),
                          ("allergies", allergies)):
        if not isinstance(values, list):
            raise TypeError(f"{field} must be a list")
        if not all(isinstance(item, str) and item.strip() for item in values):
            raise TypeError(f"{field} must contain non-empty strings")
    for restriction in custom_restrictions:
        if (not isinstance(restriction, dict) or not isinstance(restriction.get("name"), str)
                or not isinstance(restriction.get("avoid"), list)
                or not all(isinstance(food, str) for food in restriction["avoid"])):
            raise TypeError("custom_restrictions must be objects with a name and a list of foods")
