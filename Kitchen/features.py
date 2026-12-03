# what an appliance can do. Every appliance in "My Kitchen" is described with these
# features, in two tiers:
#   best_for  what it is designed for and does well (e.g. a rice cooker: cook rice)
#   can_do    what it can also do, less well (e.g. a rice cooker: steam, make porridge)
# Each feature covers one appliance category used by the appliance rule
# (Profile/cooking_preferences.py APPLIANCES), so a convection microwave that can bake
# also counts as an oven.

# key: (name shown, appliance category it covers or None)
FEATURES = {
    "boil": ("Boil / simmer", "stovetop"),
    "stir_fry": ("Stir-fry", "stovetop"),
    "pan_fry": ("Pan-fry / sear", "stovetop"),
    "deep_fry": ("Deep-fry", "stovetop"),
    "saute": ("Sauté", "stovetop"),
    "bake": ("Bake", "oven"),
    "roast": ("Roast", "oven"),
    "grill": ("Grill / broil", "oven"),
    "toast": ("Toast", None),
    "air_fry": ("Air-fry", "air_fryer"),
    "microwave": ("Microwave", "microwave"),
    "reheat": ("Reheat", None),
    "defrost": ("Defrost", None),
    "steam": ("Steam", "steamer"),
    "cook_rice": ("Cook rice", "rice_cooker"),
    "porridge": ("Porridge / congee", None),
    "pressure_cook": ("Pressure cook", "slow_cooker"),
    "slow_cook": ("Slow cook", "slow_cooker"),
    "blend": ("Blend", "blender"),
    "chop": ("Chop / grind", "blender"),
    "knead": ("Knead dough", None),
    "ferment": ("Yoghurt / ferment", None),
    "sous_vide": ("Sous-vide", None),
    "dehydrate": ("Dehydrate", None),
    "keep_warm": ("Keep warm", None),
}

# kinds of appliance the user can add; "other_appliance" is a machine we don't list
# (e.g. a bread maker), "other" is other equipment (e.g. a mortar and pestle)
KINDS = {
    "stovetop": "Stovetop / hob",
    "oven": "Oven",
    "microwave": "Microwave",
    "rice_cooker": "Rice cooker",
    "air_fryer": "Air fryer",
    "blender": "Blender / food processor",
    "steamer": "Electric steamer",
    "slow_cooker": "Slow / pressure cooker",
    "other_appliance": "Other appliance",
    "other": "Other equipment",
}
OTHER_KINDS = ("other_appliance", "other")

# what a plain appliance (no brand or model given) is assumed to do
DEFAULT_FEATURES = {
    "stovetop": (["boil", "stir_fry", "pan_fry", "saute"], ["deep_fry", "steam"]),
    "oven": (["bake", "roast"], ["grill", "reheat"]),
    "microwave": (["microwave", "reheat", "defrost"], ["steam"]),
    "rice_cooker": (["cook_rice", "keep_warm"], ["steam", "porridge"]),
    "air_fryer": (["air_fry"], ["roast", "bake", "reheat"]),
    "blender": (["blend", "chop"], []),
    "steamer": (["steam"], ["reheat"]),
    "slow_cooker": (["slow_cook"], ["keep_warm"]),
    "other_appliance": ([], []),
    "other": ([], []),
}


def clean(features):
    """Known feature keys only, no repeats, in vocabulary order."""
    wanted = {str(feature).strip().lower().replace(" ", "_").replace("-", "_")
              for feature in features or []}
    return [key for key in FEATURES if key in wanted]


def label(feature):
    return FEATURES[feature][0]


# the abilities worth adding to an appliance: the ones that let it stand in for
# another kind of appliance in meal plans, e.g. an air fryer that can "bake" counts as
# an oven. (What it does anyway, like an air fryer's "air-fry", isn't offered)
def extra_choices(kind):
    return [key for key, (_name, covers) in FEATURES.items() if covers and covers != kind]


# the extra abilities this kind of appliance often has, suggested first,
# e.g. an air fryer: roast, bake
def usually_can(kind):
    best, can = DEFAULT_FEATURES.get(kind, ([], []))
    choices = extra_choices(kind)
    return [f for f in clean(best + can) if f in choices]


def categories(features):
    """The appliance categories these features cover, e.g. ["bake"] -> {"oven"}."""
    return {FEATURES[f][1] for f in features if f in FEATURES and FEATURES[f][1]}
