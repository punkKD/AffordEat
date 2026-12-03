import functools
import mimetypes
import secrets
import sqlite3
from datetime import date
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from Accounts import session
from Accounts.account_store import FIRST_USER
from Meals.family_meals import (DEFAULT_DISHES, FAMILY_DISHES, MAX_DISHES, MAX_PEOPLE,
                                MEAL_STYLES, SINGLE)
from Meals.meal_plan_request import BUDGET_MODES, STRICT, MealPlanRequest
from Meals.meal_plan_validator import MealPlanValidator
from Pantry.ingredient_name_matcher import IngredientNameMatcher
from Pantry.pantry_item import PantryItem
from Pantry.shelf_life import estimate_expiry
from Prices.price_store import CHANNELS
from Profile.first_run import setup_needed
from Recipes.recipe_facts import work_out_facts
from server.account_routes import add_account_routes
from server.plan_state import Busy, HouseholdPlans
from server.profile_routes import add_profile_routes
from server.recipe_routes import add_recipe_routes
from server.receipt_routes import add_receipt_routes
from server.scan_routes import add_scan_routes
from server.to_json import meal_json, pantry_item_json, plan_json, price_json, profile_json

# The JSON API the phone uses. Every route is under /api and needs a person's login
# token, so others on the same Wi-Fi can't use the app (or its AI credits). The phone
# gets it once, by opening a /login?token=... link: the first person's is printed when
# the server starts, and everyone else's is made in Household. It is then kept in a
# cookie, and each request acts for that person and their household
# (Accounts/session.py).
#
# The phone screens themselves (web/) are served from / once they exist.

WEB_DIR = Path(__file__).resolve().parent.parent / "web"
mimetypes.add_type("application/manifest+json", ".webmanifest")   # the app manifest
COOKIE = "affordeat_token"
TOKEN_HEADER = "x-affordeat-token"


class PlanBody(BaseModel):
    budget: float
    number_of_meals: int
    ingredients: list[str] = []            # typed in, e.g. ["rice", "eggs"]
    pantry_items: list[str] = []           # names from My Pantry to cook with
    budget_mode: str = STRICT
    dietary_requirements: list[str] = []   # only used before a profile is saved
    people: int = Field(1, ge=1, le=MAX_PEOPLE)   # how many the meals are cooked for
    eaters: list[int] = []                 # household members eating (user ids)
    guests: list[int] = []                 # saved guests eating (Profile/guest_store.py)
    meal_style: str = SINGLE               # "single" or "family" (a family-style spread)
    family_dishes: list[str] = Field([], max_length=MAX_DISHES)
    # dishes of a spread some people skip: {"meat": ["user:2", "guest:5"]}
    dish_skips: dict[str, list[str]] = Field({}, max_length=MAX_DISHES)


class TickBody(BaseModel):
    name: str
    bought: bool


# what was actually paid (Meals/spending.py): item amounts and/or the receipt total.
# A blank (None) leaves that item out; everything sent replaces what was there
class SpendingBody(BaseModel):
    paid: dict[str, float | None] = Field({}, max_length=200)
    receipt_total: float | None = None


class RatingBody(BaseModel):
    rating: int = Field(ge=-1, le=1)       # 1 liked, -1 not for me, 0 not rated


class RatedMeal(BaseModel):
    name: str
    rating: int = Field(ge=-1, le=1)


class RatingsBody(BaseModel):
    ratings: list[RatedMeal] = Field([], max_length=30)


class SwapBody(BaseModel):
    meal_index: int


class SharingBody(BaseModel):
    sharing: bool


class PriceBody(BaseModel):
    ingredient: str
    price: float
    store: str
    channel: str = "in_store"
    product: str = ""
    pack_size: str = ""
    on_promotion: bool = False


