from abc import ABC, abstractmethod


# Interface for the business rules that decide which meals go into the meal plan (Jerry)
# Every meal rule MUST be able to apply() itself to a list of meals and return
# the meals that are left. How each rule does it is up to that rule.
class MealRule(ABC):
    # meals: the AI's meal options, e.g. [{"name": "Egg Fried Rice", "ingredients": [...]}, ...]
    # request: the MealPlanRequest, so a rule can read what the user entered
    # returns: the meals that are still in the plan after this rule
    @abstractmethod
    def apply(self, meals, request):
        pass
