import re

from Logic.meal_rule import MealRule
from Profile import allergen_catalog


# business rule 14: remove every meal with an ingredient the user is allergic to, or that
# one of their custom restrictions says to avoid.
# The prompt already tells the AI about them; this rule is the safety net in case the AI
# ignores them. It checks both the ingredient name and the product to buy, using the same
# food lists the user sees on the Diet & Allergies page (Profile/allergen_catalog.py).
# This is a best-effort word match, not a guarantee: users must still check food labels
class AllergyRule(MealRule):
    REASON = "contain something you're allergic to or avoid"

    def apply(self, meals, request) -> list:
        words = self.words_to_avoid(getattr(request, "allergies", []),
                                    getattr(request, "custom_restrictions", []))
        if not words:
            return list(meals)
        # a spread's dish some people skip can ignore their diet-type restrictions (e.g.
        # "No beef"), never an allergy (Meals/family_meals.py)
        by_dish = {dish: [w for w in words if w[0] not in rule.skipped_restrictions]
                   for dish, rule in getattr(request, "dish_rules", {}).items()
                   if rule.skipped_restrictions}
        return [meal for meal in meals if not self.find_allergen(meal, words, by_dish)]

    # the words to look for, as (label, word, exceptions) triples
    @classmethod
    def words_to_avoid(cls, allergies, custom_restrictions=()) -> list[tuple[str, str, tuple]]:
        triples = []
        for allergy in allergies or []:
            entries = allergen_catalog.resolve(allergy)
            if entries:
                for entry in entries:
                    triples.extend((entry.name, word, entry.exceptions)
                                   for word in entry.avoid_words)
            elif allergen_catalog.normalise(allergy):
                # not in the catalogue: matched by its own name, e.g. "kiwi"
                triples.append((allergy, allergen_catalog.normalise(allergy), ()))
        for restriction in custom_restrictions or []:
            triples.extend((restriction.name, allergen_catalog.normalise(food), ())
                           for food in restriction.avoid)
        return triples

    # the first (ingredient, label) found in the meal, or None if the meal is safe
    @classmethod
    def find_allergen(cls, meal, words, by_dish=None):
        for ingredient in meal.get("ingredients", []):
            checked = (by_dish or {}).get(ingredient.get("dish") or "", words)
            for field in ("name", "product"):
                label = cls.match_text(ingredient.get(field) or "", checked)
                if label is not None:
                    return ingredient.get("name"), label
        return None

    # the label of the first restriction that `text` breaks, or None
    @classmethod
    def match_text(cls, text, words):
        text = allergen_catalog.normalise(text)
        for label, word, exceptions in words:
            if cls._contains_word(cls._without(text, exceptions), word):
                return label
        return None

    # for the Diet & Allergies page: which of `names` (e.g. pantry items) break `allergy`
    @classmethod
    def matching_foods(cls, allergy, names, custom_restrictions=()) -> list[str]:
        words = cls.words_to_avoid([allergy] if allergy else [], custom_restrictions)
        return [name for name in names if cls.match_text(name, words) is not None]

    @staticmethod
    def _without(text, phrases) -> str:
        for phrase in phrases:
            text = re.sub(rf"(?<!\w){re.escape(allergen_catalog.normalise(phrase))}(?!\w)",
                          " ", text)
        return text

    # whole-word match, allowing simple plurals: "egg" matches "eggs" but not "eggplant"
    @staticmethod
    def _contains_word(text, word) -> bool:
        return re.search(rf"(?<!\w){re.escape(word)}(?:s|es)?(?!\w)", text) is not None
