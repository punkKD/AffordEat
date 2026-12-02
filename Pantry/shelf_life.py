from datetime import date, timedelta

# Rough shelf life for common foods, used to estimate an expiry date when the
# user doesn't enter one
# Days are the LOW end of each published range, so the app warns early rather than late.
# Sources: FDA Refrigerator & Freezer Storage Chart (FoodKeeper), University of Florida
# IFAS, UConn and University of Arkansas extension storage guides, NMSU Guide E-118.
# Real shelf life depends on freshness when bought and storage: always check look and smell.

FRIDGE = "Fridge"
ROOM = "Room temp"

# category -> {food name: (days, where to store)}
SHELF_LIFE = {
    "Fruits": {
        "strawberry": (2, FRIDGE),
        "raspberry": (2, FRIDGE),
        "blueberry": (3, FRIDGE),
        "banana": (3, ROOM),
        "avocado": (3, FRIDGE),       # once ripe
        "peach": (3, FRIDGE),
        "pear": (3, FRIDGE),
        "plum": (3, FRIDGE),
        "kiwi": (3, FRIDGE),
        "pineapple": (3, FRIDGE),
        "mango": (5, FRIDGE),
        "grape": (7, FRIDGE),
        "orange": (10, FRIDGE),
        "lemon": (10, FRIDGE),
        "lime": (10, FRIDGE),
        "apple": (21, FRIDGE),
    },
    "Vegetables": {
        "corn": (1, FRIDGE),
        "spinach": (2, FRIDGE),
        "bok choy": (2, FRIDGE),
        "mushroom": (2, FRIDGE),
        "kale": (3, FRIDGE),
        "broccoli": (3, FRIDGE),
        "bell pepper": (3, FRIDGE),
        "capsicum": (3, FRIDGE),
        "cucumber": (4, FRIDGE),
        "zucchini": (4, FRIDGE),
        "lettuce": (5, FRIDGE),
        "spring onion": (5, FRIDGE),
        "tomato": (5, ROOM),
        "cabbage": (7, FRIDGE),
        "cauliflower": (7, FRIDGE),
        "celery": (7, FRIDGE),
        "carrot": (14, FRIDGE),
        "potato": (14, ROOM),
        "onion": (30, ROOM),
    },
    "Meat, seafood & eggs": {
        "chicken": (1, FRIDGE),
        "minced meat": (1, FRIDGE),
        "fish": (1, FRIDGE),
        "prawn": (1, FRIDGE),
        "shrimp": (1, FRIDGE),
        "squid": (1, FRIDGE),
        "sausage": (1, FRIDGE),      # raw
        "beef": (3, FRIDGE),         # steaks, chops, roasts
        "pork": (3, FRIDGE),
        "lamb": (3, FRIDGE),
        "ham": (3, FRIDGE),          # slices
        "bacon": (7, FRIDGE),
        "egg": (21, FRIDGE),
    },
    "Others": {
        "leftovers": (3, FRIDGE),    # cooked meals
        "bread": (14, ROOM),
    },
}


# every food in one lookup, longest names first so "spring onion" is checked before "onion"
_ALL_FOODS = sorted(
    ((food, days, storage) for foods in SHELF_LIFE.values()
     for food, (days, storage) in foods.items()),
    key=lambda entry: len(entry[0]), reverse=True,
)


# "eggs" -> "egg", "tomatoes" -> "tomato", "berries" -> "berry"
def _singular(word):
    if word.endswith("ies"):
        return word[:-3] + "y"
    if word.endswith("oes"):
        return word[:-2]
    if word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word


# finds the shelf life entry for a pantry item name, e.g. "chicken breast" -> chicken
# returns (food, days, storage), or None if the food isn't in the table
def find_shelf_life(name: str) -> tuple[str, int, str] | None:
    words = [_singular(word) for word in name.strip().lower().replace("-", " ").split()]
    for food, days, storage in _ALL_FOODS:
        if all(part in words for part in food.split()):
            return food, days, storage
    return None


# estimated expiry date, or None if the food isn't in the table
def estimate_expiry(name: str, purchase_date=None) -> date | None:
    entry = find_shelf_life(name)
    if entry is None:
        return None
    purchase_date = purchase_date or date.today()
    return purchase_date + timedelta(days=entry[1])


# 1 -> "1 day", 3 -> "3 days", 14 -> "2 weeks", 30 -> "1 month"
def describe_days(days: int) -> str:
    if days >= 30:
        months = days // 30
        return f"{months} month" + ("s" if months > 1 else "")
    if days >= 14 and days % 7 == 0:
        return f"{days // 7} weeks"
    return f"{days} day" + ("s" if days > 1 else "")
