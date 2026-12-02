from Logic.grocery_rule import GroceryRule
from Pantry.ingredient_name_matcher import IngredientNameMatcher


# business rule 3: the AI can suggest the same ingredient across multiple meals, so the
# combined grocery list needs deduping before it's priced (Jerry)
class DuplicateRule(GroceryRule):
    def apply(self, ingredients, request) -> list:
        unique = {}
        for ingredient in ingredients:
            name = ingredient["name"].strip().lower()
            key = IngredientNameMatcher.normalise(name)

            # Only keep the first time an ingredient appears; later repeats are skipped
            if key not in unique:
                # Copy so the meal's own ingredient list is not changed.
                # Price is kept from the first entry, as it is the supermarket pack price.
                unique[key] = dict(ingredient)
                unique[key]["name"] = name   # store the tidied-up name

        # Turn the dictionary back into a list, in the order the ingredients were first seen
        return list(unique.values())
