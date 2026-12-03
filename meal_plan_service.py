import sqlite3

from Accounts import session
from Data.DataManager import DataManager
from Logic.logic_manager import LogicManager
from Meals.grocery_item import GroceryItem
from Meals.meal import Meal
from Meals.meal_plan import MealPlan
from Meals.family_meals import FAMILY
from Meals.meal_plan_request import MealPlanRequest
from Meals.spending import Spending, track_record
from Profile import allergen_catalog

# how many more meals than the plan needs the AI is asked for, so the user can swap
SPARE_MEALS = 3
# how many liked and disliked recipe names the AI is told (newest ratings first)
RATED_FOR_AI = 12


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
        request, feedback = self.__with_ratings(request)

        ai_result = self.__ai_manager.generate_meal_plan(
            {
                "weekly_grocery_budget_sgd": request.budget,
                "budget_priority": request.budget_priority_prompt(),
                "number_of_meals": request.number_of_meals,
                "people_eating": request.people,
                "meal_style": request.meal_style_prompt(),
                **({"family_dishes": request.family_dishes} if request.family_dishes else {}),
                **({"dish_exceptions": {dish: rule.to_prompt()
                                        for dish, rule in request.dish_rules.items()}}
                   if request.dish_rules else {}),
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
                **({"recipe_feedback": feedback} if feedback else {}),
            },
            on_switch=on_switch,
        )
        meals = ai_result.get("meals", [])
        self.__label_dishes(meals, request)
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
        request, _feedback = self.__with_ratings(request)
        if not recipes:
            raise RuntimeError("You have no recipes yet. Make a meal plan with the AI first: "
                               "its recipes are kept for planning without it.")
        # a family-style plan uses saved spreads; a one-dish plan uses single dishes
        family = request.meal_style == FAMILY
        recipes = [recipe for recipe in recipes if recipe.is_spread == family]
        if not recipes:
            raise RuntimeError(
                "None of your recipes are family-style spreads yet. Make a family-style "
                "plan with the AI first: its spreads are kept for planning without it."
                if family else "All your recipes are family-style spreads. Choose "
                               "Family-style spread, or make a plan with the AI.")
        meals = [recipe.to_dict() for recipe in recipes]
        self.__label_dishes(meals, request)
        self.__use_my_prices(meals)
        meal_plan = self.__logic_manager.build_final_meal_plan(meals, request)
        if not meal_plan.meals:
            reasons = self.__logic_manager.explain_removed(meals, request)
            raise RuntimeError(
                f"None of your {len(recipes)} recipes can be used right now: "
                + ("; ".join(reasons) if reasons else "they don't fit your budget")
                + ". You can change this in Diet & Allergies or My Kitchen.")
        if persist:
            self.save_plan(meal_plan)
        return meal_plan

    # who each spread's dishes aren't for this time, e.g. "Not for Mum" on a pork dish
    # (Meals/family_meals.py); a saved spread's old labels are replaced
    @staticmethod
    def __label_dishes(meals, request):
        rules = request.dish_rules
        for meal in meals:
            for dish in meal.get("dishes") or []:
                if not isinstance(dish, dict):
                    continue
                rule = rules.get(str(dish.get("kind") or "").lower())
                if rule is not None:
                    dish["not_for"] = list(rule.not_for)
                else:
                    dish.pop("not_for", None)

    # what about one recipe doesn't suit the user (diet, allergies, kitchen, spice,
    # skill), e.g. to warn while they write their own. [] when it fits
    def warnings_for(self, meal) -> list[str]:
        request = MealPlanRequest(1, 1, [], [])
        if self.__profile_store is not None:
            request = self.__profile_store.apply_to(request)
        if self.__appliance_store is not None:
            request = self.__appliance_store.apply_to(request)
        reasons = self.__logic_manager.explain_removed([meal], request)
        return [reason.removeprefix("1 ") for reason in reasons]

    # the user's thumbs up and down: the rules put liked recipes first, and the AI is
    # told the newest few, e.g. {"liked": ["Egg Fried Rice"], "disliked": [...]}
    def __with_ratings(self, request):
        if self.__recipe_store is None:
            return request, {}
        try:
            rated = self.__eaters_ratings(request)
        except sqlite3.Error:
            return request, {}
        feedback = {}
        for key, value in (("liked", 1), ("disliked", -1)):
            names = [name for name, rating in rated if rating == value][:RATED_FOR_AI]
            if names:
                feedback[key] = names
        ratings = {name.lower(): rating for name, rating in rated}
        return request.with_ratings(ratings), feedback

    # [(name, rating), ...] newest first for everyone eating: a meal anyone eating
    # disliked counts as disliked, else one anyone liked counts as liked
    def __eaters_ratings(self, request):
        rated = self.__recipe_store.rated()
        others = [eater for eater in request.eaters if eater != session.user_id()
                  and eater in session.who().members]
        if not others:
            return rated
        combined = dict(rated)
        order = [name for name, _rating in rated]
        for eater in others:
            for name, rating in self.__recipe_store.rated(eater):
                if name not in combined:
                    order.append(name)
                combined[name] = min(combined.get(name, rating), rating)
        return [(name, combined[name]) for name in order]

    # the user's own prices replace the AI's estimates before the budget is checked
    def __use_my_prices(self, meals):
        if self.__price_store is not None:
            self.__price_store.apply_to_meals(meals)

    # the plan with the user's latest prices put in, so totals and the budget are
    # up to date after they correct a price (the plan itself is not changed)
    def reprice(self, meal_plan: MealPlan) -> MealPlan:
        if self.__price_store is None:
            return meal_plan

        def repriced(meals):
            dicts = [meal.to_dict() for meal in meals]
            self.__use_my_prices(dicts)
            return [Meal.from_dict(meal) for meal in dicts]

        shopping = [{"ingredients": [item.to_dict() for item in meal_plan.shopping_list]}]
        self.__use_my_prices(shopping)
        return MealPlan(repriced(meal_plan.meals),
                        [GroceryItem(entry["name"], entry["product"],
                                     entry["estimated_price_sgd"])
                         for entry in shopping[0]["ingredients"]],
                        meal_plan.request, repriced(meal_plan.spare_meals))

    # saves to the meal plan history and links the plan to its recipes; it becomes the
    # current plan. bought: the shopping-list items already ticked. Returns the plan id
    def save_plan(self, meal_plan: MealPlan, bought=None) -> int | None:
        plan_id = self.__data_manager.save_plan(meal_plan, bought)
        if self.__recipe_store is not None and isinstance(plan_id, int):
            try:
                self.__recipe_store.link_plan(plan_id, meal_plan)
            except sqlite3.Error:
                pass
        return plan_id

    # the saved plan the user is cooking from, rebuilt after a restart, or None:
    # (plan id, MealPlan with its spare meals for swapping, bought items, date saved)
    def current_plan(self):
        if self.__data_manager is None:
            return None
        found = self.__data_manager.get_current_plan()
        if found is None:
            return None
        plan_id, past, bought = found
        return plan_id, self.__rebuild(plan_id, past), bought, past.get_data("date_created")

    # a saved plan as a MealPlan again, with its spare meals and the user's latest prices
    def __rebuild(self, plan_id, past):
        spares = []
        if self.__recipe_store is not None:
            try:
                spares = self.__recipe_store.recipes_for_plan(plan_id, "spare")
            except sqlite3.Error:
                spares = []
        shopping = [GroceryItem(item["name"], item.get("product", ""),
                                float(item["estimated_price_sgd"]))
                    for item in past.get_data("shopping_list")]
        plan = MealPlan(past.get_meals(), shopping, past.to_request(), spares)
        try:
            plan = self.reprice(plan)      # prices corrected since it was saved
        except sqlite3.Error:
            pass
        return plan

    # ---------- past plans ----------

    # the newest saved plans first: id, date, status, meal names, total, items bought
    def past_plans(self, limit: int = 50) -> list[dict]:
        return self.__data_manager.list_plans(limit)

    # one saved plan to look at: (MealPlan, bought, date saved, status), or None
    def past_plan(self, plan_id: int):
        found = self.__data_manager.get_plan(plan_id)
        if found is None:
            return None
        plan_id, past, bought, status = found
        return self.__rebuild(plan_id, past), bought, past.get_data("date_created"), status

    # cooks a past plan again: a fresh copy is saved and becomes the current plan
    # (today's date, the user's latest prices, nothing bought yet). The old plan stays
    # in the history as it was. Returns the new plan's id
    def reuse_plan(self, plan_id: int) -> int | None:
        found = self.past_plan(plan_id)
        if found is None:
            raise LookupError("That meal plan is no longer in your history.")
        plan = found[0]
        fresh = MealPlan(plan.meals, plan.shopping_list, plan.request, plan.spare_meals)
        return self.save_plan(fresh)

    # the user finished cooking from this plan
    def finish_plan(self, plan_id: int) -> None:
        self.__data_manager.set_status(plan_id, "completed")

    # the user started a new plan instead of this one
    def replace_plan(self, plan_id: int) -> None:
        self.__data_manager.set_status(plan_id, "replaced")

    def remember_bought(self, plan_id: int, bought: dict) -> None:
        self.__data_manager.set_bought(plan_id, bought)

    # ---------- what was actually spent (Meals/spending.py) ----------

    # (Spending, comparison or None) for a saved plan; LookupError if it's gone
    def spending(self, plan_id: int):
        found = self.__data_manager.get_spending(plan_id)
        if found is None:
            raise LookupError("That meal plan is no longer in your history.")
        spending, items = found
        return spending, spending.compare(items)

    # saves what was paid: item amounts ({name: amount}, blanks ignored) and/or the
    # receipt total. Returns (Spending, comparison or None)
    def remember_spending(self, plan_id: int, paid=None, receipt_total=None):
        found = self.__data_manager.get_spending(plan_id)
        if found is None:
            raise LookupError("That meal plan is no longer in your history.")
        _old, items = found
        spending = Spending.clean(paid, receipt_total, [item.get("name") for item in items])
        self.__data_manager.set_spending(plan_id, spending)
        return spending, spending.compare(items)

    # a scanned receipt (Prices/receipts.py) towards what was paid: paid {item: amount}
    # and the receipt's total. mode "add" for another receipt (amounts are added to what
    # was entered before), "replace" for the same receipt again (they take its place)
    def add_receipt(self, plan_id: int, paid=None, receipt_total=None, mode="add"):
        if mode not in ("add", "replace"):
            raise ValueError("Choose whether to add the receipt or replace what was entered.")
        old, _compared = self.spending(plan_id)
        merged, total = dict(old.paid), old.receipt_total
        for name, amount in (paid or {}).items():
            merged[name] = round(amount + (merged.get(name, 0) if mode == "add" else 0), 2)
        if receipt_total is not None:
            total = round(receipt_total + (total or 0 if mode == "add" else 0), 2)
        return self.remember_spending(plan_id, merged, total)

    # how far off the estimates have been across past plans, or None
    def spending_track_record(self, limit: int = 20):
        return track_record([plan.get("spending") for plan in self.past_plans(limit)])

    def close(self) -> None:
        self.__ai_manager.close()
