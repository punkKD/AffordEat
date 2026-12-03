from Pantry.ingredient_name_matcher import IngredientNameMatcher

# Which part of a supermarket an item is in, so the shopping list can be walked aisle by
# aisle (FairPrice, Giant and Sheng Siong are laid out roughly like this). Worked out on
# the device from the item's name, no AI. The longest name found wins, then the one
# nearest the end ("rice vinegar" is a sauce, "chicken stock" a dry good, "fish ball"
# frozen, "frozen peas" frozen).
#
# Sections in the order they're shown, each with the names that put an item there.
SECTIONS = {
    "produce": ("Fruit & vegetables", (
        "vegetable", "veg", "bok choy", "pak choy", "pak choi", "choy sum", "kai lan",
        "kailan", "chinese broccoli", "cabbage", "napa cabbage", "spinach", "kangkong",
        "lettuce", "broccoli", "cauliflower", "carrot", "onion", "red onion", "shallot",
        "spring onion", "scallion", "green onion", "garlic", "ginger", "galangal",
        "lemongrass", "chilli", "chili", "chilli padi", "chilli pepper", "tomato",
        "cherry tomato", "cucumber", "bell pepper", "capsicum", "green bean", "long bean",
        "french bean", "corn", "sweet corn", "mushroom", "shiitake", "enoki", "oyster mushroom",
        "eggplant", "brinjal", "aubergine", "bean sprout", "beansprout", "tau geh", "pumpkin",
        "zucchini", "potato", "sweet potato", "yam", "radish", "daikon", "celery", "leek",
        "okra", "lady finger", "bitter gourd", "luffa", "coriander", "cilantro", "basil",
        "thai basil", "mint", "parsley", "curry leaf", "pandan", "lime leaf", "herb",
        "lemon", "lime", "calamansi", "banana", "apple", "orange", "pear", "mango",
        "pineapple", "papaya", "grape", "avocado", "fruit", "salad", "sweet potato leaf",
        "xiao bai cai", "nai bai", "romaine", "kale", "asparagus", "snow pea", "sugar snap pea",
    )),
    "meat": ("Meat & seafood", (
        "chicken", "chicken breast", "chicken thigh", "chicken wing", "drumstick",
        "chicken drumstick", "whole chicken", "minced chicken", "ground chicken", "pork",
        "pork belly", "pork chop", "pork rib", "spare rib", "minced pork", "ground pork",
        "mince pork", "pork collar", "pork shoulder", "beef", "minced beef", "ground beef",
        "beef slice", "steak", "lamb", "mutton", "duck", "minced meat", "meat", "fish",
        "white fish", "fish fillet", "fish head", "cod", "salmon", "mackerel", "tilapia",
        "batang", "pomfret", "seabass", "sea bass", "snapper", "dory", "prawn", "shrimp",
        "squid", "sotong", "octopus", "crab", "clam", "lala", "mussel", "oyster", "scallop",
        "seafood", "cockle", "liver",
    )),
    "chilled": ("Eggs, tofu & chilled", (
        "egg", "salted egg", "century egg", "tofu", "silken tofu", "firm tofu", "egg tofu",
        "tau kwa", "taukwa", "tau pok", "beancurd", "bean curd", "tempeh", "milk", "fresh milk",
        "yogurt", "yoghurt", "cream", "cooking cream", "whipping cream", "butter", "cheese",
        "cheddar", "cheddar cheese", "mozzarella", "mozzarella cheese", "parmesan",
        "parmesan cheese", "cream cheese", "kimchi", "fresh noodle", "yellow noodle", "mee",
        "kway teow", "hor fun", "udon", "ramen noodle", "wanton wrapper", "dumpling wrapper",
        "ham", "bacon", "sausage", "fresh yellow noodle", "laksa noodle", "thick bee hoon",
    )),
    "frozen": ("Frozen", (
        "frozen", "fish ball", "fish cake", "crab stick", "meatball", "nugget", "dumpling",
        "gyoza", "frozen pea", "frozen vegetable", "frozen prawn", "ice cream", "pea",
        "edamame", "frozen mixed vegetable", "fish tofu", "prata",
    )),
    "bakery": ("Bread & bakery", (
        "bread", "wholemeal bread", "white bread", "bun", "tortilla", "wrap", "pita",
        "baguette", "bagel", "croissant", "breadcrumb", "panko",
    )),
    "dry": ("Rice, noodles & dry goods", (
        "rice", "jasmine rice", "brown rice", "basmati rice", "glutinous rice", "noodle",
        "egg noodle", "instant noodle", "rice noodle", "bee hoon", "vermicelli", "glass noodle",
        "tang hoon", "mee sua", "pasta", "spaghetti", "macaroni", "penne", "oat", "oatmeal",
        "flour", "plain flour", "cornstarch", "corn starch", "corn flour", "tapioca starch",
        "potato starch", "sugar", "brown sugar", "rock sugar", "palm sugar", "gula melaka",
        "honey", "salt", "stock cube", "chicken stock", "vegetable stock", "stock", "broth",
        "bouillon", "chickpea", "lentil", "red bean", "mung bean", "black bean", "bean",
        "peanut", "cashew", "almond", "nut", "sesame seed", "seed", "dried shrimp",
        "dried anchovy", "ikan bilis", "dried mushroom", "dried chilli", "red date",
        "goji", "wolfberry", "cereal", "agar agar", "gelatin", "baking powder", "baking soda",
        "yeast", "cocoa", "raisin", "coconut", "desiccated coconut",
    )),
    "cans": ("Canned & jars", (
        "can", "canned", "tin", "baked bean", "luncheon meat", "spam", "tuna", "sardine",
        "canned tuna", "canned sardine", "coconut milk", "coconut cream", "evaporated milk",
        "condensed milk", "tomato paste", "tomato puree", "canned tomato", "chopped tomato",
        "peanut butter", "jam", "pickle", "preserved vegetable", "chai poh", "mui choy",
        "canned corn", "creamed corn", "canned mushroom", "olive", "kaya",
    )),
    "sauces": ("Sauces, oil & spices", (
        "oil", "cooking oil", "vegetable oil", "olive oil", "sesame oil", "canola oil",
        "sunflower oil", "peanut oil", "soy sauce", "light soy sauce", "dark soy sauce",
        "oyster sauce", "fish sauce", "hoisin sauce", "ketchup", "tomato sauce", "chilli sauce",
        "chili sauce", "sweet chilli sauce", "sambal", "belacan", "shrimp paste",
        "mayonnaise", "mustard", "vinegar", "rice vinegar", "black vinegar", "cooking wine",
        "shaoxing wine", "hua tiao wine", "mirin", "sake", "miso", "gochujang", "doubanjiang",
        "bean paste", "curry paste", "laksa paste", "rendang paste", "sauce", "paste",
        "seasoning", "pepper", "black pepper", "white pepper", "garlic powder",
        "onion powder", "chilli powder", "chilli flake", "paprika", "cumin", "turmeric",
        "coriander powder", "curry powder", "five spice", "star anise", "cinnamon", "clove",
        "cardamom", "bay leaf", "spice", "msg", "chicken powder", "mushroom seasoning",
        "sesame paste", "dressing", "worcestershire sauce", "sriracha",
    )),
    "drinks": ("Drinks", (
        "juice", "soft drink", "soda", "tea", "coffee", "milo", "drink", "soya bean milk",
        "soy milk", "oat milk", "almond milk", "mineral water", "beer",
    )),
}
OTHER = "other"
OTHER_NAME = "Other"
ORDER = list(SECTIONS) + [OTHER]

