from Meals.meal_plan import MealPlan


# lets the user swap one meal in the plan for one of the AI's spare meals (Trexi)
class MealSwapper:
    def __init__(self, logic):
        self.__logic = logic   # LogicManager, to check the rules and rebuild the shopping list

    # replaces the meal at meal_index with a spare meal and returns a new MealPlan,
    # or None if no spare meal fits the rules and the budget
    def swap(self, meal_plan, meal_index) -> MealPlan:
        old_meal = meal_plan.meals[meal_index]
        new_meal = self.__find_replacement(meal_plan, old_meal)
        if new_meal is None:
            return None

        meals = list(meal_plan.meals)   # copy, so the old plan is not changed
        meals[meal_index] = new_meal

        # the new meal is no longer a spare; the old meal goes to the back of the spares
        spare_meals = [meal for meal in meal_plan.spare_meals if meal is not new_meal]
        spare_meals.append(old_meal)

        shopping_list = self.__logic.build_shopping_list(meals, meal_plan.request)
        return MealPlan(meals, shopping_list, meal_plan.request, spare_meals)

    # finds the first spare meal that is not already in the plan, passes the meal rules
    # and keeps the plan within budget; returns None if there is none
    def __find_replacement(self, meal_plan, old_meal):
        request = meal_plan.request
        names_in_plan = [meal.name.strip().lower() for meal in meal_plan.meals]

        for spare in meal_plan.spare_meals:
            if spare.name.strip().lower() in names_in_plan:          # rule 4: no repeated meals
                continue
            if not self.__logic.passes_meal_rules(spare, request):   # e.g. rule 1: dietary
                continue

            # try the swap and check the new plan is still within budget (rule 5)
            meals = [spare if meal is old_meal else meal for meal in meal_plan.meals]
            shopping_list = self.__logic.build_shopping_list(meals, request)
            if MealPlan(meals, shopping_list, request).is_within_spending_limit():
                return spare
        return None
