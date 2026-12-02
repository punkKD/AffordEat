from Logic.meal_rule import MealRule
from Meals.meal import Meal


# business rule 17: remove recipes harder than the user's cooking skill. Difficulty is
# the beginner difficulty of the hardest technique or ingredient (Meals/cooking_difficulty.py)
class DifficultyRule(MealRule):
    REASON = "are harder than your cooking skill"

    def apply(self, meals, request) -> list:
        preferences = request.cooking_preferences
        if preferences is None or preferences.max_difficulty >= 3:
            return meals
        return [meal for meal in meals
                if Meal.from_dict(meal).difficulty_rating()[0] <= preferences.max_difficulty]
