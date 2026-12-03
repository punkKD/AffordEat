from fastapi import FastAPI
from pydantic import BaseModel

from Kitchen import features as feature_list
from Kitchen.appliance import Appliance
from Meals.meal_plan_validator import MealPlanValidator
from Meals.recipe_levels import SPICE_NAMES
from Profile import allergen_catalog
from Profile.cooking_preferences import (APPLIANCES, COOKWARE, SKILL_DESCRIPTIONS,
                                         SPICE_DESCRIPTIONS)
from Profile.custom_restriction import CustomRestriction
from Profile.first_run import STEPS, finish_setup, setup_needed, steps_with_data
from Profile.user_profile import UserProfile

# My Kitchen and Diet & Allergies for the phone: the same profile and kitchen the desktop
# pages save (ProfileStore, ApplianceStore), so a change on one shows on the other.
# Also Getting started, the first-run steps (Profile/first_run.py)

SETUP_LINKS = {"profile": "#/diet", "kitchen": "#/kitchen", "my_pantry": "#/pantry"}


class CookingBody(BaseModel):
    appliances: list[str] | None = None
    cookware: list[str] | None = None
    max_difficulty: int | None = None
    spice_tolerance: int | None = None


class OtherBody(BaseModel):
    kind: str            # "other_appliance" or "other"
    name: str


class LookupBody(BaseModel):
    kind: str
    brand: str = ""
    model: str
    online: bool = False


class PickBody(BaseModel):
    index: int


class AbilitiesBody(BaseModel):
    appliance: str             # a ticked appliance, e.g. "air_fryer"
    features: list[str]        # what it can also do, e.g. ["bake", "steam"]


class ModelFeaturesBody(BaseModel):
    can_do: list[str]          # an exact model: what it can also do


class DietBody(BaseModel):
    dietary_requirements: list[str]


class AllergyBody(BaseModel):
    allergy: str


class RestrictionBody(BaseModel):
    name: str
    kind: str = "allergy"
    avoid: str           # foods, separated by commas
    note: str = ""


def appliance_json(appliance) -> dict:
    return {
        "id": appliance.id,
        "name": appliance.display_name,
        "kind": appliance.kind,
        "kind_label": feature_list.KINDS[appliance.kind],
        "best_for": [feature_list.label(f) for f in appliance.best_for],
        "can_do": [feature_list.label(f) for f in appliance.can_do],
        # for editing: feature keys, and what can be ticked (not what it's designed for)
        "can_do_keys": list(appliance.can_do),
        "choices": [{"key": f, "label": feature_list.label(f)} for f in feature_list.FEATURES
                    if f not in appliance.best_for],
        "capacity_litres": appliance.capacity_litres,
        "power_watts": appliance.power_watts,
        "source": appliance.source,
    }


def allergen_json(allergen) -> dict:
    return {"key": allergen.key, "name": allergen.name, "summary": allergen.summary,
            "examples": list(allergen.examples), "hidden_sources": list(allergen.hidden_sources)}


