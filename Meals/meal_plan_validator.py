import math
class MealPlanValidator:
    DIETARY_OPTIONS = {
        "vegetarian": "Vegetarian",
        "vegan": "Vegan",
        "pescatarian": "Pescatarian",
        "halal": "Halal",
        "kosher": "Kosher",
        "gluten_free": "Gluten-free",
        "dairy_free": "Dairy-free",
        "egg_free": "Egg-free",
    }

    MAIN_DIETS = {
        "vegetarian",
        "vegan",
        "pescatarian",
    }

    @staticmethod
    def validate_budget(budget):
        if (
            isinstance(budget, bool)
            or not isinstance(budget, (int, float))
            or not math.isfinite(budget)
            or budget < 5
        ):
            raise ValueError(
                "Budget must be at least $5."
            )

    @staticmethod
    def validate_number_of_meals(number_of_meals):
        if (
            isinstance(number_of_meals, bool)
            or not isinstance(number_of_meals, int)
            or not 1 <= number_of_meals <= 21
        ):
            raise ValueError(
                "Number of meals must be between 1 and 21."
            )

    @classmethod
    def validate_dietary_requirements(cls, requirements):
        if not isinstance(requirements, (list, tuple)):
            raise ValueError(
                "Dietary requirements must be a list."
            )

        if len(requirements) != len(set(requirements)):
            raise ValueError(
                "Duplicate dietary requirements are not allowed."
            )

        invalid = [
            requirement
            for requirement in requirements
            if requirement not in cls.DIETARY_OPTIONS
        ]

        if invalid:
            raise ValueError(
                f"Unknown dietary requirements: {', '.join(map(str, invalid))}"
            )

        selected_main_diets = (
            cls.MAIN_DIETS.intersection(requirements)
        )

        if len(selected_main_diets) > 1:
            raise ValueError(
                "Choose only one main diet: "
                "vegetarian, vegan or pescatarian."
            )

    @classmethod
    def validate_request(cls, request):
        cls.validate_budget(request.budget)
        cls.validate_number_of_meals(request.number_of_meals)
        cls.validate_dietary_requirements(
            request.dietary_requirements
        )