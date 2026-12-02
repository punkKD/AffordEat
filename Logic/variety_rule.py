from Logic.meal_rule import MealRule


# business rule 4: the selected meals must be different and match the number of meals requested (Jerry)
class VarietyRule(MealRule):
    def apply(self, meals, request) -> list:
        unique_meals = []   # the meals that will be kept
        seen_names = []     # the meal names already kept, to spot repeats
        for meal in meals:
            name = meal["name"].strip().lower()   # "Fried Rice" and "fried rice" are the same meal

            # Only keep a meal the first time its name appears
            if name not in seen_names:
                seen_names.append(name)
                unique_meals.append(meal)

        # cuts the list down to the number of meals the user asked for
        return unique_meals[:request.number_of_meals]
