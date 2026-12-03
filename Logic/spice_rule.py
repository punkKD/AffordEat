from Logic.meal_rule import MealRule


# business rule 16: remove recipes spicier than the user enjoys (0 not spicy .. 3 hot)
class SpiceRule(MealRule):
    REASON = "are spicier than you like"

    def apply(self, meals, request) -> list:
        preferences = request.cooking_preferences
        if preferences is None:
            return meals
        rules = getattr(request, "dish_rules", {})
        return [meal for meal in meals
                if self._suits(meal, preferences.spice_tolerance, rules)]

    # a spread whose dishes each say how spicy they are is checked dish by dish: a dish
    # some people skip only has to suit the others (Meals/family_meals.py)
    @staticmethod
    def _suits(meal, tolerance, rules):
        dishes = meal.get("dishes") or []
        if rules and dishes and all("spice_level" in dish for dish in dishes):
            for dish in dishes:
                rule = rules.get(dish.get("kind"))
                limit = rule.spice if rule is not None and rule.spice is not None else tolerance
                if _spice(dish) > limit:
                    return False
            return True
        return _spice(meal) <= tolerance


def _spice(meal):
    try:
        return int(meal.get("spice_level") or 0)
    except (TypeError, ValueError):
        return 0
