from datetime import date

from Logic.meal_rule import MealRule
from Pantry.ingredient_name_matcher import IngredientNameMatcher


# rank by earliest expiry, then by how many expiring pantry items the meal uses (Xie Loong, Kah Ding)
class ExpiringFirstRule(MealRule):
    _EXPIRY_WINDOW_DAYS = 7

    def apply(self, meals, request) -> list:
        today = date.today()
        at_home = {IngredientNameMatcher.normalise(name) for name in request.ingredients_at_home}
        pantry_by_name = {}
        for name, use_by_date in request.pantry_expiry_dates.items():
            name = IngredientNameMatcher.normalise(name)
            if name not in at_home or use_by_date is None:
                continue
            # Only give priority to pantry items expiring within the next week.
            days_until_expiry = (use_by_date - today).days
            if 0 <= days_until_expiry <= self._EXPIRY_WINDOW_DAYS:
                # Keep the earliest date when different spellings refer to the same ingredient.
                pantry_by_name[name] = min(use_by_date, pantry_by_name.get(name, use_by_date))

        # Keep the existing meal order when two meals have the same priority.
        return sorted(meals, key=lambda meal: self._priority_key(meal, pantry_by_name))

    def _priority_key(self, meal, pantry_by_name) -> tuple:
        # Count each matching pantry ingredient once, even if it appears twice in the meal.
        ingredient_names = {
            IngredientNameMatcher.normalise(ingredient["name"]) for ingredient in meal["ingredients"]
        }
        expiring_names = ingredient_names.intersection(pantry_by_name)
        if not expiring_names:
            return (1, 0, 0)

        earliest_date = min(pantry_by_name[name] for name in expiring_names)
        # A larger count comes first when the earliest dates are the same.
        return (0, earliest_date.toordinal(), -len(expiring_names))
