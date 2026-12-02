# One ingredient of a meal, from the AI's answer, e.g. rice for Egg Fried Rice (Jerry)
class Ingredient:
    def __init__(self, name, product, estimated_price_sgd, already_at_home=False):
        self.__name = name                                 # generic name, e.g. "rice"
        self.__product = product                           # what to buy, e.g. "Songhe Jasmine Rice"
        self.__estimated_price_sgd = estimated_price_sgd   # pack price in SGD, e.g. 3.20
        self.__already_at_home = already_at_home           # True if the AI thinks the user has it

    # read-only properties: other classes can read the values, e.g. ingredient.name,
    @property
    def name(self):
        return self.__name

    @property
    def product(self):
        return self.__product

    @property
    def estimated_price_sgd(self):
        return self.__estimated_price_sgd

    @property
    def already_at_home(self):
        return self.__already_at_home

    # turns the ingredient into a dictionary, e.g. for saving to the history file
    def to_dict(self):
        return {
            "name": self.__name,
            "product": self.__product,
            "estimated_price_sgd": self.__estimated_price_sgd,
            "already_at_home": self.__already_at_home,
        }
