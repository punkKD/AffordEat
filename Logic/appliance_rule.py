from Logic.meal_rule import MealRule
from Profile.cooking_preferences import (ALTERNATIVES, APPLIANCES, COOKWARE,
                                         COOKWARE_SUBSTITUTES, appliances_needed,
                                         cookware_needed, missing_cookware,
                                         missing_equipment)


# business rule 15: remove recipes that need an appliance or cookware the user doesn't
# have, e.g. an oven bake for someone with only a stove and a rice cooker, or a wok
# dish for someone with neither a wok nor a frying pan.
# Appliances and cookware are each only checked once the user has picked some
class ApplianceRule(MealRule):
    REASON = "need equipment your kitchen doesn't have"

    # names what's missing, e.g. "need a Stovetop / hob, which My Kitchen doesn't have"
    def reason_for(self, removed, request):
        have = request.cooking_preferences.covered_appliances()
        pans = set(request.cooking_preferences.cookware)
        missing = []
        for meal in removed:
            equipment = meal.get("equipment") or []
            for item in missing_equipment(equipment, have):
                for key in appliances_needed(item):
                    label = APPLIANCES[key][0]
                    if key not in have and not have.intersection(ALTERNATIVES.get(key, ())) \
                            and label not in missing:
                        missing.append(label)
            for item in missing_cookware(equipment, pans):
                for key in cookware_needed(item):
                    label = COOKWARE[key][0]
                    if key not in pans and not pans.intersection(
                            COOKWARE_SUBSTITUTES.get(key, ())) and label not in missing:
                        missing.append(label)
        if not missing:
            return self.REASON
        return f"need a {' or '.join(missing)}, which My Kitchen doesn't list"

    def apply(self, meals, request) -> list:
        preferences = request.cooking_preferences
        if preferences is None or not (preferences.appliances or preferences.cookware):
            return meals
        return [meal for meal in meals
                if not missing_equipment(meal.get("equipment") or [],
                                         preferences.covered_appliances())
                and not missing_cookware(meal.get("equipment") or [], preferences.cookware)]
