from Meals.family_meals import (FAMILY, MAX_PEOPLE, MEAL_STYLES, SINGLE, clean_dishes,
                                 clean_skips, style_prompt)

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
                 cooking_preferences=None, budget_mode=STRICT, recipe_ratings=None,
                 people=1, eaters=None, meal_style=SINGLE, family_dishes=None,
                 guests=None, dish_skips=None, dish_rules=None):
        if budget_mode not in BUDGET_MODES:
            raise ValueError(f"Unknown budget mode: {budget_mode}")
        if isinstance(people, bool) or not isinstance(people, int) \
                or not 1 <= people <= MAX_PEOPLE:
            raise ValueError(f"Cook for between 1 and {MAX_PEOPLE} people.")
        if meal_style not in MEAL_STYLES:
            raise ValueError(f"Unknown meal style: {meal_style}")
        # how many people the meals are cooked for (the recipes' servings)
        self.__people = people
        # the household members eating (user ids); None or [] means just the person asking
        self.__eaters = list(eaters or [])
        # saved guests eating too (Profile/guest_store.py ids)
        self.__guests = list(guests or [])
        self.__meal_style = meal_style
        # the shared dishes of a family-style spread, e.g. ["meat", "vegetable", "soup"]
        self.__family_dishes = clean_dishes(family_dishes) if meal_style == FAMILY else []
        # dishes some people skip, so it needn't suit their diet: {dish: ["user:2", ...]}
        self.__dish_skips = clean_skips(dish_skips, self.__family_dishes)
        # what each of those dishes must suit instead: {dish: DishRule}, worked out from
        # everyone's profiles (ProfileStore.apply_to); {} until then
        self.__dish_rules = {dish: rule for dish, rule in (dish_rules or {}).items()
                             if dish in self.__dish_skips}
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

    @property
    def people(self):
        return self.__people

    @property
    def eaters(self):
        return list(self.__eaters)

    @property
    def guests(self):
        return list(self.__guests)

    @property
    def meal_style(self):
        return self.__meal_style

    @property
    def family_dishes(self):
        return list(self.__family_dishes)

    @property
    def dish_skips(self):
        return {dish: list(people) for dish, people in self.__dish_skips.items()}

    @property
    def dish_rules(self):
        return dict(self.__dish_rules)

    # what the AI is told about the meal style and how many it's for
    def meal_style_prompt(self):
        return style_prompt(self.__meal_style, self.__family_dishes, self.__people)

    # a copy with some parts changed and everything else kept, e.g.
    # request.copy_with(allergies=[...]). New fields only need adding here
    def copy_with(self, **changes):
        fields = {
            "budget": self.__budget, "number_of_meals": self.__number_of_meals,
            "ingredients_at_home": self.__ingredients_at_home,
            "dietary_requirements": self.__dietary_requirements,
            "pantry_expiry_dates": self.__pantry_expiry_dates,
            "allergies": self.__allergies, "custom_restrictions": self.__custom_restrictions,
            "cooking_preferences": self.__cooking_preferences,
            "budget_mode": self.__budget_mode, "recipe_ratings": self.__recipe_ratings,
            "people": self.__people, "eaters": self.__eaters,
            "meal_style": self.__meal_style, "family_dishes": self.__family_dishes,
            "guests": self.__guests, "dish_skips": self.__dish_skips,
            "dish_rules": self.__dish_rules,
        }
        unknown = set(changes) - set(fields)
        if unknown:
            raise TypeError(f"Unknown request fields: {', '.join(sorted(unknown))}")
        fields.update(changes)
        return MealPlanRequest(
            fields.pop("budget"), fields.pop("number_of_meals"),
            fields.pop("ingredients_at_home"), fields.pop("dietary_requirements"), **fields)

    # a copy with the user's recipe ratings
    def with_ratings(self, recipe_ratings):
        return self.copy_with(recipe_ratings=recipe_ratings)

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
