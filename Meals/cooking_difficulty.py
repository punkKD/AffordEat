import re

# How hard a recipe is for a beginner, judged by its HARDEST technique or ingredient,
# not by how many there are: one deep-fry makes a recipe harder than ten easy steps.
#   1 Easy    a beginner can do it first time
#   2 Medium  needs some practice or attention to timing and doneness
#   3 Hard    needs experience: precise temperature, tricky handling or prep skills
LEVEL_NAMES = {1: "Easy", 2: "Medium", 3: "Hard"}
LEVEL_DESCRIPTIONS = {
    1: "Beginner-friendly: simple techniques and easy-to-handle ingredients.",
    2: "Some practice helps: timing, doneness or more careful handling.",
    3: "For confident cooks: precise temperatures or tricky preparation.",
}

# (words that identify it, level, why it is that hard for a beginner).
# The steps are searched too, so each phrase must only mean the technique:
# "reduce the sauce", not "reduce" (which also matches "reduce the heat")
TECHNIQUES = (
    # --- 1: easy ---
    (("boil", "simmer"), 1, "Boiling and simmering only need a pot and a timer."),
    (("steam",), 1, "Steaming is gentle and hard to overcook."),
    (("stir fry", "stir-fry", "stir fried"), 1, "Stir-frying is quick and forgiving."),
    (("microwave",), 1, "Microwaving needs no technique."),
    (("rice cooker",), 1, "The rice cooker does the work."),
    (("scramble",), 1, "Scrambling eggs is a classic first dish."),
    (("mix", "toss", "combine", "assemble"), 1, "Mixing and tossing need no skill."),
    (("marinate",), 1, "Marinating is just mixing and waiting."),
    (("blanch",), 1, "Blanching is a quick dip in boiling water."),
    (("chop", "slice", "dice", "grate", "peel"), 1, "Basic knife work."),
    (("mash",), 1, "Mashing needs no skill."),
    (("bake", "roast", "tray bake", "air fry", "air-fry"), 1,
     "Oven or air-fryer cooking mostly needs a timer."),
    # --- 2: medium ---
    (("sear", "pan sear", "pan-sear"), 2, "Searing to the right doneness takes practice."),
    (("pan fry", "pan-fry", "shallow fry", "shallow-fry"), 2,
     "Shallow-frying means managing hot oil and flipping without breaking."),
    (("braise", "stew"), 2, "Braising needs heat control over a long cook."),
    (("poach",), 2, "Poaching needs a gentle, steady temperature."),
    (("reduce the sauce", "reduce the liquid", "reduce until", "reduce by", "deglaze",
      "caramelise", "caramelize"), 2,
     "Reducing and caramelising need watching so nothing burns."),
    (("roux", "thicken with flour"), 2,
     "Thickening sauces with flour can turn lumpy without practice."),
    (("knead",), 2, "Kneading takes some feel for the dough."),
    (("fold dumplings", "wrap dumplings", "fold wontons", "wrap wontons", "pleat"), 2,
     "Folding dumplings neatly takes a few tries."),
    (("blend paste", "grind paste", "toast spices", "dry roast"), 2,
     "Toasting and grinding spices burns easily."),
    (("julienne", "fine dice", "mince finely"), 2, "Precise knife cuts take practice."),
    (("steam fish",), 2, "Steaming whole fish to the right doneness takes practice."),
    # --- 3: hard ---
    (("deep fry", "deep-fry", "deep fried"), 3,
     "Deep-frying needs the oil kept at the right temperature, safely."),
    (("rempah", "spice paste from scratch", "pecah minyak"), 3,
     "Frying rempah until the oil separates needs patience and heat control."),
    (("emulsify", "emulsion", "hollandaise", "mayonnaise from scratch", "aioli from scratch"), 3,
     "Emulsions split easily without good technique."),
    (("temper the", "tempering", "tempered chocolate"), 3,
     "Tempering needs precise temperature control."),
    (("pastry from scratch", "make the pastry", "make pastry", "laminate", "fresh pasta",
      "hand pull", "make dough", "make the dough"), 3,
     "Making doughs and pastry from scratch is a skill of its own."),
    (("proof the dough", "leave to proof", "let the dough proof", "prove the dough",
      "leave to prove", "yeast dough"), 3,
     "Yeast doughs need timing and a feel for proofing."),
    (("debone", "fillet the", "fillet a", "fillet your", "butcher", "joint a chicken",
      "joint the chicken", "spatchcock"), 3,
     "Deboning and filleting need confident knife skills."),
    (("flambe", "flambé"), 3, "Flambéing involves open flames."),
    (("make caramel", "make the caramel", "sugar syrup", "candy thermometer"), 3,
     "Cooking sugar needs exact temperatures."),
    (("wok hei", "high heat toss"), 3, "Wok hei needs very high heat and fast tossing."),
    (("make custard", "make the custard", "custard from scratch", "kaya from scratch"), 3,
     "Custards curdle without careful, low heat."),
)

