import re

from Kitchen import features as feature_list
from Meals.cooking_difficulty import LEVEL_NAMES
from Meals.recipe_levels import SPICE_NAMES

# kitchen appliances the user can say they have: heat sources and machines. Recipes
# are only suggested when every piece of equipment they need is covered
# (see Logic/appliance_rule.py). key: (name shown, equipment words that need it).
# Cookware words are listed too, because a wok or a pot needs a stove
APPLIANCES = {
    "stovetop": ("Stovetop / hob", ("stove", "stovetop", "hob", "wok", "pot", "pan", "saucepan",
                                    "frying pan", "skillet", "stockpot", "claypot", "kettle",
                                    "steaming rack", "steam rack", "steamer basket",
                                    "bamboo steamer")),
    "oven": ("Oven", ("oven", "baking tray", "baking dish", "roasting tin", "roasting pan",
                      "loaf tin", "cake tin", "casserole dish")),
    "microwave": ("Microwave", ("microwave",)),
    "rice_cooker": ("Rice cooker", ("rice cooker",)),
    "air_fryer": ("Air fryer", ("air fryer", "airfryer")),
    "blender": ("Blender / food processor", ("blender", "food processor", "chopper",
                                             "stick blender", "hand blender")),
    "steamer": ("Electric steamer", ("steamer", "electric steamer")),
    "slow_cooker": ("Slow / pressure cooker", ("slow cooker", "pressure cooker",
                                               "instant pot", "multicooker", "multi-cooker")),
}
# equipment one appliance can stand in for, e.g. a steaming rack works in a wok on the stove
ALTERNATIVES = {"steamer": ("stovetop",), "slow_cooker": ("stovetop",)}

# pots, pans and trays: what goes on or in the appliances. Only checked once the user
# has picked some, like appliances. key: (name shown, equipment words that need it)
COOKWARE = {
    "pot": ("Pot / saucepan", ("pot", "saucepan", "stockpot", "soup pot")),
    "frying_pan": ("Frying pan", ("frying pan", "skillet", "pan", "non-stick pan")),
    "wok": ("Wok", ("wok",)),
    "baking_tray": ("Baking tray / dish", ("baking tray", "baking dish", "baking pan",
                                           "sheet pan", "roasting tin", "roasting pan",
                                           "loaf tin", "cake tin", "casserole dish")),
    "steaming_rack": ("Steaming rack", ("steaming rack", "steam rack", "steamer basket",
                                        "bamboo steamer")),
    "claypot": ("Claypot", ("claypot", "clay pot")),
}
# cookware that can stand in for another, e.g. a frying pan for a wok
COOKWARE_SUBSTITUTES = {"wok": ("frying_pan",), "frying_pan": ("wok",),
                        "claypot": ("pot",), "pot": ("claypot",)}

SKILL_DESCRIPTIONS = {
    1: "Beginner: simple techniques and easy ingredients only",
    2: "Home cook: comfortable with searing, braising and folding dumplings",
    3: "Confident: deep-frying, rempah, pastry and whole fish are fine",
}
SPICE_DESCRIPTIONS = {
    0: "No chilli at all",
    1: "A little heat, e.g. a mild curry",
    2: "Medium, e.g. sambal on the side",
    3: "Hot is fine, e.g. mala or a fiery sambal",
}


def _contains(text, phrase):
    return re.search(rf"(?<!\w){re.escape(phrase)}s?(?!\w)", text) is not None


# the appliance keys a piece of equipment needs, e.g. "wok" -> {"stovetop"},
# "steamer" -> {"steamer"}; nothing for hand tools such as "knife" or "bowl"
def appliances_needed(equipment_name):
    text = " ".join(str(equipment_name).lower().replace("-", " ").split())
    found = set()
    for key, (_, words) in APPLIANCES.items():
        if any(_contains(text, word.replace("-", " ")) for word in words):
            found.add(key)
    # a bamboo steamer or steaming rack goes in a wok or pot, not an electric steamer
    if "steamer" in found and any(_contains(text, word)
                                  for word in COOKWARE["steaming_rack"][1]):
        found.discard("steamer")
    # "instant pot" or "roasting pan" also match "pot"/"pan": they don't need a stove
    if found - {"stovetop"} and "stovetop" in found and not any(
            _contains(text, word) for word in ("wok", "stove", "hob", "saucepan", "frying pan")):
        found.discard("stovetop")
    return found


