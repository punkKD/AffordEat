from Meals.grocery_item import GroceryItem
from Meals.meal import Meal
from Meals.meal_plan import MealPlan


class LogicManager:
    def __init__(self, meal_rules, grocery_rules):
        self.__meal_rules = meal_rules
        self.__grocery_rules = grocery_rules

    def build_grocery_list(self, meals, request) -> list:
        ingredients = []
        for meal in meals:
            ingredients.extend(meal["ingredients"])

        for rule in self.__grocery_rules:
            ingredients = rule.apply(ingredients, request)

        return ingredients

    def build_final_meal_plan(self, meals, request) -> MealPlan:
        options = [meal.to_dict() if isinstance(meal, Meal) else meal for meal in meals]
        chosen = options
        for rule in self.__meal_rules:
            chosen = rule.apply(chosen, request)

        groceries = self.build_grocery_list(chosen, request)
        # too dear: drop meals from the end (the spares) until it fits what the user
        # allowed, the budget or 10% over it for best value
        while self.__total_cost(groceries) > request.spending_limit and len(chosen) > 1:
            chosen = chosen[:-1]
            groceries = self.build_grocery_list(chosen, request)

        spare_meals = [Meal.from_dict(meal) for meal in options if meal not in chosen]
        shopping_list = [
            GroceryItem(item["name"], item["product"], item["estimated_price_sgd"])
            for item in groceries
        ]
        return MealPlan(
            [Meal.from_dict(meal) for meal in chosen],
            shopping_list,
            request,
            spare_meals,
        )

    def build_shopping_list(self, meals, request) -> list:
        groceries = self.build_grocery_list([meal.to_dict() for meal in meals], request)
        return [
            GroceryItem(item["name"], item["product"], item["estimated_price_sgd"])
            for item in groceries
        ]

    def passes_meal_rules(self, meal, request) -> bool:
        meals = [meal.to_dict()]
        for rule in self.__meal_rules:
            meals = rule.apply(meals, request)
        return len(meals) > 0

    # why meals were left out, one line per rule that removed any, e.g.
    # ["3 need a Stovetop / hob, which My Kitchen doesn't list"]
    def explain_removed(self, meals, request) -> list[str]:
        options = [meal.to_dict() if isinstance(meal, Meal) else meal for meal in meals]
        reasons = []
        for rule in self.__meal_rules:
            if rule.REASON is None:
                continue
            removed = [meal for meal in options if not rule.apply([meal], request)]
            if removed:
                reasons.append(f"{len(removed)} {rule.reason_for(removed, request)}")
        return reasons

    @staticmethod
    def __total_cost(grocery_list) -> float:
        return sum(item["estimated_price_sgd"] for item in grocery_list)
