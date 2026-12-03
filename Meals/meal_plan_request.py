# how the budget is used: "strict" never goes over it; "best_value" spends close to it
# and may go up to BEST_VALUE_STRETCH over when that clearly gives better meals
STRICT, BEST_VALUE = "strict", "best_value"
BUDGET_MODES = {
    STRICT: ("Stay within budget", "Never go over. The plan may come in under."),
    BEST_VALUE: ("Best value", "Get the most out of it: may go up to 10% over for "
                               "clearly better meals."),
}
BEST_VALUE_STRETCH = 0.10


# stores everything the user entered for one meal plan (Trexi)
class MealPlanRequest:
    def __init__(self, budget, number_of_meals, ingredients_at_home, dietary_requirements, *,
                 pantry_expiry_dates=None, allergies=None, custom_restrictions=None,
                 cooking_preferences=None, budget_mode=STRICT, recipe_ratings=None):
        if budget_mode not in BUDGET_MODES:
            raise ValueError(f"Unknown budget mode: {budget_mode}")
        self.__budget_mode = budget_mode
        self.__budget = budget
        self.__number_of_meals = number_of_meals
        self.__ingredients_at_home = ingredients_at_home
        self.__dietary_requirements = list(dietary_requirements) if dietary_requirements is not None else []
        self.__pantry_expiry_dates = dict(pantry_expiry_dates or {})
        # from the saved UserProfile; never left out of a plan (see MealPlanService)
        self.__allergies = list(allergies or [])
        # CustomRestriction objects the user added themselves, e.g. "No beef"
        self.__custom_restrictions = list(custom_restrictions or [])
        # CookingPreferences (appliances, spice tolerance, skill); None means no limits
        self.__cooking_preferences = cooking_preferences
        # {lower-case recipe name: 1 liked or -1 not for me}, from RecipeStore
        self.__recipe_ratings = dict(recipe_ratings or {})

    @property
    def budget(self):
        return self.__budget

    @property
    def budget_mode(self):
        return self.__budget_mode

    # the most a plan may cost: the budget, or 10% more for best value
    @property
    def spending_limit(self):
        if self.__budget_mode == BEST_VALUE:
            return round(self.__budget * (1 + BEST_VALUE_STRETCH), 2)
        return self.__budget

    # what the AI is told
    def budget_priority_prompt(self):
        if self.__budget_mode == BEST_VALUE:
            return ("best value: spend close to the budget to get the most out of it "
                    "(more filling, more protein, fresher). Going up to 10% over is fine "
                    f"only if it clearly gives better meals; never above "
                    f"{self.spending_limit:.2f} SGD.")
        return "stay within budget: the estimated total must never go over the budget."

    @property
    def number_of_meals(self):
        return self.__number_of_meals

    @property
    def ingredients_at_home(self):
        return self.__ingredients_at_home

    @property
    def dietary_requirements(self):
        return self.__dietary_requirements

    @property
    def pantry_expiry_dates(self):
        return self.__pantry_expiry_dates

    @property
    def allergies(self):
        return list(self.__allergies)

    @property
    def custom_restrictions(self):
        return list(self.__custom_restrictions)

    @property
    def cooking_preferences(self):
        return self.__cooking_preferences

    @property
    def recipe_ratings(self):
        return dict(self.__recipe_ratings)

    # a copy with the user's recipe ratings
    def with_ratings(self, recipe_ratings):
        return MealPlanRequest(
            self.__budget, self.__number_of_meals, self.__ingredients_at_home,
            self.__dietary_requirements, pantry_expiry_dates=self.__pantry_expiry_dates,
            allergies=self.__allergies, custom_restrictions=self.__custom_restrictions,
            cooking_preferences=self.__cooking_preferences, budget_mode=self.__budget_mode,
            recipe_ratings=recipe_ratings)

    # turns the MealPlanRequest into a dictionary so the Data Manager can save it (Trexi).
    # Allergies are not saved with each plan: they live in the user's profile
    def to_dict(self):
        return {
            "budget": self.__budget,
            "number_of_meals": self.__number_of_meals,
            "ingredients": self.__ingredients_at_home,
            "dietary_requirements": self.__dietary_requirements,
            "budget_mode": self.__budget_mode,
        }