# the cookware keys a piece of equipment needs, e.g. "wok" -> {"wok"}; nothing for
# appliances ("rice cooker") or hand tools ("knife")
def cookware_needed(equipment_name):
    text = " ".join(str(equipment_name).lower().replace("-", " ").split())
    found = {key for key, (_, words) in COOKWARE.items()
             if any(_contains(text, word.replace("-", " ")) for word in words)}
    # a "roasting pan" is a tray, a "clay pot" isn't also a pot
    if "baking_tray" in found:
        found -= {"frying_pan", "pot"}
    if "claypot" in found:
        found.discard("pot")
    # the pot of an instant pot or rice cooker comes with the appliance
    if found & {"pot", "frying_pan"} and appliances_needed(text) - {"stovetop"}:
        found -= {"pot", "frying_pan"}
    return found


# the equipment in a recipe that the user's cookware can't cover, e.g. ["wok"] when
# they have neither a wok nor a frying pan
def missing_cookware(equipment, cookware):
    if not cookware:
        return []
    have = set(cookware)
    missing = []
    for item in equipment:
        for key in cookware_needed(item):
            if key not in have and not have.intersection(COOKWARE_SUBSTITUTES.get(key, ())):
                missing.append(item)
                break
    return missing


# the equipment in a recipe that the user's appliances can't cover, e.g. ["oven"]
def missing_equipment(equipment, appliances):
    if not appliances:
        return []
    have = set(appliances)
    missing = []
    for item in equipment:
        for key in appliances_needed(item):
            if key not in have and not have.intersection(ALTERNATIVES.get(key, ())):
                missing.append(item)
                break
    return missing


