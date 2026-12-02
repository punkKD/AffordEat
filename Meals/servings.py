import math

# scales a recipe's ingredient amounts to another number of servings, e.g. 100 g rice
# for 1 becomes 200 g for 2. Only the amounts shown change: the recipe itself (and
# numbers written inside its steps) stay as they are

MIN_SERVINGS = 1
MAX_SERVINGS = 12

# things you count: shown as "1 pc", "½ pc", "3 pcs", never "0.5"
COUNT_UNITS = {"", "pc", "pcs", "piece", "pieces"}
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


# e.g. scaled_amount(100, "g", 2) -> "200 g", scaled_amount(0.5, "", 1) -> "½ pc";
# "" when the amount is unknown. factor 1 just formats the recipe's own amount
def scaled_amount(quantity, unit, factor=1) -> str:
    unit = (unit or "").strip()
    if quantity is None:
        return ""
    lowered = unit.lower()
    if lowered in UNSCALED_UNITS:
        return _join(format_number(quantity), unit)
    amount = quantity * factor
    if lowered in SPOON_UNITS:
        return _join(_fraction(amount), unit)
    if lowered in MEASURED_UNITS:
        return _join(format_number(_round_measure(amount, lowered) if factor != 1
                                   else amount), unit)
    # things you count (2 eggs, 1 onion): no 1.5 eggs. Halves stay only when the
    # recipe already used part of one (½ onion)
    if factor == 1:
        count = quantity
    elif float(quantity).is_integer():
        count = math.ceil(amount - 1e-9)
    else:
        count = math.ceil(amount * 2 - 1e-9) / 2
    if lowered in COUNT_UNITS:
        unit = "pc" if count <= 1 else "pcs"
    return _join(_fraction(count), unit)


def _round_measure(amount, unit):
    if unit in ("kg", "l"):
        return round(amount, 2)
    if amount < 10:
        return round(amount, 1)
    if amount < 100:
        return round(amount)
    return round(amount / 5) * 5          # 233 g -> 235 g


# any amount, e.g. a pantry quantity: "1½" for 1.5, but "0.3" stays as it is, since
# rounding it to a fraction would change the amount
def format_number(amount) -> str:
    if abs(amount * 4 - round(amount * 4)) < 1e-9 and amount > 0:
        return _fraction(amount)
    return f"{round(amount, 2):g}"


# an amount with its unit, as recipes show it: "½ kg", "2 pcs", "1½ tbsp"
def format_amount(quantity, unit) -> str:
    return scaled_amount(quantity, unit, 1)


def _fraction(amount):
    quarters = max(round(amount * 4) / 4, 0.25)
    whole, part = int(quarters), quarters - int(quarters)
    if part == 0:
        return f"{whole}"
    symbol = FRACTIONS[part]
    return f"{whole}{symbol}" if whole else symbol


def _join(number, unit):
    return f"{number} {unit}".strip()


_TYPED_FRACTIONS = {"¼": 0.25, "½": 0.5, "¾": 0.75, "⅓": 1 / 3, "⅔": 2 / 3}


# reads an amount the user typed: "2", "0.5", "½", "1½", "1 1/2" or "3/4".
# None for an empty box; ValueError for anything else
def parse_amount(text) -> float | None:
    text = " ".join(str(text or "").replace(",", ".").split())
    if not text:
        return None
    total = 0.0
    for part in text.replace("½", " ½").replace("¼", " ¼").replace("¾", " ¾").split():
        if part in _TYPED_FRACTIONS:
            total += _TYPED_FRACTIONS[part]
        elif "/" in part:
            top, _, bottom = part.partition("/")
            if not float(bottom):
                raise ValueError("Enter an amount above 0, e.g. 2, 0.5 or ½.")
            total += float(top) / float(bottom)
        else:
            total += float(part)
    if not 0 < total < 100000:
        raise ValueError("Enter an amount above 0, e.g. 2, 0.5 or ½.")
    return round(total, 3)
