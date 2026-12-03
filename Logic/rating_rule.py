from Logic.meal_rule import MealRule


# recipes the user liked go first and ones they didn't like go last, so plans pick
# liked meals more often and a disliked one only when nothing else fits.
# Runs after cheapest-first, so it stays cheapest-first within liked, unrated and disliked
class RatingRule(MealRule):
    def apply(self, meals, request) -> list:
        ratings = request.recipe_ratings
        if not ratings:
            return meals
        return sorted(meals, key=lambda meal: -ratings.get(meal["name"].strip().lower(), 0))
