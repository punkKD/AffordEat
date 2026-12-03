from dataclasses import dataclass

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


# ---------- dishes that don't have to suit everyone ----------
#
# In a family-style spread, a dish can be left for some of the people eating, e.g. a pork
# dish Mum (vegetarian) skips while the vegetables and soup suit her. Only diets, diet-type
# restrictions ("No beef") and spice are let go for that dish. Allergies never are: the
# dishes are cooked in one kitchen and shared at one table.
#
# Who skips a dish is chosen with the plan as {dish kind: [person]}, a person being
# "user:<id>" (someone in the household) or "guest:<id>" (a saved guest).

def person_key(kind, number) -> str:
    return f"{kind}:{number}"


# checks the skips chosen for the dishes; returns {dish: sorted people} for dishes someone
# skips. Everyone has to eat at least one of the dishes
def clean_skips(skips, dishes) -> dict:
    if not skips:
        return {}
    if not isinstance(skips, dict):
        raise ValueError("Choose who skips which dish.")
    cleaned = {}
    for dish, people in skips.items():
        if dish not in dishes:
            continue                      # not a dish in this spread
        people = sorted({str(p) for p in people or [] if str(p).strip()})
        if people:
            cleaned[dish] = people
    for person in {p for people in cleaned.values() for p in people}:
        if all(person in cleaned.get(dish, ()) for dish in dishes):
            raise ValueError("Everyone needs at least one dish they can eat. Let them "
                             "eat one of the dishes.")
    return cleaned


@dataclass(frozen=True)
class DishRule:
    dish: str                       # its kind, e.g. "meat"
    not_for: tuple                  # the names of the people skipping it
    diets: tuple                    # the diets of everyone else eating it
    skipped_restrictions: tuple     # names of diet-type restrictions it can ignore
    spice: int | None               # the mildest spice of everyone else eating it

    def to_prompt(self):
        prompt = {"not_for": list(self.not_for), "dietary_requirements": list(self.diets),
                  "ignore_custom_restrictions": list(self.skipped_restrictions)}
        if self.spice is not None:
            prompt["spice_tolerance"] = self.spice
        return prompt


# a person eating, for working out the rules: who they are and what they can't have
@dataclass(frozen=True)
class Eater:
    key: str
    name: str
    diets: tuple = ()
    diet_restrictions: tuple = ()   # names of their diet-type custom restrictions
    spice: int | None = None


# {dish: DishRule} for the dishes someone skips, from everyone eating. Raises ValueError
# when a dish is skipped by everyone eating it
def dish_rules(skips, eaters) -> dict:
    rules = {}
    keys = {eater.key for eater in eaters}
    for dish, skipping in skips.items():
        skipping = [key for key in skipping if key in keys]
        if not skipping:
            continue
        eating = [eater for eater in eaters if eater.key not in skipping]
        if not eating:
            raise ValueError(f"Someone has to eat the {FAMILY_DISHES[dish][0].lower()} dish.")
        still = {name for eater in eating for name in eater.diet_restrictions}
        skipped = sorted({name for eater in eaters if eater.key in skipping
                          for name in eater.diet_restrictions} - still)
        spices = [eater.spice for eater in eating if eater.spice is not None]
        rules[dish] = DishRule(
            dish, tuple(eater.name for eater in eaters if eater.key in skipping),
            tuple(combine_diets(*(eater.diets for eater in eating))), tuple(skipped),
            min(spices) if spices else None)
    return rules
