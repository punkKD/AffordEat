from datetime import date

from Meals.cooking_difficulty import LEVEL_NAMES
from Meals.nutrition import estimate, plan_estimate
from Meals.shop_sections import ORDER, section_name, section_of, share_text
from Prices.price_store import ingredient_key

# turns the app's objects into plain dictionaries the phone can read as JSON


def _iso(value):
    return value.isoformat() if isinstance(value, date) else value


def meal_json(meal) -> dict:
    data = meal.to_dict()
    level, _reasons = meal.difficulty_rating()
    data["difficulty_level"] = level
    data["difficulty_label"] = LEVEL_NAMES.get(level, "")
    found = estimate(meal)                     # rough, per serving; None if unknown
    data["nutrition"] = found.to_dict() if found else None
    return data


# a plan with its shopping list ticks: bought is {item name: pantry expiry date or None}
# my_prices: the household's own prices; shared: the shared prices plans use where the
# household has none (PriceStore.shared_in_use), both by ingredient key
def plan_json(plan, bought=None, *, plan_id=None, saved_on=None, my_prices=None,
              shared=None) -> dict:
    bought = bought or {}
    my_prices = my_prices or {}
    shared = shared or {}
    request = plan.request
    # in the order of the shop: fruit and vegetables first, then meat, ... (stable)
    items = sorted(plan.shopping_list, key=lambda item: ORDER.index(section_of(item.name)))
    ticked = [item for item in items if item.name in bought]
    total = round(plan.total_cost(), 2)
    return {
        "id": plan_id,
        "saved": plan_id is not None,
        "saved_on": saved_on,
        "meals": [meal_json(meal) for meal in plan.meals],
        "meals_asked": request.number_of_meals,
        "nutrition": _plan_nutrition(plan.meals),
        "spare_count": len(plan.spare_meals),
        "shopping_list": [{**item.to_dict(), "bought": item.name in bought,
                           "section": section_of(item.name),
                           "section_name": section_name(section_of(item.name)),
                           "pantry_expiry": _iso(bought.get(item.name)),
                           "my_price": price_json(my_prices.get(ingredient_key(item.name))),
                           "shared_price": _shared_json(shared, my_prices, item)}
                          for item in items],
        "budget": request.budget,
        "budget_mode": request.budget_mode,
        "spending_limit": request.spending_limit,
        "total": total,
        "remaining": round(request.budget - total, 2),
        "within_budget": plan.is_within_budget(),
        "within_limit": plan.is_within_spending_limit(),
        "spent": round(sum(item.estimated_price_sgd for item in ticked), 2),
        "bought_count": len(ticked),
        "share_text": share_text(items, bought, title=f"Shopping list · "
                                 f"{len(plan.meals)} meal{'s' if len(plan.meals) != 1 else ''}"),
        "item_count": len(items),
    }


def _plan_nutrition(meals):
    found = plan_estimate(meals)            # rough, for one person; None if unknown
    return found.to_dict() if found else None


# the shared price an item's estimate came from (Prices/shared_prices.py), or None
def _shared_json(shared, my_prices, item):
    key = ingredient_key(item.name)
    figure = shared.get(key)
    if figure is None or key in my_prices             or abs(figure.price - (item.estimated_price_sgd or 0)) > 0.005:
        return None
    return figure.to_json()


# a price the user entered (PriceReport), or None when the AI's estimate is used
def price_json(report) -> dict | None:
    if report is None:
        return None
    return {"ingredient": report.ingredient, "product": report.product, "price": report.price,
            "store": report.store, "channel": report.channel, "pack_size": report.pack_size,
            "on_promotion": report.on_promotion, "reported_at": report.reported_at,
            "where": report.where}


def pantry_item_json(item, today=None) -> dict:
    today = today or date.today()
    expiry = item.expiry_date
    return {
        "id": item.item_id,
        "name": item.name,
        "quantity": item.quantity,
        "unit": item.unit,
        "purchase_date": _iso(item.purchase_date),
        "expiry_date": _iso(expiry),
        "days_left": (expiry - today).days if expiry else None,
    }


def profile_json(profile) -> dict | None:
    if profile is None:
        return None
    cooking = profile.cooking
    return {
        **profile.to_dict(),
        "diet": profile.describe_diet(),
        "allergy_text": profile.describe_allergies(),
        "restriction_text": profile.describe_custom_restrictions(),
        "appliance_text": cooking.describe_appliances(),
        "cookware_text": cooking.describe_cookware(),
        "spice_text": cooking.describe_spice(),
        "skill_text": cooking.describe_skill(),
    }
