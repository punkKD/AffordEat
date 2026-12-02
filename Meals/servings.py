import math

# scales a recipe's ingredient amounts to another number of servings, e.g. 100 g rice
# for 1 becomes 200 g for 2. Only the amounts shown change: the recipe itself (and
# numbers written inside its steps) stay as they are

MIN_SERVINGS = 1
MAX_SERVINGS = 12

# amounts you don't measure, so they never scale
UNSCALED_UNITS = {"pinch", "pinches", "dash", "dashes", "to taste", "sprig", "sprigs"}
# spoon and cup amounts are shown as kitchen fractions
SPOON_UNITS = {"tsp", "tbsp", "cup", "cups", "teaspoon", "teaspoons", "tablespoon",
               "tablespoons"}
# weights and volumes are rounded to sensible steps
MEASURED_UNITS = {"g", "kg", "ml", "l"}

FRACTIONS = {0.25: "¼", 0.5: "½", 0.75: "¾"}


def scale_factor(original_servings, servings):
    original = original_servings if original_servings and original_servings > 0 else 1
    return servings / original


# e.g. scaled_amount(100, "g", 2) -> "200 g"; "" when the amount is unknown
def scaled_amount(quantity, unit, factor) -> str:
    unit = (unit or "").strip()
    if quantity is None:
        return ""
    if factor == 1 or unit.lower() in UNSCALED_UNITS:
        return _join(f"{quantity:g}", unit)
    amount = quantity * factor
    lowered = unit.lower()
    if lowered in SPOON_UNITS:
        return _join(_fraction(amount), unit)
    if lowered in MEASURED_UNITS:
        return _join(f"{_round_measure(amount, lowered):g}", unit)
    # things you count (2 eggs, 1 onion): no 1.5 eggs. Halves stay only when the
    # recipe already used part of one (½ onion)
    if float(quantity).is_integer():
        return _join(f"{math.ceil(amount - 1e-9):g}", unit)
    return _join(_fraction(math.ceil(amount * 2 - 1e-9) / 2), unit)


def _round_measure(amount, unit):
    if unit in ("kg", "l"):
        return round(amount, 2)
    if amount < 10:
        return round(amount, 1)
    if amount < 100:
        return round(amount)
    return round(amount / 5) * 5          # 233 g -> 235 g


def _fraction(amount):
    quarters = max(round(amount * 4) / 4, 0.25)
    whole, part = int(quarters), quarters - int(quarters)
    if part == 0:
        return f"{whole}"
    symbol = FRACTIONS[part]
    return f"{whole}{symbol}" if whole else symbol


def _join(number, unit):
    return f"{number} {unit}".strip()
