from Logic.meal_rule import MealRule
from Profile.cooking_preferences import missing_equipment


# business rule 15: remove recipes that need an appliance the user doesn't have,
# e.g. an oven bake for someone with only a stove and a rice cooker.
# Does nothing until the user has picked their appliances
class ApplianceRule(MealRule):
    def apply(self, meals, request) -> list:
        preferences = request.cooking_preferences
        if preferences is None or not preferences.appliances:
            return meals
        return [meal for meal in meals
                if not missing_equipment(meal.get("equipment") or [], preferences.appliances)]
