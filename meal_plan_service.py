import sqlite3

from Data.DataManager import DataManager
from Logic.logic_manager import LogicManager
from Meals.meal_plan import MealPlan
from Meals.meal_plan_request import MealPlanRequest
from Profile import allergen_catalog

# how many more meals than the plan needs the AI is asked for, so the user can swap
SPARE_MEALS = 3


# what the AI is told for one saved allergy: its name and the foods that contain it,
# e.g. "Crustaceans (shellfish): prawns, shrimp, ..., dried shrimp (hae bee), ..."
def describe_allergy(allergy: str) -> str:
    entries = allergen_catalog.resolve(allergy)
    if not entries:
        return allergy
    return "; ".join(
        f"{entry.name}: {', '.join(entry.examples + entry.hidden_sources)}" for entry in entries)


# the steps to turn a request into a meal plan:
# apply the saved diet and allergies, ask the AI, then apply the business rules
class MealPlanService:
    def __init__(self, ai_manager, logic_manager: LogicManager, data_manager: DataManager,
                 profile_store=None, recipe_store=None, appliance_store=None,
                 price_store=None):
        self.__ai_manager = ai_manager
        self.__logic_manager = logic_manager
        self.__data_manager = data_manager
        self.__profile_store = profile_store
        self.__recipe_store = recipe_store   # keeps every generated recipe (RecipeStore)
        self.__appliance_store = appliance_store   # My Kitchen (ApplianceStore)
        self.__price_store = price_store   # prices the user corrected (PriceStore)

    # persist=False lets the caller save later, e.g. after the user swaps meals
    # on_switch(failed, next) is passed to the AI manager: called when a provider fails
    def generate_plan(self, request: MealPlanRequest, *, persist: bool = True,
                      on_switch=None) -> MealPlan:
        if self.__profile_store is not None:
            request = self.__profile_store.apply_to(request)
        if self.__appliance_store is not None:
            request = self.__appliance_store.apply_to(request)

        ai_result = self.__ai_manager.generate_meal_plan(
            {
                "weekly_grocery_budget_sgd": request.budget,
                "number_of_meals": request.number_of_meals,
                # the extra meals are spares the user can swap in
                "meals_to_suggest": request.number_of_meals + SPARE_MEALS,
                "ingredients_at_home": request.ingredients_at_home,
                "dietary_requirements": request.dietary_requirements,
                "allergies": [describe_allergy(allergy) for allergy in request.allergies],
                "custom_restrictions": [
                    {"name": r.name, "type": r.kind_label, "avoid": r.avoid, "note": r.note}
                    for r in request.custom_restrictions
                ],
                **({"cooking": request.cooking_preferences.to_prompt()}
                   if request.cooking_preferences is not None else {}),
            },
            on_switch=on_switch,
        )
        meals = ai_result.get("meals", [])
        self.__use_my_prices(meals)
        meal_plan = self.__logic_manager.build_final_meal_plan(meals, request)
        if not meal_plan.meals:
            raise RuntimeError("No suitable meals were found. Please try again, or check "
                               "your diet, allergies and cooking preferences.")

        self.__keep_recipes(meal_plan)
        if persist:
            self.save_plan(meal_plan)
        return meal_plan

    # every generated recipe that fits the user (the plan's and the spares for swapping)
    # goes into the recipe library, so starting a new plan never loses them
    def __keep_recipes(self, meal_plan):
        if self.__recipe_store is None:
            return
        suitable = [meal for meal in meal_plan.meals + meal_plan.spare_meals
                    if self.__logic_manager.passes_meal_rules(meal, meal_plan.request)]
        try:
            self.__recipe_store.record(suitable)
        except sqlite3.Error:
            pass   # the plan still works; only the library missed these recipes

    # a plan made only from "My Recipes", without asking the AI: the same rules pick the
    # cheapest suitable recipes and build the shopping list from their saved prices
    def generate_plan_from_saved(self, request: MealPlanRequest, recipes, *,
                                 persist: bool = True) -> MealPlan:
        if self.__profile_store is not None:
            request = self.__profile_store.apply_to(request)
        if self.__appliance_store is not None:
            request = self.__appliance_store.apply_to(request)
        if not recipes:
            raise RuntimeError("You have no saved recipes yet. Save some from a meal plan first.")
        meals = [recipe.to_dict() for recipe in recipes]
        self.__use_my_prices(meals)
        meal_plan = self.__logic_manager.build_final_meal_plan(meals, request)
        if not meal_plan.meals:
            raise RuntimeError("None of your saved recipes fit your diet, allergies and "
                               "cooking preferences.")
        if persist:
            self.save_plan(meal_plan)
        return meal_plan

    # the user's own prices replace the AI's estimates before the budget is checked
    def __use_my_prices(self, meals):
        if self.__price_store is not None:
            self.__price_store.apply_to_meals(meals)

    # saves to the meal plan history and links the plan to its recipes
    def save_plan(self, meal_plan: MealPlan) -> None:
        plan_id = self.__data_manager.save_plan(meal_plan)
        if self.__recipe_store is not None and isinstance(plan_id, int):
            try:
                self.__recipe_store.link_plan(plan_id, meal_plan)
            except sqlite3.Error:
                pass

    def close(self) -> None:
        self.__ai_manager.close()
