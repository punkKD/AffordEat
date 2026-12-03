import sqlite3
from dataclasses import dataclass
from statistics import median

from Meals.nutrition import find_food
from Pantry.ingredient_name_matcher import IngredientNameMatcher

# A rough price for an ingredient nobody has priced yet (e.g. in an imported recipe),
# worked out locally from prices the app already knows. No AI. Best first:
#   yours     the price the user corrected for this ingredient
#   same      this ingredient in the user's other recipes
#   similar   similar ingredients, e.g. chicken breast and chicken wing for chicken thigh
#   typical   nothing similar yet: what most ingredients cost
# Prices are pack prices, like everywhere else in the app.


# words too common to make two ingredients similar ("light soy sauce" vs "light cream")
_COMMON = {"fresh", "dried", "light", "dark", "red", "green", "white", "black", "yellow",
           "sweet", "hot", "small", "large", "frozen", "ground", "whole", "powder", "sauce",
           "oil", "paste", "of", "and", "or", "baby", "spring", "minced", "sliced"}


def _key(name):
    return IngredientNameMatcher.normalise(str(name or ""))


def _money(value):
    return f"${value:.2f}"


@dataclass(frozen=True)
class PriceGuess:
    price: float              # the price to start with (the median)
    low: float
    high: float
    count: int                # how many prices it's based on
    basis: str                # "yours", "same", "similar" or "typical"
    product: str = ""         # what to buy, when known for this ingredient
    examples: tuple = ()      # the similar ingredients' names

    # e.g. "Rough: similar items (chicken breast, chicken wing) cost $3.20–$6.50"
    def note(self) -> str:
        span = (_money(self.low) if self.low == self.high
                else f"{_money(self.low)}–{_money(self.high)}")
        if self.basis == "yours":
            return f"Your price: {_money(self.price)}"
        if self.basis == "same":
            recipes = f"{self.count} of your recipes" if self.count > 1 else "another recipe"
            return f"Estimate: {span} in {recipes}"
        if self.basis == "similar":
            return f"Rough: similar items ({', '.join(self.examples)}) cost {span}"
        return f"Very rough: nothing similar yet; most items cost {span}"

    # exact enough to keep when the user asks the AI for prices
    @property
    def trusted(self) -> bool:
        return self.basis in ("yours", "same")


class PriceEstimator:
    def __init__(self, recipe_store, price_store=None):
        self.__recipes = recipe_store
        self.__prices = price_store

    # {ingredient key: [(price, product, name), ...]} from every recipe in the library
    def __known(self):
        known = {}
        try:
            meals = self.__recipes.library() if self.__recipes is not None else []
        except sqlite3.Error:
            meals = []
        for meal in meals:
            for ingredient in meal.ingredients:
                price = ingredient.estimated_price_sgd or 0
                if price > 0:
                    known.setdefault(_key(ingredient.name), []).append(
                        (float(price), ingredient.product or "", ingredient.name))
        return known

    def __mine(self):
        if self.__prices is None:
            return {}
        try:
            return self.__prices.my_prices()
        except sqlite3.Error:
            return {}

    # one guess per name: {name: PriceGuess or None}
    def guesses(self, names) -> dict:
        known, mine = self.__known(), self.__mine()
        everything = sorted(price for entries in known.values() for price, _p, _n in entries)
        foods = {}
        for key in known:
            foods.setdefault(find_food(key), []).append(key)
        return {name: self.__guess(name, known, mine, everything, foods) for name in names}

    def guess(self, name):
        return self.guesses([name])[name]

    @staticmethod
    def __guess(name, known, mine, everything, foods):
        key = _key(name)
        if not key:
            return None
        report = mine.get(key)
        if report is not None:
            return PriceGuess(report.price, report.price, report.price, 1, "yours",
                              report.product)
        if key in known:
            prices = [price for price, _p, _n in known[key]]
            products = [product for _price, product, _n in known[key] if product]
            return PriceGuess(round(median(prices), 2), min(prices), max(prices),
                              len(prices), "same",
                              max(set(products), key=products.count) if products else "")
        # similar: the same food (chicken thigh ~ chicken breast), or the same last word
        food = find_food(key)
        similar = [k for k in foods.get(food, [])] if food else []
        if not similar:
            last = key.split()[-1]
            similar = [k for k in known if k.split()[-1] == last]
        if not similar:                     # shares a main word: chicken thigh ~ chicken wing
            words = set(key.split()) - _COMMON
            similar = [k for k in known if words & set(k.split())]
        if similar:
            prices = [price for k in similar for price, _p, _n in known[k]]
            names = sorted(similar, key=lambda k: -len(known[k]))[:3]
            return PriceGuess(round(median(prices), 2), min(prices), max(prices),
                              len(prices), "similar", examples=tuple(names))
        if len(everything) >= 4:
            quarter = len(everything) // 4
            low, high = everything[quarter], everything[-1 - quarter]
            return PriceGuess(round(median(everything), 2), low, high, len(everything),
                              "typical")
        return None

    # fills empty prices in imported ingredient rows (dicts with name/product/price) and
    # adds price_note and price_basis. Prices already typed are left alone
    def fill(self, rows) -> list[dict]:
        guesses = self.guesses([row.get("name", "") for row in rows])
        for row in rows:
            if str(row.get("price") or "").strip():
                continue
            found = guesses.get(row.get("name", ""))
            if found is None:
                row["price_note"] = "No price yet: type one, or get prices with AI"
                row["price_basis"] = ""
                continue
            row["price"] = f"{found.price:.2f}"
            if found.product and not str(row.get("product") or "").strip():
                row["product"] = found.product
            row["price_note"] = found.note()
            row["price_basis"] = found.basis
        return rows
