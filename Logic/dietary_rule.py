import re

from Logic.meal_rule import MealRule


# business rule 1: remove meals that do not match the user's dietary requirements (Xie Loong)
class DietaryRule(MealRule):
    REASON = "don't fit your diet"

    # Ingredients to avoid for each dietary requirement.
    _RESTRICTED_INGREDIENTS = {
        "vegetarian": (
            "beef", "chicken", "pork", "bacon", "ham", "lard", "lamb", "mutton", "fish", "salmon",
            "tuna", "seafood", "prawn", "prawns", "shrimp", "crab",
        ),
        "vegan": (
            "beef", "chicken", "pork", "bacon", "ham", "lard", "lamb", "mutton", "fish", "salmon",
            "tuna", "seafood", "prawn", "prawns", "shrimp", "crab", "egg", "eggs",
            "milk", "cheese", "butter", "cream", "yogurt", "yoghurt", "honey",
        ),
        "pescatarian": ("beef", "chicken", "pork", "bacon", "ham", "lard", "lamb", "mutton"),
        "halal": ("pork", "bacon", "ham", "lard", "alcohol", "beer", "wine"),
        "kosher": (
            "pork", "bacon", "ham", "shellfish", "prawn", "prawns", "shrimp",
            "crab", "lobster", "oyster", "oysters",
        ),
        "gluten_free": ("wheat", "barley", "rye", "bread", "pasta", "noodle", "noodles"),
        "dairy_free": ("milk", "cheese", "butter", "cream", "yogurt", "yoghurt"),
        "egg_free": ("egg", "eggs", "mayonnaise"),
    }

    # Exceptions match the entire name, so mixtures still go through the checks.
    _INGREDIENT_EXCEPTIONS = {
        "milk": ("coconut milk", "plain coconut milk"),
        "noodle": ("rice noodle", "plain rice noodle"),
        "noodles": ("rice noodles", "plain rice noodles"),
    }

    def apply(self, meals, request) -> list:
        # Put the restrictions together if the user picked more than one requirement.
        selected_restrictions = []
        for requirement in request.dietary_requirements:
            selected_restrictions.extend(self._RESTRICTED_INGREDIENTS.get(requirement, ()))

        filtered_meals = []
        for meal in meals:
            if self._allows_meal(meal, selected_restrictions):
                filtered_meals.append(meal)

        return filtered_meals

    def _allows_meal(self, meal, restricted_ingredients) -> bool:
        # Check every ingredient, including the ones already at home.
        for ingredient in meal["ingredients"]:
            # For example, "Chicken-Breast" becomes "chicken breast".
            ingredient_name = ingredient["name"].strip().lower()
            ingredient_name = re.sub(r"[\W_]+", " ", ingredient_name).strip()

            for restricted in restricted_ingredients:
                if ingredient_name in self._INGREDIENT_EXCEPTIONS.get(restricted, ()):
                    continue
                # Match whole words so "eggplant" is allowed for egg-free meals.
                if f" {restricted} " in f" {ingredient_name} ":
                    return False

        return True
