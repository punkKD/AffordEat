from dataclasses import dataclass

from Pantry.ingredient_name_matcher import IngredientNameMatcher

# Rough nutrition per serving: calories, protein, carbs and fat, worked out on the device
# from a table of common foods (no AI, no cost). Amounts are turned into grams
# (150 g, 2 tbsp, 1 clove, 2 eggs), looked up per 100 g and divided by the servings.
# Ingredients the table doesn't know, or without an amount, are left out and named, so
# the figure says how rough it is. Values are for raw/uncooked food (rice as dry grains),
# rounded from common food composition tables (USDA FoodData Central, Singapore HPB).


@dataclass(frozen=True)
class Food:
    kcal: float
    protein: float
    carbs: float
    fat: float
    piece_g: float | None = None   # one piece, clove, slice or stalk, in grams (the part
                                   # you eat: a 90 g chicken wing is about 55 g without bone)
    density: float = 1.0           # grams per ml, for spoons, cups and ml


F = Food
# per 100 g. Names are singular and lowercase; the longest name found in an ingredient
# wins, then the one nearest its end ("rice vinegar" is vinegar, not rice)
FOODS = {
    # rice, noodles, bread, grains
    "rice": F(360, 7, 79, 0.6, density=0.85),
    "brown rice": F(362, 7.5, 76, 2.7, density=0.85),
    "glutinous rice": F(370, 6.8, 81, 0.6, density=0.85),
    "noodle": F(350, 12, 70, 2),
    "egg noodle": F(384, 14, 71, 4.4),
    "instant noodle": F(450, 9, 60, 19, piece_g=85),
    "rice noodle": F(360, 6, 80, 0.6),
    "bee hoon": F(360, 6, 80, 0.6),
    "kway teow": F(150, 2, 33, 0.5),
    "udon": F(130, 3, 27, 0.5, piece_g=200),
    "pasta": F(371, 13, 75, 1.5),
    "spaghetti": F(371, 13, 75, 1.5),
    "macaroni": F(371, 13, 75, 1.5),
    "bread": F(265, 9, 49, 3.2, piece_g=30),
    "wholemeal bread": F(250, 12, 43, 3.5, piece_g=30),
    "tortilla": F(310, 8, 52, 7, piece_g=45),
    "oat": F(389, 17, 66, 7, density=0.4),
    "flour": F(364, 10, 76, 1, density=0.53),
    "cornstarch": F(381, 0.3, 91, 0.1, density=0.55),
    "corn flour": F(381, 0.3, 91, 0.1, density=0.55),
    "breadcrumb": F(395, 13, 72, 5, density=0.45),
    "potato": F(77, 2, 17, 0.1, piece_g=170),
    "sweet potato": F(86, 1.6, 20, 0.1, piece_g=150),
    # meat and fish (raw)
    "chicken": F(165, 20, 0, 9, piece_g=150),
    "chicken breast": F(120, 22.5, 0, 2.6, piece_g=200),
    "chicken thigh": F(180, 19, 0, 11, piece_g=100),
    "chicken wing": F(203, 18, 0, 14, piece_g=55),
    "chicken drumstick": F(170, 19, 0, 10, piece_g=75),
    "minced chicken": F(145, 18, 0, 8),
    "pork": F(143, 21, 0, 6),
    "minced pork": F(263, 17, 0, 21),
    "pork belly": F(518, 9, 0, 53),
    "pork chop": F(200, 20, 0, 13, piece_g=150),
    "beef": F(200, 20, 0, 13),
    "minced beef": F(254, 17, 0, 20),
    "lamb": F(282, 17, 0, 23),
    "bacon": F(458, 12, 0.7, 45, piece_g=20),
    "ham": F(145, 21, 1.5, 6, piece_g=15),
    "sausage": F(300, 12, 2, 27, piece_g=50),
    "luncheon meat": F(315, 13, 3, 27, piece_g=40),
    "fish": F(90, 19, 0, 1.5, piece_g=150),
    "white fish": F(90, 19, 0, 1.5, piece_g=150),
    "fish fillet": F(90, 19, 0, 1.5, piece_g=150),
    "cod": F(82, 18, 0, 0.7, piece_g=150),
    "salmon": F(208, 20, 0, 13, piece_g=150),
    "mackerel": F(205, 19, 0, 14, piece_g=150),
    "tilapia": F(96, 20, 0, 1.7, piece_g=150),
    "tuna": F(116, 26, 0, 1, piece_g=150),
    "sardine": F(208, 25, 0, 11, piece_g=25),
    "prawn": F(85, 20, 0, 0.5, piece_g=15),
    "shrimp": F(85, 20, 0, 0.5, piece_g=15),
    "squid": F(92, 16, 3, 1.4),
    "fish ball": F(110, 9, 13, 2, piece_g=15),
    "fish cake": F(150, 11, 14, 5, piece_g=60),
    "crab stick": F(95, 7.6, 15, 0.5, piece_g=15),
    # eggs, tofu, beans
    "egg": F(143, 12.6, 0.7, 9.5, piece_g=55),
    "tofu": F(80, 8, 2, 4.8, piece_g=300),
    "firm tofu": F(144, 15, 3, 8.7, piece_g=300),
    "tau kwa": F(144, 15, 3, 8.7, piece_g=150),
    "baked bean": F(90, 4.8, 13, 0.4),
    "chickpea": F(139, 7, 22, 2.5),
    "lentil": F(352, 25, 63, 1),
    "red bean": F(337, 22, 62, 1),
    "edamame": F(121, 12, 9, 5),
    "peanut": F(567, 26, 16, 49),
    "peanut butter": F(588, 25, 20, 50, density=1.1),
    "sesame seed": F(573, 18, 23, 50, density=0.6),
    # vegetables and fruit
    "bok choy": F(13, 1.5, 2.2, 0.2, piece_g=100),
    "choy sum": F(20, 1.5, 3, 0.3, piece_g=100),
    "kai lan": F(26, 1.2, 4.7, 0.7, piece_g=100),
    "cabbage": F(25, 1.3, 6, 0.1, piece_g=900),
    "spinach": F(23, 2.9, 3.6, 0.4),
    "kangkong": F(19, 2.6, 3.1, 0.2),
    "lettuce": F(15, 1.4, 2.9, 0.2, piece_g=300),
    "broccoli": F(34, 2.8, 7, 0.4, piece_g=300),
    "cauliflower": F(25, 1.9, 5, 0.3, piece_g=500),
    "carrot": F(41, 0.9, 10, 0.2, piece_g=60),
    "onion": F(40, 1.1, 9, 0.1, piece_g=110),
    "shallot": F(72, 2.5, 17, 0.1, piece_g=15),
    "spring onion": F(32, 1.8, 7, 0.2, piece_g=15),
    "garlic": F(149, 6.4, 33, 0.5, piece_g=5),
    "ginger": F(80, 1.8, 18, 0.8, piece_g=10),
    "chilli": F(40, 1.9, 9, 0.4, piece_g=5),
    "tomato": F(18, 0.9, 3.9, 0.2, piece_g=120),
    "cherry tomato": F(18, 0.9, 3.9, 0.2, piece_g=15),
    "cucumber": F(15, 0.7, 3.6, 0.1, piece_g=200),
    "bell pepper": F(26, 1, 6, 0.3, piece_g=150),
    "capsicum": F(26, 1, 6, 0.3, piece_g=150),
    "green bean": F(31, 1.8, 7, 0.2, piece_g=6),
    "long bean": F(47, 2.8, 8, 0.4, piece_g=12),
    "pea": F(81, 5.4, 14, 0.4),
    "corn": F(86, 3.3, 19, 1.4, piece_g=150),
    "mushroom": F(22, 3.1, 3.3, 0.3, piece_g=15),
    "shiitake": F(34, 2.2, 7, 0.5, piece_g=15),
    "eggplant": F(25, 1, 6, 0.2, piece_g=250),
    "brinjal": F(25, 1, 6, 0.2, piece_g=250),
    "bean sprout": F(30, 3, 6, 0.2),
    "pumpkin": F(26, 1, 6.5, 0.1),
    "zucchini": F(17, 1.2, 3.1, 0.3, piece_g=200),
    "lemon": F(29, 1.1, 9, 0.3, piece_g=100),
    "lime": F(30, 0.7, 11, 0.2, piece_g=50),
    "banana": F(89, 1.1, 23, 0.3, piece_g=120),
    "apple": F(52, 0.3, 14, 0.2, piece_g=180),
    "avocado": F(160, 2, 9, 15, piece_g=150),
    "kimchi": F(15, 1.1, 2.4, 0.5),
    # dairy
    "milk": F(64, 3.3, 4.8, 3.6, density=1.03),
    "evaporated milk": F(134, 6.8, 10, 7.6, density=1.07),
    "condensed milk": F(321, 7.9, 54, 8.7, density=1.3),
    "yogurt": F(61, 3.5, 4.7, 3.3, density=1.03),
    "cream": F(340, 2, 3, 36, density=1.0),
    "butter": F(717, 0.9, 0.1, 81, density=0.95),
    "cheese": F(350, 23, 2, 28, piece_g=20),
    "cheddar": F(403, 25, 1.3, 33, piece_g=20),
    "mozzarella": F(280, 28, 3, 17, piece_g=20),
    "parmesan": F(431, 38, 4, 29, density=0.45),
    # oils, sauces, seasoning
    "oil": F(884, 0, 0, 100, density=0.92),
    "coconut milk": F(230, 2.3, 6, 24, density=1.0),
    "soy sauce": F(53, 8, 4.9, 0.6, density=1.15),
    "dark soy sauce": F(110, 4, 20, 0.1, density=1.2),
    "oyster sauce": F(51, 1.4, 11, 0.3, density=1.2),
    "fish sauce": F(35, 5, 3.6, 0, density=1.2),
    "ketchup": F(112, 1.7, 26, 0.4, density=1.15),
    "chilli sauce": F(90, 1, 20, 0.5, density=1.1),
    "sambal": F(150, 2, 15, 9, density=1.1),
    "mayonnaise": F(680, 1, 0.6, 75, density=0.95),
    "vinegar": F(18, 0, 0.1, 0, density=1.0),
    "sugar": F(387, 0, 100, 0, density=0.85),
    "brown sugar": F(380, 0.1, 98, 0, density=0.9),
    "honey": F(304, 0.3, 82, 0, density=1.42),
    "salt": F(0, 0, 0, 0, density=1.2),
    "pepper": F(251, 10, 64, 3.3, density=0.5),
    "black pepper": F(251, 10, 64, 3.3, density=0.5),
    "white pepper": F(296, 10, 69, 2.1, density=0.5),
    "garlic powder": F(331, 17, 73, 0.7, density=0.5),
    "curry powder": F(325, 14, 56, 14, density=0.45),
    "five spice": F(350, 10, 65, 8, density=0.45),
    "chilli flake": F(318, 12, 57, 17, density=0.45),
    "stock cube": F(250, 10, 25, 12, piece_g=10),
    "stock": F(5, 0.6, 0.5, 0.2),
    "broth": F(5, 0.6, 0.5, 0.2),
    "tomato paste": F(82, 4.3, 19, 0.5, density=1.1),
    "tomato sauce": F(30, 1.3, 6, 0.2),
    "water": F(0, 0, 0, 0),
}
# other names for the same food
ALIASES = {
    "scallion": "spring onion", "green onion": "spring onion", "aubergine": "eggplant",
    "cooking oil": "oil", "vegetable oil": "oil", "olive oil": "oil", "sesame oil": "oil",
    "canola oil": "oil", "sunflower oil": "oil", "peanut oil": "oil",
    "cheddar cheese": "cheddar", "mozzarella cheese": "mozzarella",
    "parmesan cheese": "parmesan", "pak choy": "bok choy", "pak choi": "bok choy",
    "chinese broccoli": "kai lan", "yellow noodle": "egg noodle", "mee": "egg noodle",
    "corn starch": "cornstarch", "beansprout": "bean sprout", "chili": "chilli",
    "chilli pepper": "chilli", "chicken stock": "stock", "vegetable stock": "stock",
    "ground pork": "minced pork", "ground beef": "minced beef", "ground chicken": "minced chicken",
    "mince pork": "minced pork", "minced meat": "minced pork",
}

