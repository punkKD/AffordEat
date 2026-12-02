# One ingredient of a meal, from the AI's answer, e.g. rice for Egg Fried Rice (Jerry)
class Ingredient:
    def __init__(self, name, product, estimated_price_sgd, already_at_home=False,
                 quantity=None, unit="", agar_agar=False):
        self.__name = name                                 # generic name, e.g. "rice"
        self.__product = product                           # what to buy, e.g. "Songhe Jasmine Rice"
        self.__estimated_price_sgd = estimated_price_sgd   # pack price in SGD, e.g. 3.20
        self.__already_at_home = already_at_home           # True if the AI thinks the user has it
        # how much the recipe uses, e.g. 150 g; None when the AI didn't say
        self.__quantity = quantity
        self.__unit = unit or ""
        # "agar-agar" (Singlish: estimate it): the amount can be eyeballed, e.g. garlic,
        # soy sauce or chilli, so the user doesn't need to measure it exactly
        self.__agar_agar = bool(agar_agar)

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

    @property
    def quantity(self):
        return self.__quantity

    @property
    def unit(self):
        return self.__unit

    @property
    def agar_agar(self):
        return self.__agar_agar

    # e.g. "150 g", "2", "1 tbsp", or "" when the amount is unknown
    def amount_text(self):
        if self.__quantity is None:
            return ""
        number = f"{self.__quantity:g}"
        return f"{number} {self.__unit}".strip()

    # turns the ingredient into a dictionary, e.g. for saving to the history file
    def to_dict(self):
        data = {
            "name": self.__name,
            "product": self.__product,
            "estimated_price_sgd": self.__estimated_price_sgd,
            "already_at_home": self.__already_at_home,
        }
        if self.__quantity is not None:
            data["quantity"] = self.__quantity
            data["unit"] = self.__unit
        if self.__agar_agar:
            data["agar_agar"] = True
        return data
