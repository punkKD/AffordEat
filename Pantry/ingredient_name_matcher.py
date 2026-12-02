import difflib
import re

from IO.known_ingredients import KNOWN_INGREDIENT_WORDS
from Pantry.shelf_life import SHELF_LIFE


# tidies, checks and compares ingredient names, so "Eggs", "egg" and "eg" can be
# recognised as the same food and stacked into one pantry row (Kah Ding).
# Regex handles the exact rules (allowed characters, spacing); difflib handles
# typos, because regex alone can't tell that "brocoli" is close to "broccoli"
class IngredientNameMatcher:
    # letters, spaces, hyphens and apostrophes, starting with a letter, up to 40 characters
    VALID_NAME = re.compile(r"[a-z][a-z' -]{0,39}")
    # how alike two names must be (0 to 1) to ask "did you mean ...?"
    MATCH_CUTOFF = 0.8
    # Food terms that need a specific form because the ending alone is ambiguous.
    _SINGULAR_FORMS = {
        "brioches": "brioche",
        "ganaches": "ganache",
        "halves": "half",
        "leaves": "leaf",
        "loaves": "loaf",
        "molasses": "molasses",
        "quiches": "quiche",
    }

    # "  Cherry   TOMATOES " -> "cherry tomatoes"
    @staticmethod
    def clean(name):
        return re.sub(r"\s+", " ", name.strip().lower())

    @classmethod
    def is_valid_name(cls, name):
        return cls.VALID_NAME.fullmatch(cls.clean(name)) is not None

    # "peaches" -> "peach", "tomatoes" -> "tomato", "berries" -> "berry"
    @classmethod
    def singular(cls, word):
        if word in cls._SINGULAR_FORMS:
            return cls._SINGULAR_FORMS[word]
        if word.endswith("ies") and len(word) > 4:
            return word[:-3] + "y"
        if word.endswith(("oes", "ches", "shes", "sses", "xes", "zzes")):
            return word[:-2]
        if word.endswith("s") and not word.endswith("ss") and len(word) > 3:
            return word[:-1]
        return word

    # the form used to compare names: cleaned, hyphens as spaces, every word singular.
    # "Cherry-Tomatoes" and "cherry tomato" both become "cherry tomato"
    @classmethod
    def normalise(cls, name):
        words = cls.clean(name).replace("-", " ").split()
        return " ".join(cls.singular(word) for word in words)

    @classmethod
    def same_ingredient(cls, first, second):
        return cls.normalise(first) == cls.normalise(second)

    # the candidate that best matches name, or None if nothing is close enough.
    # An exact match after normalising always wins ("eggs" -> "egg")
    @classmethod
    def closest(cls, name, candidates):
        target = cls.normalise(name)
        by_normal = {}
        for candidate in candidates:
            by_normal.setdefault(cls.normalise(candidate), candidate)
        if target in by_normal:
            return by_normal[target]
        matches = difflib.get_close_matches(target, list(by_normal), n=1, cutoff=cls.MATCH_CUTOFF)
        return by_normal[matches[0]] if matches else None

    # fixes each misspelt word on its own, using a list of known single words.
    # "chiken brest" -> "chicken breast"; words already known, or with no close
    # match, are left as typed. Returns the suggested name (may be unchanged)
    @classmethod
    def correct_words(cls, name, known_words):
        known = {cls.singular(word) for word in known_words}
        corrected = []
        for word in cls.clean(name).split():
            base = cls.singular(word)
            if base in known or len(base) < 3:
                corrected.append(word)
                continue
            matches = difflib.get_close_matches(base, list(known), n=1, cutoff=cls.MATCH_CUTOFF)
            corrected.append(matches[0] if matches else word)
        return " ".join(corrected)

    @staticmethod
    def known_words():
        words = set(KNOWN_INGREDIENT_WORDS)
        for foods in SHELF_LIFE.values():
            for food in foods:
                words.update(food.split())
        return words