GRAMS = {"g": 1, "gram": 1, "kg": 1000, "mg": 0.001}
MILLILITRES = {"ml": 1, "l": 1000, "litre": 1000, "liter": 1000, "tsp": 5, "teaspoon": 5,
               "tbsp": 15, "tablespoon": 15, "cup": 240}
TINY = {"pinch": 0.4, "dash": 0.6}                    # grams; too little to measure
PIECES = {"", "pc", "pcs", "piece", "whole", "clove", "slice", "stalk", "sprig", "leaf",
          "fillet", "thumb", "knob", "head", "stick", "egg"}
CAN_G = 400                                           # a standard can


def _normal(name):
    return IngredientNameMatcher.normalise(str(name or ""))


_KEYS = {_normal(key): key for key in FOODS} | {_normal(a): food for a, food in ALIASES.items()}


# the table's name for an ingredient, or None: "Light Soy Sauce" -> "soy sauce",
# "white fish fillet" -> "white fish", "rice vinegar" -> "vinegar"
def find_food(name) -> str | None:
    words = _normal(name).split()
    best = None
    for start in range(len(words)):
        for end in range(start + 1, len(words) + 1):
            key = _KEYS.get(" ".join(words[start:end]))
            if key is not None:
                found = (end - start, end, key)
                best = found if best is None or found[:2] > best[:2] else best
    return best[2] if best else None


