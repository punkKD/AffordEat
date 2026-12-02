from Logic.meal_rule import MealRule  

# business rule 6: rank meals from cheapest to most expensive (Kah Ding)
# OOP version of Phase 1 rank_meals_by_cost
class RankByCostRule(MealRule):
    # adds up the price of every ingredient in one meal
    @staticmethod
    def meal_cost(meal):
        total = 0.0
        for ingredient in meal["ingredients"]:
            total += ingredient["estimated_price_sgd"]
        return total

    def apply(self, meals, request):
        return sorted(meals, key=self.meal_cost)
