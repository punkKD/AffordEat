from Logic.grocery_rule import GroceryRule
from Pantry.ingredient_name_matcher import IngredientNameMatcher


# business rule 2: ingredients the user already has shouldn't be added to the grocery list (Jerry)
class RemoveHomeRule(GroceryRule):
    def apply(self, ingredients, request) -> list:
        # tidy up the user's input so it can be compared to the AI's output
        at_home = [item.strip().lower() for item in request.ingredients_at_home]

        to_buy = []   # the ingredients the user does not have
        for ingredient in ingredients:
            # tidy up the AI's ingredient name the same way as the user's input
            name = ingredient["name"].strip().lower()
            # every word in singular form, e.g. "blueberries" -> "blueberry"
            name_words = IngredientNameMatcher.normalise(name).split()
            is_at_home = False

            for item in at_home:
                # 1. Same ingredient, ignoring plurals: "blueberries" = "blueberry", "tomatoes" = "tomato"
                if IngredientNameMatcher.same_ingredient(name, item):
                    is_at_home = True

                # 2. The AI marked it as already at home, and it shares a word with what the user
                #    typed, e.g. the AI's "garlic" and the user's "garlic cloves". Both must be true,
                #    so the user's "rice" does not remove "rice vinegar" (not marked as at home).
                if ingredient.get("already_at_home") is True:
                    for word in IngredientNameMatcher.normalise(item).split():
                        if word in name_words:
                            is_at_home = True

            if not is_at_home:
                to_buy.append(ingredient)   # not at home, so it stays on the grocery list

        return to_buy
