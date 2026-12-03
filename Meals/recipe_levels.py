from dataclasses import dataclass

from Meals import cooking_difficulty, nutrition

# the badges shown on a recipe. Time, steps, equipment and spice each have 3 levels;
# a higher level shows a fuller version of the same icon. A recipe that needs advance
# prep of 3 hours or more (marinating overnight, soaking, proofing) gets its own badge
TIME_LIMITS = (30, 60)           # minutes: level 1 up to 30, level 2 up to 60, level 3 above
STEP_LIMITS = (5, 10)            # level 1 up to 5 steps, level 2 up to 10, level 3 above
EQUIPMENT_LIMITS = (1, 2)        # level 1 one pot/pan/appliance, level 2 two, level 3 three+
ADVANCE_PREP_MINUTES = 180       # 3 hours or more of waiting before cooking can start

SPICE_NAMES = {0: "Not spicy", 1: "Mild", 2: "Medium", 3: "Hot"}


@dataclass(frozen=True)
class Badge:
    kind: str        # "time", "steps", "equipment", "spice", "difficulty", "agar_agar",
                     # "prep" or "nutrition"
    level: int       # 1-3 (agar_agar, prep and nutrition are always 1)
    label: str       # short text, e.g. "25 min"
    detail: str      # tooltip / longer text

    @property
    def icon_name(self):
        return self.kind if self.kind in ("prep", "agar_agar", "nutrition") \
            else f"{self.kind}_{self.level}"


def _level(value, limits):
    return 1 if value <= limits[0] else 2 if value <= limits[1] else 3


def time_badge(total_minutes):
    if not total_minutes:
        return None
    level = _level(total_minutes, TIME_LIMITS)
    text = (f"{total_minutes} min" if total_minutes < 60
            else f"{total_minutes // 60} h {total_minutes % 60} min".replace(" 0 min", ""))
    ranges = {1: "30 minutes or less", 2: "30 minutes to 1 hour", 3: "over 1 hour"}
    return Badge("time", level, text, f"Cooking time: {text} ({ranges[level]})")


def steps_badge(steps):
    count = len(steps or [])
    if not count:
        return None
    level = _level(count, STEP_LIMITS)
    ranges = {1: "5 or fewer", 2: "6 to 10", 3: "more than 10"}
    return Badge("steps", level, f"{count} steps", f"{count} steps ({ranges[level]})")


def equipment_badge(equipment):
    count = len(equipment or [])
    if not count:
        return None
    level = _level(count, EQUIPMENT_LIMITS)
    noun = "item" if count == 1 else "items"
    return Badge("equipment", level, f"{count} {noun}",
                 "Equipment: " + ", ".join(equipment))


def spice_badge(spice_level):
    if spice_level not in (1, 2, 3):
        return None
    return Badge("spice", spice_level, SPICE_NAMES[spice_level],
                 f"Spice level: {SPICE_NAMES[spice_level]}")


def difficulty_badge(level, reasons):
    name = cooking_difficulty.LEVEL_NAMES[level]
    detail = f"{name}: {cooking_difficulty.LEVEL_DESCRIPTIONS[level]}"
    if reasons:
        detail += " " + " ".join(reasons)
    return Badge("difficulty", level, name, detail)


def prep_badge(advance_prep_minutes, note=""):
    if (advance_prep_minutes or 0) < ADVANCE_PREP_MINUTES:
        return None
    hours = advance_prep_minutes / 60
    when = "overnight" if advance_prep_minutes >= 8 * 60 else f"{hours:g} h ahead"
    return Badge("prep", 1, f"Prep {when}",
                 f"Needs advance prep ({when}). " + (note or "Start this ahead of time."))


# "agar-agar" (Singlish for estimating by eye): some amounts don't need measuring
def agar_agar_badge(names):
    if not names:
        return None
    return Badge("agar_agar", 1, "Agar-agar",
                 "Agar-agar: no need to measure exactly. Eyeball the amounts of "
                 + ", ".join(names) + " to your taste.")


# rough calories per serving, worked out from the ingredients (Meals/nutrition.py)
def nutrition_badge(meal):
    found = nutrition.estimate(meal)
    if found is None:
        return None
    return Badge("nutrition", 1, found.label, found.detail)


# every badge that applies to a meal, in display order
def badges_for(meal):
    level, reasons = meal.difficulty_rating()
    badges = [
        time_badge(meal.total_minutes),
        steps_badge(meal.steps),
        equipment_badge(meal.equipment),
        spice_badge(meal.spice_level),
        difficulty_badge(level, reasons) if meal.has_recipe else None,
        agar_agar_badge(meal.agar_agar_ingredients()),
        prep_badge(meal.advance_prep_minutes, meal.advance_prep_note),
        nutrition_badge(meal),
    ]
    return [badge for badge in badges if badge is not None]
