# One item on the grocery list: something the user still has to buy (Jerry)
class GroceryItem:
    def __init__(self, name, product, estimated_price_sgd):
        self.__name = name                                 # generic name, e.g. "rice"
        self.__product = product                           # what to buy, e.g. "Songhe Jasmine Rice"
        self.__estimated_price_sgd = estimated_price_sgd   # pack price in SGD, e.g. 3.20

    # read-only properties: other classes can read the values, e.g. item.name,
    @property
    def name(self):
        return self.__name

    @property
    def product(self):
        return self.__product

    @property
    def estimated_price_sgd(self):
        return self.__estimated_price_sgd

    # turns the item into a dictionary, e.g. for saving to the history file
    def to_dict(self):
        return {
            "name": self.__name,
            "product": self.__product,
            "estimated_price_sgd": self.__estimated_price_sgd,
        }
