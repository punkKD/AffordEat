from IO.known_ingredients import KNOWN_INGREDIENT_WORDS


NO_INGREDIENTS_VALUES = {"none", "no", "n/a"}


def is_known_ingredient(item: str) -> bool:
    for word in item.replace("-", " ").split():
        if any(form in KNOWN_INGREDIENT_WORDS for form in (word, word[:-1], word[:-2])):
            return True
    return False


def parse_ingredients(text: str) -> tuple[list[str], list[str]]:
    text = text.strip().lower()
    if text in NO_INGREDIENTS_VALUES:
        return [], []
    if not text:
        raise ValueError("Enter ingredients or type 'none' if you have none.")
    if "," not in text and len(text.split()) > 2:
        raise ValueError("Separate ingredients with commas, e.g. rice, eggs, garlic.")

    ingredients = []
    unrecognized = []
    for item in text.split(","):
        item = item.strip()
        if not item:
            raise ValueError("Do not leave empty entries between commas.")
        if any(char.isdigit() for char in item):
            raise ValueError(f"'{item}' is not valid. Ingredients cannot contain numbers.")
        if not all(char.isalpha() or char in " -'" for char in item):
            raise ValueError(f"'{item}' is not valid. Use only commas to separate ingredients.")

        if item not in ingredients:
            ingredients.append(item)
            if not is_known_ingredient(item):
                unrecognized.append(item)

    return ingredients, unrecognized
