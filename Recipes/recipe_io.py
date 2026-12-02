import sqlite3
import textwrap

from Meals import cooking_difficulty
from Meals.recipe_levels import badges_for

WIDTH = 69


# one line of badges for the terminal, e.g.
# "25 min | 5 steps | 2 items | Spice: Medium | Easy | Prep overnight"
def badge_text(meal):
    parts = []
    for badge in badges_for(meal):
        if badge.kind == "spice":
            parts.append(f"Spice: {badge.label}")
        elif badge.kind == "difficulty":
            parts.append(f"Difficulty: {badge.label}")
        else:
            parts.append(badge.label)
    return " | ".join(parts)


# terminal screens for recipes: the full recipe, saving recipes from a plan,
# and the "My saved recipes" list
class RecipeIO:
    def __init__(self, io_manager):
        self.__io = io_manager

    @staticmethod
    def display_recipe(meal):
        print("\n" + "=" * WIDTH)
        print(meal.name.strip().title().center(WIDTH))
        print("=" * WIDTH)
        if not meal.has_recipe:
            print("This meal was planned before recipes were added, so it has no method.")
            print("Ingredients: " + ", ".join(n.title() for n in meal.ingredient_names()))
            return
        print(f"Serves {meal.servings}  |  {badge_text(meal)}")
        level, reasons = meal.difficulty_rating()
        _wrap(f"{cooking_difficulty.LEVEL_NAMES[level]} for a beginner. "
              + " ".join(reasons[:2] or [cooking_difficulty.LEVEL_DESCRIPTIONS[level]]))
        if meal.advance_prep_minutes >= 180:
            print()
            _wrap("ADVANCE PREP: " + (meal.advance_prep_note or "Start this ahead of time."))

        print("\nIngredients")
        for item in meal.ingredients:
            amount = item.amount_text() if hasattr(item, "amount_text") else ""
            home = "  (at home)" if getattr(item, "already_at_home", False) else ""
            agar = "  (agar-agar)" if getattr(item, "agar_agar", False) else ""
            print(f"  {amount:<12} {item.name.title()}{agar}{home}")
        if meal.agar_agar_ingredients():
            _wrap("Agar-agar: no need to measure these exactly, eyeball them to your taste.",
                  indent="  ")
        if meal.equipment:
            print("\nEquipment")
            _wrap(", ".join(meal.equipment), indent="  ")
        print("\nMethod")
        for number, step in enumerate(meal.steps, start=1):
            print(textwrap.fill(step, width=WIDTH, initial_indent=f"  {number:>2}. ",
                                subsequent_indent="      "))
        print("=" * WIDTH)

    # after a plan: view any recipe and save the ones the user likes
    def browse_plan(self, meal_plan, store):
        meals = meal_plan.meals
        if not any(meal.has_recipe for meal in meals):
            return
        while True:
            answer = self.__io.get_user_input(
                f"\nView a recipe (1-{len(meals)}), save one with s and its number "
                "(e.g. s2), or 0 to continue: ")
            if answer is None or answer == "0":
                return
            save = answer.lower().startswith("s")
            number = answer[1:].strip() if save else answer
            if not (number.isdigit() and 1 <= int(number) <= len(meals)):
                print(f"Please enter a number from 1 to {len(meals)}, s1 to s{len(meals)}, or 0.")
                continue
            meal = meals[int(number) - 1]
            if save:
                self.__save(meal, store)
            else:
                self.display_recipe(meal)

    # main menu option: list saved recipes, view or remove them
    def manage_saved(self, store):
        while True:
            recipes = store.list()
            print("\n" + "MY SAVED RECIPES".center(WIDTH))
            if not recipes:
                print("No saved recipes yet. After making a meal plan, save the ones you like.")
                return
            for number, recipe in enumerate(recipes, start=1):
                print(f"{number:>3}. {recipe.name.strip().title()}")
                if recipe.has_recipe:
                    print(f"     {badge_text(recipe)}")
            answer = self.__io.get_user_input(
                f"\nView a recipe (1-{len(recipes)}), remove one with d and its number "
                "(e.g. d2), or 0 to go back: ")
            if answer is None or answer == "0":
                return
            remove = answer.lower().startswith("d")
            number = answer[1:].strip() if remove else answer
            if not (number.isdigit() and 1 <= int(number) <= len(recipes)):
                print(f"Please enter a number from 1 to {len(recipes)}, d1 to d{len(recipes)}, "
                      "or 0.")
                continue
            recipe = recipes[int(number) - 1]
            if remove:
                store.delete(recipe.name)
                print(f"Removed {recipe.name.title()}.")
            else:
                self.display_recipe(recipe)

    @staticmethod
    def __save(meal, store):
        try:
            if store.is_saved(meal.name):
                print(f"{meal.name.title()} is already in your saved recipes.")
                return
            store.save(meal)
        except sqlite3.Error as error:
            print(f"Could not save the recipe: {error}")
            return
        print(f"Saved {meal.name.title()} to your recipes.")


def _wrap(text, indent=""):
    print(textwrap.fill(text, width=WIDTH, initial_indent=indent, subsequent_indent=indent))