def add_profile_routes(app: FastAPI, context, locked):
    profiles = context.profile_store
    store = context.appliance_store
    lookup = context.appliance_lookup
    found = {"matches": []}      # the last lookup's models, until the user picks one

    def load():
        return profiles.load() or UserProfile()

    # ---------- getting started ----------

    @app.get("/api/setup")
    @locked
    def setup():
        has_data = steps_with_data(profiles, store, context.pantry_manager)
        return {"needed": setup_needed(profiles),
                "steps": [{"id": step, "icon": icon, "title": title, "text": text,
                           "button": button, "link": SETUP_LINKS[step],
                           "has_data": has_data[step]}
                          for step, icon, title, text, button in STEPS]}

    # "Start using AffordEat" (or skip): saves an empty profile if there is none
    @app.post("/api/setup/finish")
    @locked
    def finish():
        finish_setup(profiles)
        return {"needed": False}

    def change_cooking(**changes):
        profile = load()
        profiles.save(profile.with_cooking(profile.cooking.with_changes(**changes)))

    # ---------- My Kitchen ----------

    @app.get("/api/kitchen")
    @locked
    def kitchen():
        cooking = load().cooking
        appliances = store.list()
        named = [a for a in appliances if a.kind in feature_list.OTHER_KINDS and not a.model]
        return {
            "appliances": [{"key": key, "label": label, "on": key in cooking.appliances,
                            # what it can also do (the user's word), and what can be ticked
                            "abilities": cooking.abilities.get(key, []),
                            "ability_labels": [feature_list.label(f)
                                               for f in cooking.abilities.get(key, [])],
                            "choices": [{"key": f, "label": feature_list.label(f)}
                                        for f in feature_list.extra_choices(key)],
                            "usually": feature_list.usually_can(key)}
                           for key, (label, _words) in APPLIANCES.items()],
            "cookware": [{"key": key, "label": label, "on": key in cooking.cookware}
                         for key, (label, _words) in COOKWARE.items()],
            "others": {kind: [{"id": a.id, "name": a.display_name} for a in named
                              if a.kind == kind] for kind in feature_list.OTHER_KINDS},
            "models": [appliance_json(a) for a in appliances if a not in named],
            "skill": cooking.max_difficulty,
            "skill_options": SKILL_DESCRIPTIONS,
            "model_kinds": {k: v for k, v in feature_list.KINDS.items() if k != "other"},
            "lookup_available": lookup.available,
        }

    @app.put("/api/kitchen/cooking")
    @locked
    def save_cooking(body: CookingBody):
        changes = {key: value for key, value in body.model_dump().items() if value is not None}
        change_cooking(**changes)
        return kitchen()

    # what a ticked appliance can also do, e.g. an air fryer that bakes counts as an oven
    @app.put("/api/kitchen/abilities")
    @locked
    def save_abilities(body: AbilitiesBody):
        if body.appliance not in APPLIANCES:
            raise ValueError("Choose one of your appliances.")
        abilities = load().cooking.abilities
        abilities[body.appliance] = body.features
        change_cooking(abilities=abilities)
        return kitchen()

    # an exact model's abilities, changed after it was added
    @app.put("/api/kitchen/appliances/{appliance_id}/features")
    @locked
    def save_model_features(appliance_id: int, body: ModelFeaturesBody):
        mine = next((a for a in store.list() if a.id == appliance_id), None)
        if mine is None:
            raise LookupError("That appliance is no longer in your kitchen.")
        store.update_features(appliance_id, mine.best_for, body.can_do)
        return kitchen()

    @app.post("/api/kitchen/others")
    @locked
    def add_other(body: OtherBody):
        if body.kind not in feature_list.OTHER_KINDS:
            raise ValueError("Choose other appliance or other equipment.")
        name = " ".join(body.name.split())[:40]
        if not name:
            raise ValueError("Type what it is, e.g. bread maker.")
        name = name[:1].upper() + name[1:]
        if any(a.kind == body.kind and not a.model and a.display_name.lower() == name.lower()
               for a in store.list()):
            raise ValueError(f"{name} is already in your kitchen.")
        store.add(Appliance(body.kind, name=name, source="manual"))
        return kitchen()

    @app.delete("/api/kitchen/appliances/{appliance_id}")
    @locked
    def remove_appliance(appliance_id: int):
        if not store.remove(appliance_id):
            raise LookupError("That appliance is no longer in your kitchen.")
        return kitchen()

    # saved models are offered first for free; online=True asks the AI (one call).
    # Not under the lock: the AI can take a while and other screens must keep working
    @app.post("/api/kitchen/lookup")
    def look_up(body: LookupBody):
        if body.kind not in feature_list.KINDS or body.kind == "other":
            raise ValueError("Choose what kind of appliance it is.")
        if not body.model.strip():
            raise ValueError("Type the model, e.g. from the sticker on the back.")
        matches, used_ai = lookup.lookup(body.kind, body.brand, body.model,
                                         online=body.online)
        found["matches"] = matches
        return {"matches": [appliance_json(a) for a in matches], "used_ai": used_ai,
                "can_search_online": lookup.available and not used_ai}

    @app.post("/api/kitchen/models")
    @locked
    def add_model(body: PickBody):
        matches = found["matches"]
        if not 0 <= body.index < len(matches):
            raise LookupError("Look the model up again, then pick it.")
        store.add(matches[body.index])
        found["matches"] = []
        return kitchen()

    # ---------- Diet & Allergies ----------

    @app.get("/api/diet")
    @locked
    def diet():
        profile = profiles.load()
        current = profile or UserProfile()
        return {
            "saved": profile is not None,
            "dietary_requirements": current.dietary_requirements,
            "diet_options": MealPlanValidator.DIETARY_OPTIONS,
            "main_diets": sorted(MealPlanValidator.MAIN_DIETS),
            "allergies": [{"key": allergy, "label": UserProfile.allergy_label(allergy),
                           "entries": [allergen_json(e)
                                       for e in allergen_catalog.resolve(allergy)]}
                          for allergy in current.allergies],
            "common_allergies": [{"key": key, "name": allergen_catalog.get(key).name}
                                 for key in allergen_catalog.COMMON_KEYS],
            "restrictions": [r.to_dict() | {"kind_label": r.kind_label}
                             for r in current.custom_restrictions],
            "restriction_kinds": CustomRestriction.KINDS,
            "spice": current.cooking.spice_tolerance,
            "spice_options": {level: f"{SPICE_NAMES[level]}: {SPICE_DESCRIPTIONS[level]}"
                              for level in SPICE_NAMES},
        }

    @app.put("/api/diet/dietary")
    @locked
    def save_diet(body: DietBody):
        profiles.save(load().with_dietary_requirements(body.dietary_requirements))
        return diet()

    @app.get("/api/diet/allergen-search")
    def search_allergens(q: str = ""):
        return {"matches": [allergen_json(a) for a in allergen_catalog.search(q)]}

    @app.post("/api/diet/allergies")
    @locked
    def add_allergy(body: AllergyBody):
        profile = load()
        profiles.save(profile.with_allergies(profile.allergies + [body.allergy]))
        return diet()

    @app.delete("/api/diet/allergies/{allergy}")
    @locked
    def remove_allergy(allergy: str):
        profile = load()
        if allergy not in profile.allergies:
            raise LookupError(f"{allergy} is not in your allergies.")
        profiles.save(profile.with_allergies([a for a in profile.allergies if a != allergy]))
        return diet()

    @app.post("/api/diet/restrictions")
    @locked
    def add_restriction(body: RestrictionBody):
        restriction = CustomRestriction(body.name, body.avoid, body.kind, body.note)
        profile = load()
        profiles.save(profile.with_custom_restrictions(
            profile.custom_restrictions + [restriction]))
        return diet()

    @app.delete("/api/diet/restrictions/{name}")
    @locked
    def remove_restriction(name: str):
        profile = load()
        kept = [r for r in profile.custom_restrictions if r.name.lower() != name.lower()]
        if len(kept) == len(profile.custom_restrictions):
            raise LookupError(f"No restriction called {name}.")
        profiles.save(profile.with_custom_restrictions(kept))
        return diet()

    @app.put("/api/diet/spice")
    @locked
    def save_spice(body: CookingBody):
        if body.spice_tolerance is None:
            raise ValueError("Choose how much spice you like.")
        change_cooking(spice_tolerance=body.spice_tolerance)
        return diet()
