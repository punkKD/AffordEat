# cooking for more than one person (a household's plan, see Accounts/):
#   - who's eating: their diets all apply, the mildest spice wins, and servings follow
#     the number of people (allergies of the whole household always apply)
#   - meal style: one dish per meal, or a family-style spread: rice with shared dishes
#     the user picks (a meat, a vegetable and a soup if they pick none)

SINGLE, FAMILY = "single", "family"
MEAL_STYLES = {
    SINGLE: ("One dish per meal", "Each meal is one complete dish, e.g. chicken rice."),
    FAMILY: ("Family-style spread", "Rice with a few shared dishes, like a meal at home."),
}

# key: (name shown, what the AI is told the dish should be)
FAMILY_DISHES = {
    "meat": ("Meat", "a meat dish, e.g. chicken, pork or beef"),
    "seafood": ("Fish or seafood", "a fish or seafood dish"),
    "vegetable": ("Vegetables", "a vegetable dish, e.g. stir-fried greens"),
    "soup": ("Soup", "a soup to share"),
    "tofu": ("Tofu", "a tofu dish"),
    "egg": ("Egg", "an egg dish, e.g. steamed egg or omelette"),
}
DEFAULT_DISHES = ["meat", "vegetable", "soup"]
MAX_DISHES = 4
MAX_PEOPLE = 12

# vegan is the strictest main diet, then vegetarian, then pescatarian
_MAIN_DIETS = ["vegan", "vegetarian", "pescatarian"]


def clean_dishes(dishes) -> list[str]:
    dishes = [dish for dish in FAMILY_DISHES if dish in set(dishes or [])]
    if len(dishes) > MAX_DISHES:
        raise ValueError(f"Choose up to {MAX_DISHES} dishes for a family-style spread.")
    return dishes or list(DEFAULT_DISHES)


def describe_dishes(dishes) -> str:
    return ", ".join(FAMILY_DISHES[dish][0].lower() for dish in dishes)


# everyone's diets at once, e.g. halal + vegetarian; of the main diets only the strictest
# is kept (vegan covers vegetarian), since they can't be combined otherwise
def combine_diets(*diet_lists) -> list[str]:
    combined = []
    for diets in diet_lists:
        combined += [diet for diet in diets if diet not in combined]
    main = next((diet for diet in _MAIN_DIETS if diet in combined), None)
    return [diet for diet in combined if diet not in _MAIN_DIETS or diet == main]


# what the AI is told about the meal style
def style_prompt(style, dishes, people) -> str:
    if style != FAMILY:
        return (f"one dish per meal: each meal is one complete dish for {people} "
                f"{'person' if people == 1 else 'people'}.")
    wanted = "; ".join(FAMILY_DISHES[dish][1] for dish in dishes)
    return (f"family-style spread: each meal is plain rice with {len(dishes)} shared "
            f"dishes, cooked together for {people} {'person' if people == 1 else 'people'}: "
            f"{wanted}.")
