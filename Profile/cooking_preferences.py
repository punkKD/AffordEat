import re

from Meals.cooking_difficulty import LEVEL_NAMES
from Meals.recipe_levels import SPICE_NAMES

# kitchen appliances the user can say they have. Recipes are only suggested when every
# piece of equipment they need is covered (see Logic/appliance_rule.py).
# key: (name shown, equipment words that need it)
APPLIANCES = {
    "stovetop": ("Stovetop / hob", ("stove", "stovetop", "hob", "wok", "pot", "pan", "saucepan",
                                    "frying pan", "skillet", "stockpot", "claypot", "kettle")),
    "oven": ("Oven", ("oven", "baking tray", "baking dish", "roasting tin", "roasting pan",
                      "loaf tin", "cake tin", "casserole dish")),
    "microwave": ("Microwave", ("microwave",)),
    "rice_cooker": ("Rice cooker", ("rice cooker",)),
    "air_fryer": ("Air fryer", ("air fryer", "airfryer")),
    "blender": ("Blender / food processor", ("blender", "food processor", "chopper",
                                             "stick blender", "hand blender")),
    "steamer": ("Steamer", ("steamer", "steaming rack", "steam rack", "bamboo steamer")),
    "slow_cooker": ("Slow / pressure cooker", ("slow cooker", "pressure cooker",
                                               "instant pot", "multicooker", "multi-cooker")),
}
# equipment one appliance can stand in for, e.g. a steaming rack works in a wok on the stove
ALTERNATIVES = {"steamer": ("stovetop",), "slow_cooker": ("stovetop",)}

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
    # "instant pot" or "roasting pan" also match "pot"/"pan": they don't need a stove
    if found - {"stovetop"} and "stovetop" in found and not any(
            _contains(text, word) for word in ("wok", "stove", "hob", "saucepan", "frying pan")):
        found.discard("stovetop")
    return found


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
    def __init__(self, appliances=None, spice_tolerance=3, max_difficulty=3):
        appliances = list(appliances or [])
        unknown = [a for a in appliances if a not in APPLIANCES]
        if unknown:
            raise ValueError(f"Unknown appliance: {unknown[0]}")
        self.__appliances = [key for key in APPLIANCES if key in appliances]   # menu order
        if spice_tolerance not in SPICE_NAMES or isinstance(spice_tolerance, bool):
            raise ValueError("Spice tolerance must be 0 (none) to 3 (hot).")
        if max_difficulty not in LEVEL_NAMES or isinstance(max_difficulty, bool):
            raise ValueError("Cooking skill must be 1 (beginner) to 3 (confident).")
        self.__spice_tolerance = spice_tolerance
        self.__max_difficulty = max_difficulty
        # descriptions of the user's exact appliances from My Kitchen, for the AI only;
        # added for each plan (see Kitchen/appliance_store.py), never saved here
        self.__kitchen = []

    # a copy that also covers the appliance categories of the user's kitchen
    # (e.g. a convection microwave covers "oven") and describes each appliance
    def with_kitchen(self, categories, descriptions):
        copy = CookingPreferences(sorted(set(self.__appliances) | set(categories)),
                                  self.__spice_tolerance, self.__max_difficulty)
        copy.__kitchen = list(descriptions)
        return copy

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
        if self.__kitchen:
            prompt["kitchen"] = self.kitchen
        return prompt

    def to_dict(self):
        return {"appliances": self.appliances, "spice_tolerance": self.__spice_tolerance,
                "max_difficulty": self.__max_difficulty}

    @classmethod
    def from_dict(cls, data):
        data = data or {}
        return cls(data.get("appliances"), data.get("spice_tolerance", 3),
                   data.get("max_difficulty", 3))

    def __eq__(self, other):
        return isinstance(other, CookingPreferences) and self.to_dict() == other.to_dict()

    def __repr__(self):
        return f"CookingPreferences({self.to_dict()!r})"
