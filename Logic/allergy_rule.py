import re

from Logic.meal_rule import MealRule


# business rule 14: remove every meal with an ingredient the user is allergic to.
# The prompt already tells the AI about the allergies; this rule is the safety net in case
# the AI ignores them. It checks both the ingredient name and the product to buy.
# This is a best-effort word match, not a guarantee: users must still check food labels
class AllergyRule(MealRule):
    # common allergies -> words that mean the food contains them.
    # An allergy not listed here is matched by its own name (e.g. "kiwi")
    ALLERGEN_WORDS = {
        "peanut": ("peanut", "groundnut", "satay", "kacang"),
        "tree nut": ("almond", "cashew", "walnut", "pecan", "hazelnut", "pistachio",
                     "macadamia", "brazil nut", "pine nut", "candlenut", "nut"),
        "shellfish": ("shellfish", "prawn", "shrimp", "crab", "lobster", "crayfish", "oyster",
                      "mussel", "clam", "scallop", "lala", "cockle", "squid", "sotong",
                      "cuttlefish", "octopus", "hae bee", "belacan", "har cheong"),
        "fish": ("fish", "salmon", "tuna", "cod", "mackerel", "anchovy", "anchovies",
                 "ikan bilis", "sardine", "tilapia", "snapper", "seabass", "sea bass",
                 "pomfret", "batang", "fish sauce", "fishball", "fish ball", "fish cake"),
        "milk": ("milk", "cheese", "butter", "cream", "yogurt", "yoghurt", "ghee", "paneer",
                 "whey", "casein", "condensed milk", "evaporated milk"),
        "egg": ("egg", "mayonnaise", "mayo"),
        "soy": ("soy", "soya", "tofu", "tempeh", "edamame", "miso", "beancurd", "bean curd",
                "tau kwa", "tau pok", "taukwa", "taupok", "yuba"),
        "wheat": ("wheat", "flour", "bread", "pasta", "noodle", "spaghetti", "macaroni",
                  "couscous", "semolina", "barley", "rye", "bun", "wanton", "wonton",
                  "dumpling", "soy sauce", "oyster sauce"),
        "sesame": ("sesame", "tahini"),
    }
    # what users might type -> the key above
    ALIASES = {
        "peanuts": "peanut", "groundnuts": "peanut",
        "nuts": "tree nut", "tree nuts": "tree nut", "nut": "tree nut",
        "crustacean": "shellfish", "crustaceans": "shellfish", "seafood": "seafood",
        "molluscs": "shellfish", "mollusks": "shellfish", "prawns": "shellfish",
        "shrimp": "shellfish", "shrimps": "shellfish",
        "dairy": "milk", "lactose": "milk", "cow's milk": "milk",
        "eggs": "egg",
        "soya": "soy", "soybean": "soy", "soybeans": "soy", "soy beans": "soy",
        "gluten": "wheat", "flour": "wheat",
    }
    # phrases that contain an allergen word but are safe for that allergy; they are taken
    # out of the text before checking, so "Kara Coconut Milk" is not flagged as dairy
    EXCEPTIONS = {
        "milk": ("coconut milk", "coconut cream", "almond milk", "oat milk", "soy milk",
                 "soya milk", "rice milk", "peanut butter", "cocoa butter", "shea butter",
                 "apple butter"),
        "wheat": ("rice noodle", "rice noodles", "rice flour", "glass noodles", "tapioca flour",
                  "corn flour", "cornflour", "rice vermicelli", "buckwheat"),
        "tree nut": ("coconut", "nutmeg", "butternut squash", "water chestnut", "water chestnuts"),
        "egg": ("eggplant", "eggplants"),
    }

    def apply(self, meals, request) -> list:
        words = self.allergen_words(getattr(request, "allergies", []))
        if not words:
            return list(meals)
        return [meal for meal in meals if not self.find_allergen(meal, words)]

    # the words to look for, as (allergy, word) pairs
    @classmethod
    def allergen_words(cls, allergies) -> list[tuple[str, str]]:
        pairs = []
        for allergy in allergies or []:
            allergy = cls._normalise(allergy)
            if not allergy:
                continue
            key = cls.ALIASES.get(allergy, allergy)
            if key == "seafood":
                for group in ("fish", "shellfish"):
                    pairs.extend((group, word) for word in cls.ALLERGEN_WORDS[group])
            else:
                pairs.extend((key, word) for word in cls.ALLERGEN_WORDS.get(key, (key,)))
        return pairs

    # the first (ingredient, allergy) found in the meal, or None if the meal is safe
    @classmethod
    def find_allergen(cls, meal, words):
        for ingredient in meal.get("ingredients", []):
            for field in ("name", "product"):
                text = cls._normalise(ingredient.get(field) or "")
                for allergy, word in words:
                    if cls._contains_word(cls._without_exceptions(text, allergy), word):
                        return ingredient.get("name"), allergy
        return None

    @classmethod
    def _without_exceptions(cls, text, allergy) -> str:
        for phrase in cls.EXCEPTIONS.get(allergy, ()):
            text = re.sub(rf"(?<!\w){re.escape(phrase)}(?!\w)", " ", text)
        return text

    @staticmethod
    def _normalise(text) -> str:
        # e.g. "Peanut-Butter" -> "peanut butter"; apostrophes kept for "cow's milk"
        return " ".join(re.sub(r"[^\w']+|_", " ", str(text).lower()).split())

    # whole-word match, allowing simple plurals: "egg" matches "eggs" but not "eggplant"
    @staticmethod
    def _contains_word(text, word) -> bool:
        return re.search(rf"(?<!\w){re.escape(word)}(?:s|es)?(?!\w)", text) is not None