# how many grams an amount is, or None when it can't be worked out
def grams(food: Food, quantity, unit) -> float | None:
    unit = IngredientNameMatcher.singular(str(unit or "").strip().lower().rstrip("."))
    if unit in TINY:
        return TINY[unit] * (quantity or 1)
    if quantity is None or quantity <= 0:
        return None
    if unit in GRAMS:
        return quantity * GRAMS[unit]
    if unit in MILLILITRES:
        return quantity * MILLILITRES[unit] * food.density
    if unit == "can":
        return quantity * CAN_G
    if unit in PIECES and food.piece_g:
        return quantity * food.piece_g
    return None


@dataclass(frozen=True)
class Nutrition:
    kcal: float        # per serving
    protein: float     # grams per serving
    carbs: float
    fat: float
    counted: int       # ingredients that went into it
    missing: tuple     # names left out (not in the table, or no amount)

    @property
    def total(self):
        return self.counted + len(self.missing)

    @property
    def label(self):
        return f"≈{round(self.kcal / 10) * 10:.0f} kcal"

    @property
    def detail(self):
        text = (f"About {round(self.kcal / 10) * 10:.0f} kcal per serving: "
                f"{self.protein:.0f} g protein, {self.carbs:.0f} g carbs, {self.fat:.0f} g fat.")
        if self.missing:
            text += f" Leaves out {', '.join(self.missing)}."
        return text + " A rough estimate."

    def to_dict(self):
        return {"kcal": round(self.kcal), "protein": round(self.protein, 1),
                "carbs": round(self.carbs, 1), "fat": round(self.fat, 1),
                "counted": self.counted, "missing": list(self.missing),
                "label": self.label}


