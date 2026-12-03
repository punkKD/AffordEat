from pydantic import BaseModel, Field

from Profile.cooking_preferences import APPLIANCES, COOKWARE
from Recipes.recipe_edit import (UNITS, build_meal, equipment_needs, heat_source,
                                 ingredient_fields, join_equipment, split_equipment)

# The recipe editor on the phone: write a new recipe, edit your own, or save your own
# version of any other recipe (the original is never changed). Same rules as the
# desktop editor (Recipes/recipe_edit.py). No AI is used.

DIFFICULTY = ["Work it out for me", "Easy", "Medium", "Hard"]


def _pill(group, key):
    return f"{group}:{key}"


def _unpill(text):
    group, _, key = str(text).partition(":")
    items = dict((("appliance", APPLIANCES), ("cookware", COOKWARE))).get(group, {})
    return (group, key) if key in items else None


class IngredientBody(BaseModel):
    name: str = Field("", max_length=60)
    amount: str = Field("", max_length=20)
    unit: str = Field("", max_length=20)
    product: str = Field("", max_length=100)
    price: str = Field("", max_length=12)
    agar_agar: bool = False


class EquipmentWord(BaseModel):
    word: str = Field(max_length=60)
    needs: list[str] = []


class RecipeBody(BaseModel):
    original: str | None = None        # the recipe being edited; None for a new one
    name: str = Field("", max_length=80)
    servings: int = 1
    total_minutes: int = 0
    spice_level: int = 0
    difficulty: int = 0                # 0: work it out from the recipe
    ingredients: list[IngredientBody] = Field([], max_length=60)
    steps: list[str] = Field([], max_length=60)
    ticked: list[str] = []             # pills, e.g. "appliance:stovetop"
    others: list[str] = Field([], max_length=30)
    words: list[EquipmentWord] = []    # the recipe's own words, from GET /api/recipe-editor
    notes: str = Field("", max_length=1000)   # optional, just for the user
    save_anyway: bool = False          # save even if plans would skip it


class EquipmentBody(BaseModel):
    item: str = Field(min_length=1, max_length=40)


def add_recipe_routes(app, context, locked, find_recipe):
    recipes = context.recipe_store
    service = context.meal_plan_service

    def options():
        return {
            "appliances": [{"id": _pill("appliance", key), "name": name}
                           for key, (name, _words) in APPLIANCES.items()],
            "cookware": [{"id": _pill("cookware", key), "name": name,
                          "needs": sorted(_pill(*need) for need in heat_source(key))}
                         for key, (name, _words) in COOKWARE.items()],
            "units": UNITS, "spice": ["Not spicy", "Mild", "Medium", "Hot"],
            "difficulty": DIFFICULTY}

    @app.get("/api/recipe-editor")
    @locked
    def open_editor(name: str | None = None):
        if not name:
            return {"mode": "new", "original": None, "options": options(),
                    "recipe": {"name": "", "servings": 1, "total_minutes": 0,
                               "spice_level": 0, "difficulty": 0,
                               "ingredients": [], "steps": [], "notes": ""},
                    "equipment": {"ticked": [], "others": [], "words": []}}
        meal = find_recipe(name)
        own = recipes.is_own(meal.name)
        words, ticked, others = split_equipment(meal.equipment)
        return {
            "mode": "own" if own else "copy",
            "original": meal.name,
            "options": options(),
            "recipe": {"name": meal.name if own else f"{meal.name} (my version)",
                       "servings": meal.servings or 1,
                       "total_minutes": meal.total_minutes or 0,
                       "spice_level": max(0, min(3, meal.spice_level or 0)),
                       "difficulty": meal.difficulty or 0,
                       "ingredients": [ingredient_fields(i) for i in meal.ingredients],
                       "steps": list(meal.steps),
                       "notes": recipes.notes_for(meal.name) if own else ""},
            "equipment": {"ticked": sorted(_pill(*need) for need in ticked),
                          "others": others,
                          "words": [{"word": word, "needs": sorted(_pill(*n) for n in needs)}
                                    for word, needs in words]}}

    # what a typed piece of equipment counts as, e.g. "wok" -> Stovetop and Wok;
    # [] means it becomes its own "other" pill
    @app.post("/api/recipe-editor/equipment")
    @locked
    def equipment_for(body: EquipmentBody):
        item = " ".join(body.item.split())
        return {"word": item, "needs": sorted(_pill(*n) for n in equipment_needs(item))}

    @app.post("/api/recipes/own")
    @locked
    def save_recipe(body: RecipeBody):
        original = find_recipe(body.original) if body.original else None
        own = original is not None and recipes.is_own(original.name)
        ticked = {pill for pill in map(_unpill, body.ticked) if pill}
        words = [(w.word, {pill for pill in map(_unpill, w.needs) if pill})
                 for w in body.words]
        equipment = join_equipment(words, ticked, body.others)
        meal = build_meal(body.model_dump(), equipment, original)
        warnings = service.warnings_for(meal)
        if warnings and not body.save_anyway:
            return {"saved": False, "warnings": warnings}
        recipes.save_own(meal,
                         replacing=original.name if own else None,
                         based_on=original.name if original is not None and not own else None,
                         notes=body.notes)
        return {"saved": True, "name": meal.name, "warnings": warnings}

    # "deletes" one of the user's own recipes: it moves to Archived, where it can be
    # restored or deleted for good. Other recipes can only be unfavourited
    @app.delete("/api/recipes/{name}/own", status_code=204)
    @locked
    def delete_recipe(name: str):
        if not recipes.archive_own(name):
            raise LookupError(f"{name} isn't one of your own recipes.")

    @app.get("/api/archived-recipes")
    @locked
    def archived_recipes():
        return {"recipes": [{"name": meal.name, "archived_at": archived_at,
                             "ingredient_names": meal.ingredient_names()}
                            for meal, archived_at in recipes.archived()]}

    @app.post("/api/archived-recipes/{name}/restore", status_code=204)
    @locked
    def restore_recipe(name: str):
        if not recipes.restore(name):
            raise LookupError(f"{name} isn't in your Archived recipes.")

    @app.delete("/api/archived-recipes/{name}", status_code=204)
    @locked
    def delete_forever(name: str):
        if not recipes.delete_forever(name):
            raise LookupError(f"{name} isn't in your Archived recipes.")
