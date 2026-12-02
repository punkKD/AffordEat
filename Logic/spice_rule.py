from Logic.meal_rule import MealRule


# business rule 16: remove recipes spicier than the user enjoys (0 not spicy .. 3 hot)
class SpiceRule(MealRule):
    REASON = "are spicier than you like"

    def apply(self, meals, request) -> list:
        preferences = request.cooking_preferences
        if preferences is None:
            return meals
        return [meal for meal in meals
                if _spice(meal) <= preferences.spice_tolerance]


def _spice(meal):
    try:
        return int(meal.get("spice_level") or 0)
    except (TypeError, ValueError):
        return 0