# ingredients that are harder for a beginner to prepare or cook, whatever the method.
# Ingredients not listed here count as easy
INGREDIENTS = (
    # --- 2: medium ---
    (("whole prawn", "whole prawns", "unpeeled prawn", "unpeeled prawns", "shell-on prawns"), 2,
     "Whole prawns need peeling and deveining."),
    (("clam", "lala", "mussel", "cockle"), 2, "Shellfish need cleaning and purging of sand."),
    (("chicken wing", "chicken thigh with bone", "bone-in chicken", "drumstick"), 2,
     "Bone-in chicken needs checking that it is cooked through."),
    (("silken tofu",), 2, "Silken tofu breaks easily."),
    (("pork belly", "beef shin", "oxtail", "beef brisket"), 2,
     "Tough cuts need a long, careful cook to become tender."),
    (("gelatin", "gelatine", "agar"), 2, "Setting agents need exact amounts."),
    # --- 3: hard ---
    (("whole fish",), 3, "Whole fish need scaling, gutting and careful cooking."),
    (("whole chicken",), 3, "A whole chicken needs jointing or careful roasting."),
    (("live crab", "whole crab", "mud crab", "crab"), 3, "Whole crabs need cleaning and cracking."),
    (("lobster",), 3, "Lobster needs specialist preparation."),
    (("whole squid", "squid", "sotong", "cuttlefish", "octopus"), 3,
     "Squid and octopus need cleaning and turn rubbery if overcooked."),
    (("liver", "kidney", "intestine", "tripe", "offal"), 3, "Offal needs specialist cleaning."),
    (("yeast",), 3, "Yeast doughs need proofing skills."),
)
# lookalikes that are easy, removed before checking, e.g. "crab stick" is not a whole crab
INGREDIENT_EXCEPTIONS = ("crab stick", "crab sticks", "imitation crab", "crab meat",
                         "canned crab", "squid rings", "frozen squid rings", "fish ball",
                         "fish balls", "fish cake", "fish fillet", "chicken liver pate",
                         "kidney bean", "kidney beans", "nutritional yeast")
# everyday words in steps that look like techniques, e.g. a "heat-proof plate" is not
# proofing dough and a "fish fillet" is not filleting
STEP_EXCEPTIONS = ("heat proof", "heatproof", "oven proof", "ovenproof", "microwave proof",
                   "microwave safe", "fish fillet", "fish fillets", "chicken fillet",
                   "chicken fillets", "fillet of", "fillets of", "store bought pastry",
                   "ready made pastry", "puff pastry sheet", "custard powder",
                   "caramel sauce")


# lowercase, with hyphens and punctuation as spaces: "Heat-Proof" -> "heat proof"
def _normalise(text):
    return " ".join(re.sub(r"[^\w']+|_", " ", str(text).lower()).split())


def _contains(text, phrase):
    phrase = _normalise(phrase)
    return re.search(rf"(?<!\w){re.escape(phrase)}(?:s|es|ed|ing)?(?!\w)", text) is not None


def _matches(texts, table, exceptions=()):
    found = []
    for text in texts:
        text = _normalise(text)
        for phrase in exceptions:
            text = re.sub(rf"(?<!\w){re.escape(_normalise(phrase))}(?!\w)", " ", text)
        for words, level, reason in table:
            if any(_contains(text, word) for word in words) and reason not in \
                    [r for _, r in found]:
                found.append((level, reason))
    return found


# (level 1-3, reasons) for a recipe. `ai_level` is the AI's own rating, used when nothing
# in the recipe is in the tables above; the higher of the two is kept, to be safe
def rate(techniques, ingredient_names, steps=(), ai_level=None):
    found = _matches(list(techniques) + list(steps), TECHNIQUES, STEP_EXCEPTIONS) + \
        _matches(ingredient_names, INGREDIENTS, INGREDIENT_EXCEPTIONS)
    level = max([lvl for lvl, _ in found] + [ai_level if ai_level in LEVEL_NAMES else 1])
    # the reasons that decide the level come first
    reasons = [reason for lvl, reason in sorted(found, key=lambda item: -item[0]) if lvl == level]
    if not reasons and level > 1:
        reasons = ["Rated by the meal planner based on its techniques."]
    return level, reasons
