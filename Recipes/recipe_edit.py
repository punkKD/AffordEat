from Meals.ingredient import Ingredient
from Meals.meal import Meal
from Meals.servings import MAX_SERVINGS, MIN_SERVINGS, format_number, parse_amount
from Profile.cooking_preferences import (APPLIANCES, COOKWARE, appliances_needed,
                                         cookware_needed)

# What the recipe editor needs on both the desktop (GUI/components/recipe_editor.py) and
# the phone (server/recipe_routes.py): turning a recipe's equipment into the My Kitchen
# pills and back, and checking what the user typed before it becomes a Meal.

UNITS = ["pcs", "g", "kg", "ml", "l", "tsp", "tbsp", "cup", "cloves", "slices", "pinch"]
GROUPS = (("appliance", APPLIANCES), ("cookware", COOKWARE))
MAX_PRICE = 500


# the pills a piece of equipment needs, e.g. "wok" -> {("appliance", "stovetop"),
# ("cookware", "wok")}; empty for something My Kitchen doesn't list, e.g. "knife"
def equipment_needs(item) -> set[tuple[str, str]]:
    return ({("appliance", key) for key in appliances_needed(item)}
            | {("cookware", key) for key in cookware_needed(item)})


# a wok needs a stove, a baking tray an oven: the pills to tick with a cookware pill
def heat_source(cookware_key) -> set[tuple[str, str]]:
    return equipment_needs(COOKWARE[cookware_key][1][0])


# a recipe's equipment as pills: (words, ticked, others). words keeps the recipe's own
# word with the pills it ticked, so "wok" stays "wok" when saved again
def split_equipment(equipment):
    words, ticked, others = [], set(), []
    for item in equipment:
        item = " ".join(str(item).split())
        if not item:
            continue
        needs = equipment_needs(item)
        if needs:
            words.append((item, needs))
            ticked |= needs
        elif item.lower() not in {other.lower() for other in others}:
            others.append(item[:1].upper() + item[1:])
    return words, ticked, others


# back to a list: the recipe's own words where their pills are still ticked, the usual
# name for a pill ticked in the editor (cookware first, as a wok already says "stove"),
# then the other equipment
def join_equipment(words, ticked, others) -> list[str]:
    ticked = set(ticked)
    result, covered = [], set()
    for word, needs in words:
        if needs and set(needs) <= ticked:
            result.append(word)
            covered |= set(needs)
    for group, items in reversed(GROUPS):
        for key, (_name, names) in items.items():
            if (group, key) in ticked and (group, key) not in covered:
                result.append(names[0])
                covered |= equipment_needs(names[0])
    result += [" ".join(str(other).split()) for other in others]
    seen, unique = set(), []
    for item in result:
        if item and item.lower() not in seen:
            seen.add(item.lower())
            unique.append(item)
    return unique


# one ingredient as the editor shows it (amount and price as text)
def ingredient_fields(ingredient) -> dict:
    return {"name": ingredient.name,
            "amount": format_number(ingredient.quantity) if ingredient.quantity else "",
            "unit": ingredient.unit or "pcs",
            "product": ingredient.product or "",
            "price": f"{ingredient.estimated_price_sgd:.2f}"
            if ingredient.estimated_price_sgd else "",
            "agar_agar": bool(ingredient.agar_agar)}


def _blank(row) -> bool:
    return not any(str(row.get(key) or "").strip()
                   for key in ("name", "amount", "product", "price"))


# one typed ingredient row -> (Ingredient, None) or (None, what's wrong)
def read_ingredient(row):
    name = " ".join(str(row.get("name") or "").split()).lower()
    try:
        quantity = parse_amount(row.get("amount"))
        amount_ok = True
    except ValueError:
        quantity, amount_ok = None, False
    try:
        price = float(str(row.get("price") or "").replace("$", "").strip())
        price_ok = 0 < price <= MAX_PRICE
    except ValueError:
        price, price_ok = 0, False
    missing = [what for what, ok in (("a name", bool(name)), ("a valid amount", amount_ok),
                                     ("its price", price_ok)) if not ok]
    if missing:
        return None, missing
    unit = " ".join(str(row.get("unit") or "").split()) if quantity is not None else ""
    return Ingredient(name, " ".join(str(row.get("product") or "").split()), round(price, 2),
                      quantity=quantity, unit=unit,
                      agar_agar=bool(row.get("agar_agar"))), None


# what the user typed -> Meal. Raises ValueError("Please add ...") naming every problem.
# original: the recipe being edited, which keeps its advance prep and techniques
def build_meal(fields, equipment, original=None) -> Meal:
    problems = []
    name = " ".join(str(fields.get("name") or "").split())
    if not name:
        problems.append("a name")
    ingredients = []
    for number, row in enumerate(fields.get("ingredients") or [], start=1):
        if _blank(row):
            continue
        ingredient, missing = read_ingredient(row)
        if ingredient is None:
            problems.append(f"ingredient {number}'s " + " and ".join(
                what.removeprefix("a ").removeprefix("its ") for what in missing))
        else:
            ingredients.append(ingredient)
    if not ingredients and not any(p.startswith("ingredient") for p in problems):
        problems.append("at least one ingredient")
    steps = [" ".join(str(step).split()) for step in fields.get("steps") or []]
    steps = [step for step in steps if step]
    if not steps:
        problems.append("at least one step")
    if problems:
        raise ValueError("Please add " + ", ".join(problems) + ".")

    def whole(key, low, high, default):
        try:
            return max(low, min(high, int(fields.get(key) or default)))
        except (TypeError, ValueError):
            return default

    difficulty = whole("difficulty", 0, 3, 0)
    return Meal(
        name, ingredients,
        servings=whole("servings", MIN_SERVINGS, MAX_SERVINGS, 1),
        total_minutes=whole("total_minutes", 0, 600, 0),
        advance_prep_minutes=original.advance_prep_minutes if original else 0,
        advance_prep_note=original.advance_prep_note if original else "",
        steps=steps, equipment=list(equipment),
        techniques=list(original.techniques) if original else [],
        difficulty=difficulty or None,
        spice_level=whole("spice_level", 0, 3, 0))