class PantryBody(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    quantity: float = Field(1, ge=0.01, le=10000)
    unit: str = ""
    expiry_date: date | None = None        # None: estimated from the shelf-life list


class PantryChange(BaseModel):
    quantity: float | None = Field(None, ge=0.01, le=10000)
    unit: str | None = None
    expiry_date: date | None = None
    clear_expiry: bool = False


def create_app(context, *, token: str | None, run_job=None) -> FastAPI:
    app = FastAPI(title="AffordEat", docs_url="/api/docs", openapi_url="/api/openapi.json")
    service = context.meal_plan_service
    pantry = context.pantry_manager
    recipes = context.recipe_store
    accounts = context.account_store
    if token:
        accounts.set_token(FIRST_USER, token)    # the printed link stays the first person's
    state = HouseholdPlans(service, pantry, context.meal_swapper)
    app.state.plans = state

    # requests run in parallel threads; the stores keep lists in memory, so one at a time
    def locked(route):
        @functools.wraps(route)
        def run(*args, **kwargs):
            with state.lock:
                return route(*args, **kwargs)
        return run

    # ---------- access token ----------

    # who is asking: the person whose login token came with the request. Without a
    # server token (tests, or a private computer) it's the first person unless a token
    # says otherwise
    def person_for(given):
        person = accounts.person_for_token(given) if given else None
        if person is not None and not secrets.compare_digest(given.encode(),
                                                             person.token.encode()):
            person = None
        return person

    @app.middleware("http")
    async def check_token(request: Request, call_next):
        if not request.url.path.startswith("/api/"):
            return await call_next(request)
        given = request.headers.get(TOKEN_HEADER) or request.cookies.get(COOKIE) or ""
        person = person_for(given)
        if person is None and token:
            return JSONResponse({"detail": "Open your AffordEat login link to use it on "
                                           "this phone."}, status_code=401)
        acting = session.set_current(accounts.who(person.id if person else FIRST_USER))
        try:
            return await call_next(request)
        finally:
            session.reset_current(acting)

    @app.get("/login", include_in_schema=False)
    def login(request: Request):
        given = request.query_params.get("token", "")
        person = person_for(given)
        if token and person is None:
            return HTMLResponse("<p>That link is out of date. Ask someone in your household "
                                "for a new one (Household, then your name).</p>"
                                "<p><a href='/'>Try again</a></p>", status_code=401)
        response = RedirectResponse("/", status_code=303)
        response.set_cookie(COOKIE, given if person else "", max_age=365 * 24 * 3600,
                            httponly=True, samesite="lax")
        return response

    # ---------- errors the user can act on ----------

    @app.exception_handler(ValueError)
    @app.exception_handler(RuntimeError)
    async def bad_request(_request, error):
        return JSONResponse({"detail": str(error)}, status_code=400)

    @app.exception_handler(LookupError)
    async def not_found(_request, error):
        return JSONResponse({"detail": str(error).strip("'\"")}, status_code=404)

    @app.exception_handler(Busy)
    async def busy(_request, error):
        return JSONResponse({"detail": str(error)}, status_code=409)

    @app.exception_handler(sqlite3.Error)
    async def database_error(_request, error):
        return JSONResponse({"detail": f"Database error: {error}"}, status_code=500)

    # ---------- helpers ----------

    def build_request(body: PlanBody) -> MealPlanRequest:
        if body.budget_mode not in BUDGET_MODES:
            raise ValueError(f"Unknown budget mode: {body.budget_mode}")
        MealPlanValidator.validate_budget(body.budget)
        MealPlanValidator.validate_number_of_meals(body.number_of_meals)
        profile = context.profile_store.load()
        diet = profile.dietary_requirements if profile else list(body.dietary_requirements)
        MealPlanValidator.validate_dietary_requirements(diet)

        ingredients, seen = [], set()
        for name in body.ingredients + body.pantry_items:
            name = " ".join(name.split())
            key = IngredientNameMatcher.normalise(name)
            if name and key not in seen:
                ingredients.append(name)
                seen.add(key)
        # pantry items that go off soon are cooked first (ExpiringFirstRule)
        chosen = {IngredientNameMatcher.normalise(name) for name in body.pantry_items}
        expiry = {}
        for item in pantry.items:
            key = IngredientNameMatcher.normalise(item.name)
            if key in chosen and item.expiry_date is not None:
                expiry[item.name] = min(item.expiry_date, expiry.get(item.name, item.expiry_date))
        return MealPlanRequest(body.budget, body.number_of_meals, ingredients, diet,
                               pantry_expiry_dates=expiry, budget_mode=body.budget_mode,
                               people=body.people, eaters=body.eaters,
                               meal_style=body.meal_style, family_dishes=body.family_dishes,
                               guests=body.guests, dish_skips=body.dish_skips)

    def held_json(held):
        if held is None:
            return None
        prices = context.price_store
        return {**plan_json(held.plan, held.bought, plan_id=held.plan_id,
                            saved_on=held.saved_on, my_prices=prices.my_prices(),
                            shared=prices.shared_in_use()),
                **spending_json(held.plan_id)}

    # what was paid for a saved plan, and how it compares with the estimate
    def spending_json(plan_id):
        if plan_id is None:
            return {"spending": None, "paid": {}, "receipt_total": None}
        try:
            spending, compared = service.spending(plan_id)
        except (LookupError, sqlite3.Error):
            return {"spending": None, "paid": {}, "receipt_total": None}
        return {"spending": compared, **spending.to_json()}

    # for the home screen: the household's name and how many share it
    def household_summary():
        who = session.who()
        return {"name": accounts.household(who.household_id).name,
                "people": len(who.members),
                "me": accounts.person(who.user_id).name}

    # favourites first, then every other recipe ever generated or written
    def all_recipes():
        favourites = recipes.list()
        names = {recipe.name.lower() for recipe in favourites}
        return favourites, favourites + [recipe for recipe in recipes.library()
                                         if recipe.name.lower() not in names]

    def find_recipe(name):
        _favourites, everything = all_recipes()
        found = next((r for r in everything if r.name.lower() == name.lower()), None)
        if found is None:
            raise LookupError(f"No recipe called {name}.")
        return found

    # ---------- dashboard ----------

    @app.get("/api/summary")
    @locked
    def summary():
        with state.lock:
            current, draft, job = state.current, state.draft, state.job
            favourites, everything = all_recipes()
            return {
                "current": None if current is None else {
                    "id": current.plan_id, "saved_on": current.saved_on,
                    "meal_count": len(current.plan.meals),
                    "bought_count": sum(item.name in current.bought
                                        for item in current.plan.shopping_list),
                    "item_count": len(current.plan.shopping_list)},
                "has_draft": draft is not None,
                "job": None if job is None else job.to_json(),
                "expiring": [pantry_item_json(item) for item in pantry.get_expiring(3)
                             if not item.is_expired()],
                "expired": [pantry_item_json(item) for item in pantry.get_expired()],
                "pantry_count": len(pantry.items),
                "recipe_count": len(everything),
                "favourite_count": len(favourites),
                "profile": profile_json(context.profile_store.load()),
                "setup_needed": setup_needed(context.profile_store),   # first run
                "household": household_summary(),
            }

    @app.get("/api/profile")
    @locked
    def profile():
        return {"profile": profile_json(context.profile_store.load()),
                "budget_modes": {key: {"label": label, "description": text}
                                 for key, (label, text) in BUDGET_MODES.items()},
                "diet_options": MealPlanValidator.DIETARY_OPTIONS,
                # for "Who's eating?" and the meal style
                "members": [{"id": member.id, "name": member.name,
                             "me": member.id == session.user_id()}
                            for member in accounts.members(session.household_id())],
                "guests": [guest.to_json() for guest in context.guest_store.list()],
                "max_people": MAX_PEOPLE,
                "meal_styles": {key: {"label": label, "description": text}
                                for key, (label, text) in MEAL_STYLES.items()},
                "family_dishes": {key: label for key, (label, _ai) in FAMILY_DISHES.items()},
                "default_dishes": DEFAULT_DISHES, "max_dishes": MAX_DISHES}

    # ---------- meal plans ----------

    @app.get("/api/plan")
    @locked
    def get_plans():
        with state.lock:
            return {"current": held_json(state.current), "draft": held_json(state.draft),
                    "job": None if state.job is None else state.job.to_json()}

    @app.post("/api/plan/jobs", status_code=202)
    @locked
    def start_plan(body: PlanBody):
        request = build_request(body)
        return state.start_job(request, run_job).to_json()

    @app.get("/api/plan/jobs/{job_id}")
    @locked
    def job_status(job_id: str):
        with state.lock:
            job = state.job
            if job is None or job.id != job_id:
                raise LookupError("That meal plan job is not known (the server may have "
                                  "restarted). Please start again.")
            return {**job.to_json(),
                    "draft": held_json(state.draft) if job.status == "done" else None}

    @app.post("/api/plan/from-recipes")
    @locked
    def plan_from_recipes(body: PlanBody):
        request = build_request(body)
        _favourites, everything = all_recipes()
        return held_json(state.plan_from_recipes(request, everything))

    @app.post("/api/plan/draft/swap")
    @locked
    def swap(body: SwapBody):
        return held_json(state.swap(body.meal_index))

    @app.post("/api/plan/draft/save")
    @locked
    def save_draft():
        return held_json(state.save_draft())

    @app.delete("/api/plan/draft", status_code=204)
    @locked
    def discard_draft():
        state.discard_draft()

    @app.post("/api/plan/{which}/bought")
    @locked
    def tick(which: str, body: TickBody):
        return held_json(state.mark_bought(which, body.name, body.bought))

    # what the user actually paid for the current plan
    @app.post("/api/plan/current/spending")
    @locked
    def save_spending(body: SpendingBody):
        held = state.held("current")
        if held.plan_id is None:
            raise ValueError("Save the plan first.")
        service.remember_spending(held.plan_id, body.paid, body.receipt_total)
        return held_json(held)

    @app.post("/api/plan/current/finish", status_code=204)
    @locked
    def finish():
        state.finish_current()

    # ---------- past plans ----------

    @app.get("/api/history")
    @locked
    def history():
        return {"plans": service.past_plans(), "track_record": service.spending_track_record()}

    @app.get("/api/history/{plan_id}")
    @locked
    def past_plan(plan_id: int):
        found = service.past_plan(plan_id)
        if found is None:
            raise LookupError("That meal plan is no longer in your history.")
        plan, bought, saved_on, status = found
        return {**plan_json(plan, bought, plan_id=plan_id, saved_on=saved_on,
                            my_prices=context.price_store.my_prices(),
                            shared=context.price_store.shared_in_use()),
                **spending_json(plan_id), "status": status}

    @app.post("/api/history/{plan_id}/reuse")
    @locked
    def reuse(plan_id: int):
        return held_json(state.reuse(plan_id))

    # ---------- recipes ----------

    @app.get("/api/recipes")
    @locked
    def list_recipes():
        favourites, everything = all_recipes()
        favourite_names = {recipe.name.lower() for recipe in favourites}
        own = recipes.own_names()
        ratings = recipes.ratings()
        facts = work_out_facts(everything, pantry.get_ingredient_names(),
                               context.price_store)
        return {"archived_count": recipes.archived_count(), "recipes": sorted((
            {"name": recipe.name,
             "favourite": recipe.name.lower() in favourite_names,
             "own": recipe.name.lower() in own,
             "rating": ratings.get(recipe.name.lower(), 0),
             "ingredient_names": recipe.ingredient_names(),
             "facts": facts[recipe.name.lower()],
             # why plans would skip it (diet, allergies, kitchen); [] when it fits
             "warnings": service.warnings_for(recipe)}
            for recipe in everything), key=lambda r: r["name"].lower())}

    @app.get("/api/recipes/{name}")
    @locked
    def get_recipe(name: str):
        recipe = find_recipe(name)
        return {**meal_json(recipe),
                "favourite": recipes.is_saved(recipe.name),
                "own": recipes.is_own(recipe.name),
                "rating": recipes.rating_for(recipe.name),
                "notes": recipes.notes_for(recipe.name),
                "preferred_servings": recipes.servings_for(recipe.name),
                "warnings": service.warnings_for(recipe)}

    @app.put("/api/recipes/{name}/favourite", status_code=204)
    @locked
    def add_favourite(name: str):
        recipes.save(find_recipe(name))

    @app.delete("/api/recipes/{name}/favourite", status_code=204)
    @locked
    def remove_favourite(name: str):
        recipes.delete(find_recipe(name).name)

    # a thumbs up or down: plans pick liked recipes first and disliked ones last
    @app.put("/api/recipes/{name}/rating", status_code=204)
    @locked
    def rate_recipe(name: str, body: RatingBody):
        recipes.set_rating(find_recipe(name), body.rating)

    # several at once, e.g. "How were they?" after finishing a plan
    @app.post("/api/recipes/ratings", status_code=204)
    @locked
    def rate_recipes(body: RatingsBody):
        for rated in body.ratings:
            try:
                recipes.set_rating(find_recipe(rated.name), rated.rating)
            except LookupError:
                continue   # no longer in the library

    # ---------- prices the user corrected ----------

    # whether the prices this person enters count towards shared prices
    @app.get("/api/price-sharing")
    @locked
    def price_sharing():
        return {"sharing": context.price_store.sharing()}

    @app.post("/api/price-sharing")
    @locked
    def set_price_sharing(body: SharingBody):
        context.price_store.set_sharing(body.sharing)
        state.reprice_everyone()        # shared figures may change for everyone
        return {"sharing": context.price_store.sharing()}

    @app.get("/api/prices/{ingredient}")
    @locked
    def get_price(ingredient: str):
        return {"mine": price_json(context.price_store.my_price(ingredient)),
                "shared": [figure.to_json()
                           for figure in context.price_store.shared_for(ingredient)],
                "stores": context.price_store.stores(), "channels": CHANNELS}

    # the user's price is used for this ingredient in every plan from now on,
    # and in the open plans straight away
    @app.post("/api/prices")
    @locked
    def save_price(body: PriceBody):
        report = context.price_store.report(
            body.ingredient, body.product, body.price, body.store, body.channel,
            pack_size=body.pack_size, on_promotion=body.on_promotion)
        state.reprice_everyone()        # it may change a shared price too
        return {"mine": price_json(report)}

    # back to the AI's estimate from the next plan (the open plans keep this price)
    @app.delete("/api/prices/{ingredient}", status_code=204)
    @locked
    def reset_price(ingredient: str):
        if not context.price_store.reset(ingredient):
            raise LookupError(f"You haven't set a price for {ingredient}.")

    # ---------- pantry ----------

    @app.get("/api/pantry")
    @locked
    def list_pantry():
        pantry.load()
        items = sorted(pantry.items, key=lambda item: (item.expiry_date or date.max,
                                                       item.name.lower()))
        return {"items": [pantry_item_json(item) for item in items]}

    @app.post("/api/pantry", status_code=201)
    @locked
    def add_pantry_item(body: PantryBody):
        name = " ".join(body.name.split())
        today = date.today()
        expiry = body.expiry_date or estimate_expiry(name, today)
        stacked = pantry.add_item(PantryItem(name, body.quantity, body.unit, today, expiry))
        return {"stacked": stacked, **list_pantry()}

    def pantry_item(item_id):
        item = next((item for item in pantry.items if item.item_id == item_id), None)
        if item is None:
            raise LookupError("That pantry item is no longer there.")
        return item

    @app.patch("/api/pantry/{item_id}")
    @locked
    def change_pantry_item(item_id: int, body: PantryChange):
        item = pantry_item(item_id)
        if body.quantity is not None or body.unit is not None:
            quantity = item.quantity if body.quantity is None else body.quantity
            unit = item.unit if body.unit is None else body.unit
            pantry.update_amount(item.name, quantity, unit, item_id=item_id)
        if body.clear_expiry or body.expiry_date is not None:
            pantry.update_expiry(item.name, None if body.clear_expiry else body.expiry_date,
                                 item_id=item_id)
        return list_pantry()

    @app.delete("/api/pantry/{item_id}")
    @locked
    def remove_pantry_item(item_id: int):
        pantry_item(item_id)
        pantry.remove_item_by_id(item_id)
        return list_pantry()

    add_profile_routes(app, context, locked)   # My Kitchen, Diet & Allergies
    add_account_routes(app, context, locked, COOKIE)   # Household
    add_scan_routes(app, context, locked, list_pantry)   # Scan Items
    add_receipt_routes(app, context, locked, state, held_json)   # receipts
    add_recipe_routes(app, context, locked, find_recipe)   # recipe editor

    # ---------- the phone screens ----------

    if (WEB_DIR / "index.html").exists():
        app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="web")
    else:
        @app.get("/", include_in_schema=False)
        def placeholder():
            return HTMLResponse("<h1>AffordEat server is running</h1>"
                                "<p>The phone screens come next. The API is at "
                                "<a href='/api/docs'>/api/docs</a>.</p>")

    return app
