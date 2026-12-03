import sqlite3

from Meals.nutrition import estimate
from Pantry.ingredient_name_matcher import IngredientNameMatcher


# what My Recipes filters and sorts by, for each recipe: difficulty, time, spice,
# advance prep, how many ingredients are already in the pantry and what the rest
# costs (the user's own prices where they corrected them). Used by the desktop
# My Recipes page and the web server, so both show the same numbers.
# Returns {recipe name in lower case: facts}
def _kcal(recipe):
    found = estimate(recipe)
    return round(found.kcal) if found else None


def work_out_facts(recipes, pantry_names=(), price_store=None) -> dict[str, dict]:
    pantry_names = list(pantry_names)
    dicts = [recipe.to_dict() for recipe in recipes]
    if price_store is not None:
        try:
            price_store.apply_to_meals(dicts)
        except sqlite3.Error:
            pass                      # the AI's estimates are still there
    facts = {}
    for recipe, data in zip(recipes, dicts):
        at_home = [name for name in recipe.ingredient_names()
                   if any(IngredientNameMatcher.same_ingredient(name, item)
                          for item in pantry_names)]
        to_buy = [item for item in data["ingredients"] if item["name"] not in at_home]
        facts[recipe.name.lower()] = {
            "name": recipe.name.lower(),
            "level": recipe.difficulty_rating()[0],
            "minutes": recipe.total_minutes or 0,
            "spice": recipe.spice_level or 0,
            "prep": recipe.advance_prep_minutes or 0,
            "kcal": _kcal(recipe),        # rough, per serving; None if unknown
            "pantry": len(at_home),
            "cost": round(sum(float(item.get("estimated_price_sgd") or 0)
                              for item in to_buy), 2),
        }
    return facts