# what the user can cook with and how far they want to go: appliances they own,
# how much chilli they enjoy and the hardest recipes they are happy to try.
# An empty appliance list means "not set", so nothing is filtered out by equipment
class CookingPreferences:
    def __init__(self, appliances=None, spice_tolerance=3, max_difficulty=3, cookware=None,
                 abilities=None):
        appliances = list(appliances or [])
        unknown = [a for a in appliances if a not in APPLIANCES]
        if unknown:
            raise ValueError(f"Unknown appliance: {unknown[0]}")
        self.__appliances = [key for key in APPLIANCES if key in appliances]   # menu order
        cookware = list(cookware or [])
        unknown = [c for c in cookware if c not in COOKWARE]
        if unknown:
            raise ValueError(f"Unknown cookware: {unknown[0]}")
        self.__cookware = [key for key in COOKWARE if key in cookware]
        if spice_tolerance not in SPICE_NAMES or isinstance(spice_tolerance, bool):
            raise ValueError("Spice tolerance must be 0 (none) to 3 (hot).")
        if max_difficulty not in LEVEL_NAMES or isinstance(max_difficulty, bool):
            raise ValueError("Cooking skill must be 1 (beginner) to 3 (confident).")
        self.__spice_tolerance = spice_tolerance
        self.__max_difficulty = max_difficulty
        # what the user says their appliances can also do, e.g. {"air_fryer": ["bake"]}:
        # an air fryer that bakes then counts as an oven. Kept for unticked appliances
        # too (ticking it again brings them back), but only ticked ones count
        self.__abilities = {}
        for key, features in dict(abilities or {}).items():
            if key not in APPLIANCES:
                raise ValueError(f"Unknown appliance: {key}")
            chosen = [f for f in feature_list.clean(features)
                      if f in feature_list.extra_choices(key)]
            if chosen:
                self.__abilities[key] = chosen
        # descriptions of the user's exact appliances from My Kitchen, for the AI only;
        # added for each plan (see Kitchen/appliance_store.py), never saved here
        self.__kitchen = []

    # a copy that also covers the appliance categories of the user's kitchen
    # (e.g. a convection microwave covers "oven") and describes each appliance
    def with_kitchen(self, categories, descriptions):
        copy = CookingPreferences(sorted(set(self.__appliances) | set(categories)),
                                  self.__spice_tolerance, self.__max_difficulty, self.__cookware,
                                  self.__abilities)
        copy.__kitchen = list(descriptions)
        return copy

    # a copy with some settings changed, e.g. with_changes(spice_tolerance=1)
    def with_changes(self, **changes):
        settings = {"appliances": self.__appliances, "spice_tolerance": self.__spice_tolerance,
                    "max_difficulty": self.__max_difficulty, "cookware": self.__cookware,
                    "abilities": self.__abilities}
        unknown = set(changes) - set(settings)
        if unknown:
            raise TypeError(f"Unknown setting: {sorted(unknown)[0]}")
        settings.update(changes)
        copy = CookingPreferences(**settings)
        copy.__kitchen = list(self.__kitchen)
        return copy

    @property
    def abilities(self):
        return {key: list(features) for key, features in self.__abilities.items()}

    # the kinds of appliance the user's kitchen covers: what they ticked, plus what
    # those can also do, e.g. a ticked air fryer that bakes also covers "oven"
    def covered_appliances(self):
        covered = set(self.__appliances)
        for key in self.__appliances:
            covered |= feature_list.categories(self.__abilities.get(key, []))
        return covered

    # e.g. ["Air fryer: can also bake, steam"], for ticked appliances only
    def describe_abilities(self):
        return [f"{APPLIANCES[key][0]}: can also "
                + ", ".join(feature_list.label(f).lower() for f in self.__abilities[key])
                for key in self.__appliances if self.__abilities.get(key)]

    @property
    def cookware(self):
        return list(self.__cookware)

    @property
    def kitchen(self):
        return list(self.__kitchen)

    @property
    def appliances(self):
        return list(self.__appliances)

    @property
    def spice_tolerance(self):
        return self.__spice_tolerance

    @property
    def max_difficulty(self):
        return self.__max_difficulty

    def describe_appliances(self):
        return ", ".join(APPLIANCES[key][0] for key in self.__appliances) or "Not set (any)"

    def describe_cookware(self):
        return ", ".join(COOKWARE[key][0] for key in self.__cookware) or "Not set (any)"

    def describe_spice(self):
        return f"{SPICE_NAMES[self.__spice_tolerance]} ({SPICE_DESCRIPTIONS[self.__spice_tolerance]})"

    def describe_skill(self):
        return SKILL_DESCRIPTIONS[self.__max_difficulty]

    # what the AI is told, so it suggests recipes the user can actually make
    def to_prompt(self):
        prompt = {
            "appliances_available": ([APPLIANCES[key][0] for key in self.__appliances]
                                     or "not specified: assume a basic stovetop kitchen"),
            "spice_tolerance": f"{self.__spice_tolerance} ({SPICE_NAMES[self.__spice_tolerance]})",
            "max_difficulty": f"{self.__max_difficulty} ({LEVEL_NAMES[self.__max_difficulty]})",
        }
        if self.__cookware:
            prompt["cookware_available"] = [COOKWARE[key][0] for key in self.__cookware]
        if self.describe_abilities():
            prompt["appliance_abilities"] = self.describe_abilities()   # the user's word
        if self.__kitchen:
            prompt["kitchen"] = self.kitchen
        return prompt

    def to_dict(self):
        return {"appliances": self.appliances, "spice_tolerance": self.__spice_tolerance,
                "max_difficulty": self.__max_difficulty, "cookware": self.cookware,
                "abilities": self.abilities}

    @classmethod
    def from_dict(cls, data):
        data = data or {}
        return cls(data.get("appliances"), data.get("spice_tolerance", 3),
                   data.get("max_difficulty", 3), data.get("cookware"),
                   data.get("abilities"))

    def __eq__(self, other):
        return isinstance(other, CookingPreferences) and self.to_dict() == other.to_dict()

    def __repr__(self):
        return f"CookingPreferences({self.to_dict()!r})"
