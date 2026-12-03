from Meals import cooking_difficulty
from Meals.ingredient import Ingredient


def _whole_number(value, low=0, high=None, default=0):
    # the AI sometimes sends "25", 25.0 or "25 min": keep what makes sense, else the default
    try:
        number = int(float(str(value).split()[0]))
    except (TypeError, ValueError, IndexError):
        return default
    number = max(low, number)
    return min(high, number) if high is not None else number


def _number_or_none(value):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def _flag(value):
    # true, "true", "yes" or 1 from the AI
    return value is True or str(value).strip().lower() in ("true", "yes", "1")


# the dishes of a family-style spread: [{"name": "Soy Sauce Chicken", "kind": "meat"}, ...],
# each with its own spice_level when the AI gave one, and not_for: the people it doesn't
# have to suit (names), when the plan let it skip their diet
def _dishes(value):
    if not isinstance(value, list):
        return []
    dishes = []
    for dish in value:
        name = str(dish.get("name") or "").strip() if isinstance(dish, dict) else str(dish).strip()
        if not name:
            continue
        found = {"name": name, "kind": ""}
        if isinstance(dish, dict):
            found["kind"] = str(dish.get("kind") or "").strip().lower()
            if dish.get("spice_level") is not None:
                found["spice_level"] = _whole_number(dish.get("spice_level"), 0, 3)
            not_for = _text_list(dish.get("not_for"))
            if not_for:
                found["not_for"] = not_for
        dishes.append(found)
    return dishes


def _text_list(value):
    if not isinstance(value, list):
        return []
    return [str(item).strip() for item in value if str(item).strip()]


# one meal from the AI's answer, e.g. Egg Fried Rice, its ingredients and its recipe.
# A family-style spread is one meal too: rice with a few shared dishes (dishes), their
# ingredients together and their steps in cooking order.
# The recipe fields are optional so plans saved before recipes existed still load
class Meal:
    def __init__(self, name, ingredients, *, servings=1, total_minutes=0,
                 advance_prep_minutes=0, advance_prep_note="", steps=None,
                 equipment=None, techniques=None, difficulty=None, spice_level=0,
                 dishes=None):
        self.__name = name
        self.__ingredients = ingredients      # list of Ingredient objects
        self.servings = servings
        self.total_minutes = total_minutes                # active + cooking time, minutes
        self.advance_prep_minutes = advance_prep_minutes  # waiting before cooking, e.g. marinating
        self.advance_prep_note = advance_prep_note        # e.g. "Marinate the chicken overnight"
        self.steps = list(steps or [])                    # method, one instruction per step
        self.equipment = list(equipment or [])            # e.g. ["wok", "rice cooker"]
        self.techniques = list(techniques or [])          # e.g. ["stir-fry", "steam"]
        self.difficulty = difficulty                      # the AI's own rating, 1-3 or None
        self.spice_level = spice_level                    # 0 not spicy .. 3 hot
        self.dishes = _dishes(dishes)                     # a family spread's dishes, else []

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

    # True when the AI sent a method, i.e. there is a recipe to show
    @property
    def has_recipe(self):
        return bool(self.steps)

    @property
    def is_spread(self):
        return bool(self.dishes)

    # ingredients whose amount can be eyeballed ("agar-agar")
    def agar_agar_ingredients(self):
        return [item.name for item in self.ingredients
                if not isinstance(item, dict) and item.agar_agar]

    def ingredient_names(self):
        return [item["name"] if isinstance(item, dict) else item.name
                for item in self.ingredients]

    # (level 1-3, reasons) using the beginner-difficulty tables of techniques and ingredients
    def difficulty_rating(self):
        return cooking_difficulty.rate(self.techniques, self.ingredient_names(),
                                       self.steps, self.difficulty)

    @classmethod
    def from_dict(cls, meal):
        # Convert the AI's ingredient dictionaries into Ingredient objects.
        ingredients = [
            Ingredient(
                item["name"],
                item["product"],
                item["estimated_price_sgd"],
                item.get("already_at_home", False),
                _number_or_none(item.get("quantity")),
                str(item.get("unit") or "").strip(),
                _flag(item.get("agar_agar")),
                str(item.get("dish") or ""),
            )
            for item in meal["ingredients"]
        ]
        difficulty = _whole_number(meal.get("difficulty"), 0, 3)
        return cls(
            meal["name"], ingredients,
            servings=_whole_number(meal.get("servings"), 1, default=1),
            total_minutes=_whole_number(meal.get("total_minutes")),
            advance_prep_minutes=_whole_number(meal.get("advance_prep_minutes")),
            advance_prep_note=str(meal.get("advance_prep_note") or "").strip(),
            steps=_text_list(meal.get("steps")),
            equipment=_text_list(meal.get("equipment")),
            techniques=_text_list(meal.get("techniques")),
            difficulty=difficulty or None,
            spice_level=_whole_number(meal.get("spice_level"), 0, 3),
            dishes=meal.get("dishes"),
        )

    def to_dict(self):
        data = {
            "name": self.name,
            "ingredients": [
                dict(item) if isinstance(item, dict) else item.to_dict()
                for item in self.ingredients
            ],
        }
        if self.has_recipe:
            data.update({
                "servings": self.servings,
                "total_minutes": self.total_minutes,
                "advance_prep_minutes": self.advance_prep_minutes,
                "advance_prep_note": self.advance_prep_note,
                "steps": list(self.steps),
                "equipment": list(self.equipment),
                "techniques": list(self.techniques),
                "difficulty": self.difficulty,
                "spice_level": self.spice_level,
            })
        if self.dishes:
            data["dishes"] = [dict(dish) for dish in self.dishes]
        return data
