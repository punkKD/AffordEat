from Meals.meal import Meal   # to rebuild saved meals
from Meals.meal_plan_request import MealPlanRequest   # to reuse saved inputs


# the latest saved meal plan, as loaded by DataManager (Kelven)
class PastData:
    def __init__(self, data: dict[str, int | float | str]) -> None:
        self.data = data

    def get_data(self, key: str) -> int | float | str | None:
        return self.data.get(key)

    # the saved inputs as a MealPlanRequest, so they can be reused or changed
    def to_request(self) -> MealPlanRequest:
        return MealPlanRequest(
            self.data["budget"],
            self.data["number_of_meals"],
            list(self.data["ingredients"]),
            list(self.data["dietary_requirements"]),
            budget_mode=self.data.get("budget_mode") or "strict",
        )

    # the saved meals as Meal objects, so IOManager.display_plan can show them
    def get_meals(self) -> list[Meal]:
        return [Meal.from_dict(meal) for meal in self.data["meals"]]
