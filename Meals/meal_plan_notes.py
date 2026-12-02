from Meals.meal_plan import MealPlan


def get_plan_notes(meal_plan: MealPlan) -> list[str]:
    notes = []
    requested = meal_plan.request.number_of_meals

    if len(meal_plan.meals) < requested:
        notes.append(
            f"Note: only {len(meal_plan.meals)} of {requested} meals could be planned "
            "within your budget and dietary requirements."
        )
    if not meal_plan.is_within_budget():
        notes.append("Warning: even the cheapest meal is over your budget.")
    if not meal_plan.is_budget_feasible():
        notes.append(
            "Warning: the average cost per meal seems unrealistically low. "
            "Prices may be inaccurate."
        )

    return notes
