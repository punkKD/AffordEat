# stores everything the user entered for one meal plan (Trexi)
class MealPlanRequest:
    def __init__(self, budget, number_of_meals, ingredients_at_home, dietary_requirements, *,
                 pantry_expiry_dates=None, allergies=None, custom_restrictions=None,
                 cooking_preferences=None):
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

    @property
    def budget(self):
        return self.__budget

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

    # turns the MealPlanRequest into a dictionary so the Data Manager can save it (Trexi).
    # Allergies are not saved with each plan: they live in the user's profile
    def to_dict(self):
        return {
            "budget": self.__budget,
            "number_of_meals": self.__number_of_meals,
            "ingredients": self.__ingredients_at_home,
            "dietary_requirements": self.__dietary_requirements,
        }