# a few names that look like one thing but are another: "garlic powder" is a spice, not
# garlic, "sweet potato leaf" a vegetable (already longest-first), "coconut milk" a can
_KEYS = {}
for _section, (_title, _names) in SECTIONS.items():
    for _name in _names:
        _KEYS.setdefault(IngredientNameMatcher.normalise(_name), _section)


def section_name(section: str) -> str:
    return SECTIONS[section][0] if section in SECTIONS else OTHER_NAME


# the section for an item, e.g. "Light Soy Sauce" -> "sauces", "Kailan" -> "produce"
def section_of(name) -> str:
    words = IngredientNameMatcher.normalise(str(name or "")).split()
    best = None
    for start in range(len(words)):
        for end in range(start + 1, len(words) + 1):
            section = _KEYS.get(" ".join(words[start:end]))
            if section is not None:
                found = (end - start, end, section)
                best = found if best is None or found[:2] > best[:2] else best
    # a word like "frozen" or "canned" anywhere decides the aisle
    for word, section in (("frozen", "frozen"), ("canned", "cans"), ("can", "cans"),
                          ("tin", "cans"), ("dried", "dry")):
        if word in words and not (best and best[0] > 1 and best[2] == section):
            return section
    return best[2] if best else OTHER


# items grouped by section, in the order of the shop: [(section, [items])], empty ones left
# out; within a section, in the order given
def group(items, name_of=lambda item: item.name):
    found = {}
    for item in items:
        found.setdefault(section_of(name_of(item)), []).append(item)
    return [(section, found[section]) for section in ORDER if section in found]


# the list as plain text to send to someone, e.g. in a family chat. Only what's still to
# buy, unless everything has been bought. price_of(item) gives the price shown
def share_text(items, bought=(), *, title="Shopping list", name_of=lambda item: item.name,
               product_of=lambda item: item.product,
               price_of=lambda item: item.estimated_price_sgd) -> str:
    bought = set(bought)
    left = [item for item in items if name_of(item) not in bought] or list(items)
    lines = [f"🛒 {title}"]
    total = 0.0
    for section, members in group(left, name_of):
        lines += ["", section_name(section).upper()]
        for item in members:
            name = " ".join(w[:1].upper() + w[1:] for w in str(name_of(item)).split())
            product = str(product_of(item) or "").strip()
            price = price_of(item) or 0
            total += price
            detail = f" ({product})" if product and product.lower() != name.lower() else ""
            lines.append(f"☐ {name}{detail} · ${price:.2f}")
    count = len(left)
    lines += ["", f"{count} item{'s' if count != 1 else ''}, about ${total:.2f}"]
    if len(left) < len(items):
        done = len(items) - len(left)
        lines[-1] += f" ({done} already bought)"
    return "\n".join(lines)


# the longest food name the sections know inside a product's name, e.g. "Songhe Thai Hom
# Mali Jasmine Rice 5kg" -> "jasmine rice"; None when there isn't one. For barcodes
_NAMES = {IngredientNameMatcher.normalise(name) for _title, names in SECTIONS.values()
          for name in names} - {"can", "canned", "tin", "frozen", "drink", "sauce", "paste",
                                "seasoning", "spice", "herb", "fruit", "salad", "meat",
                                "seafood", "vegetable", "veg", "nut", "seed", "bean"}


def known_food(text) -> str | None:
    words = IngredientNameMatcher.normalise(str(text or "")).split()
    best = None
    for start in range(len(words)):
        for end in range(start + 1, len(words) + 1):
            phrase = " ".join(words[start:end])
            if phrase in _NAMES:
                found = (end - start, end, phrase)
                best = found if best is None or found[:2] > best[:2] else best
    return best[2] if best else None
