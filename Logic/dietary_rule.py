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
        selected_restrictions = self._restricted(request.dietary_requirements)
        # a spread's dish some people skip only has to suit the others eating it
        # (Meals/family_meals.py); its ingredients say which dish they're for
        by_dish = {dish: self._restricted(rule.diets)
                   for dish, rule in getattr(request, "dish_rules", {}).items()}

        filtered_meals = []
        for meal in meals:
            if self._allows_meal(meal, selected_restrictions, by_dish):
                filtered_meals.append(meal)

        return filtered_meals

    # Put the restrictions together if the user picked more than one requirement.
    @classmethod
    def _restricted(cls, requirements):
        restricted = []
        for requirement in requirements:
            restricted.extend(cls._RESTRICTED_INGREDIENTS.get(requirement, ()))
        return restricted

    def _allows_meal(self, meal, shared_restrictions, by_dish=None) -> bool:
        # Check every ingredient, including the ones already at home.
        for ingredient in meal["ingredients"]:
            restricted_ingredients = (by_dish or {}).get(ingredient.get("dish") or "",
                                                         shared_restrictions)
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