def _field(item, name):
    return item.get(name) if isinstance(item, dict) else getattr(item, name, None)


# rough nutrition per serving of a meal, or None when nothing in it could be counted
def estimate(meal) -> Nutrition | None:
    totals = [0.0, 0.0, 0.0, 0.0]
    counted, missing = 0, []
    for item in meal.ingredients:
        name = str(_field(item, "name") or "")
        key = find_food(name)
        weight = grams(FOODS[key], _field(item, "quantity"), _field(item, "unit")) \
            if key else None
        if weight is None:
            missing.append(name)
            continue
        food = FOODS[key]
        for i, per_100 in enumerate((food.kcal, food.protein, food.carbs, food.fat)):
            totals[i] += per_100 * weight / 100
        counted += 1
    if not counted:
        return None
    servings = getattr(meal, "servings", 1) or 1
    return Nutrition(*(value / servings for value in totals), counted, tuple(missing))


# ---------- a whole plan ----------

# most adults need about 2,000 kcal a day (Singapore HPB, rounded), so one main meal is
# usually somewhere around this; shown as a guide, never used to judge or change a plan
MEAL_GUIDE_KCAL = (500, 800)


@dataclass(frozen=True)
class PlanNutrition:
    kcal: float          # what one person eats across every meal counted
    protein: float
    carbs: float
    fat: float
    meals_counted: int
    meals_left_out: tuple    # meals with nothing the table knows
    ingredients_left_out: int

    def per_meal(self, value):
        return value / self.meals_counted

    # share of the energy from protein, carbs and fat (4, 4 and 9 kcal per gram), in %
    @property
    def energy_split(self):
        energy = (self.protein * 4, self.carbs * 4, self.fat * 9)
        whole = sum(energy)
        if not whole:
            return (0, 0, 0)
        shares = [round(part / whole * 100) for part in energy]
        shares[1] += 100 - sum(shares)          # so they add up to 100
        return tuple(shares)

    @property
    def detail(self):
        return self.describe()

    # show_name: how a meal left out is written, e.g. in title case
    def describe(self, show_name=str):
        protein, carbs, fat = self.energy_split
        meals = "1 meal" if self.meals_counted == 1 else f"{self.meals_counted} meals"
        text = (f"Across {meals}, each person eats about {round(self.kcal, -1):,.0f} kcal and "
                f"{self.protein:.0f} g protein. Energy from protein {protein}%, carbs "
                f"{carbs}%, fat {fat}%.")
        if self.meals_left_out:
            text += f" Leaves out {', '.join(show_name(m) for m in self.meals_left_out)}."
        return text

    def to_dict(self):
        protein, carbs, fat = self.energy_split
        n = self.meals_counted
        return {"total": {"kcal": round(self.kcal), "protein": round(self.protein, 1),
                          "carbs": round(self.carbs, 1), "fat": round(self.fat, 1)},
                "per_meal": {"kcal": round(self.kcal / n), "protein": round(self.protein / n, 1),
                             "carbs": round(self.carbs / n, 1), "fat": round(self.fat / n, 1)},
                "energy_split": {"protein": protein, "carbs": carbs, "fat": fat},
                "meals_counted": n, "meals_left_out": list(self.meals_left_out),
                "ingredients_left_out": self.ingredients_left_out,
                "guide_kcal": list(MEAL_GUIDE_KCAL), "detail": self.detail}


# rough nutrition for one person across a plan's meals (each meal's per serving figure
# added up), or None when none of them could be counted
def plan_estimate(meals) -> PlanNutrition | None:
    totals = [0.0, 0.0, 0.0, 0.0]
    counted, left_out, missing = 0, [], 0
    for meal in meals:
        found = estimate(meal)
        if found is None:
            left_out.append(str(getattr(meal, "name", "") or "a meal"))
            continue
        for i, value in enumerate((found.kcal, found.protein, found.carbs, found.fat)):
            totals[i] += value
        counted += 1
        missing += len(found.missing)
    if not counted:
        return None
    return PlanNutrition(*totals, counted, tuple(left_out), missing)
