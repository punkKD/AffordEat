from Meals.ingredient import Ingredient


# one meal from the AI's answer, e.g. Egg Fried Rice and its ingredients
class Meal:
    def __init__(self, name, ingredients):
        self.__name = name
        self.__ingredients = ingredients      # list of Ingredient objects

    @property
    def name(self):
        return self.__name

    @property
    def ingredients(self):
        return self.__ingredients

    @name.setter
    def name(self, name):
        self.__name = name

    @ingredients.setter
    def ingredients(self, ingredients):
        self.__ingredients = ingredients

    @classmethod
    def from_dict(cls, meal):
        # Convert the AI's ingredient dictionaries into Ingredient objects.
        ingredients = [
            Ingredient(
                item["name"],
                item["product"],
                item["estimated_price_sgd"],
                item.get("already_at_home", False),
            )
            for item in meal["ingredients"]
        ]
        return cls(meal["name"], ingredients)

    def to_dict(self):
        return {
            "name": self.name,
            "ingredients": [
                dict(item) if isinstance(item, dict) else item.to_dict()
                for item in self.ingredients
            ],
        }
