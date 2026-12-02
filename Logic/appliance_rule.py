from Logic.meal_rule import MealRule
from Profile.cooking_preferences import (ALTERNATIVES, APPLIANCES, appliances_needed,
                                         missing_equipment)


# business rule 15: remove recipes that need an appliance the user doesn't have,
# e.g. an oven bake for someone with only a stove and a rice cooker.
# Does nothing until the user has picked their appliances
class ApplianceRule(MealRule):
    REASON = "need equipment your kitchen doesn't have"

    # names what's missing, e.g. "need a Stovetop / hob, which My Kitchen doesn't have"
    def reason_for(self, removed, request):
        have = set(request.cooking_preferences.appliances)
        missing = []
        for meal in removed:
            for item in missing_equipment(meal.get("equipment") or [], have):
                for key in appliances_needed(item):
                    label = APPLIANCES[key][0]
                    if key not in have and not have.intersection(ALTERNATIVES.get(key, ())) \
                            and label not in missing:
                        missing.append(label)
        if not missing:
            return self.REASON
        return f"need a {' or '.join(missing)}, which My Kitchen doesn't list"

    def apply(self, meals, request) -> list:
        preferences = request.cooking_preferences
        if preferences is None or not preferences.appliances:
            return meals
        return [meal for meal in meals
                if not missing_equipment(meal.get("equipment") or [], preferences.appliances)]
