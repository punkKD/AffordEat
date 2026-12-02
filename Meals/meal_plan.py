from datetime import datetime


# stores the final meal plan which includes the meals, the shopping list and the budget (Trexi)
class MealPlan:
    def __init__(self, meals, shopping_list, request, spare_meals=None):
        self.__meals = meals
        self.__shopping_list = shopping_list
        self.__request = request
        self.__date_created = datetime.now().astimezone().isoformat(timespec="seconds")
        self.__spare_meals = spare_meals if spare_meals is not None else []

    @property
    def meals(self):
        return self.__meals

    @property
    def shopping_list(self):
        return self.__shopping_list

    @property
    def request(self):
        return self.__request

    @property
    def date_created(self):
        return self.__date_created

    @property
    def spare_meals(self):
        return self.__spare_meals

    # adds up the price of every item on the shopping list
    # (Kah Ding's Phase 1 calculate_total_cost, moved into MealPlan by Trexi)
    def total_cost(self) -> float:
        total = 0.0
        for item in self.__shopping_list:
            total += item.estimated_price_sgd
        return total

    # how much of the budget is left after buying the shopping list (Trexi)
    def budget_remaining(self) -> float:
        return self.__request.budget - self.total_cost()

    # True if the shopping list fits within the user's budget
    # (Kah Ding's Phase 1 is_within_budget, moved into MealPlan by Trexi)
    def is_within_budget(self) -> bool:
        return self.total_cost() <= self.__request.budget

    # within what the user allowed: the budget, or up to 10% over for best value
    def is_within_spending_limit(self) -> bool:
        return self.total_cost() <= self.__request.spending_limit

    # business rule 7: the average cost per meal must be at least $2
    # otherwise the AI's prices are likely unrealistic (Trexi)
    def is_budget_feasible(self) -> bool:
        if len(self.__meals) == 0:
            return False
        average_cost = self.total_cost() / len(self.__meals)
        return average_cost >= 2

    # turns the plan into a dictionary so the Data Manager can save it (Trexi)
    # keys match the database columns, so one plan = one row; spare meals are not saved
    def to_dict(self):
        plan = {"date_created": self.__date_created}
        plan.update(self.__request.to_dict())   # budget, number_of_meals, ingredients, dietary_requirements
        plan.update({
            "meals": [meal.to_dict() for meal in self.__meals],
            "shopping_list": [item.to_dict() for item in self.__shopping_list],
            "estimated_total_sgd": round(self.total_cost(), 2),
            "budget_remaining_sgd": round(self.budget_remaining(), 2),
            "within_budget": self.is_within_budget(),
            "budget_feasible": self.is_budget_feasible(),
        })
        return plan