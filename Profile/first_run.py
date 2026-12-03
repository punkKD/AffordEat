from Profile.user_profile import UserProfile

# First run ("Getting started"), shared by the desktop (GUI/pages/welcome_page.py) and the
# phone (server/setup_routes.py): three steps that make meal plans fit the user. It shows
# until a profile is saved; finishing (or skipping) saves an empty one.

# (step, icon, title, what it's for, button)
STEPS = [
    ("profile", "♥", "Diet & Allergies",
     "Tell us what you can't eat. Every meal plan follows it, so this one matters most.",
     "Set my diet"),
    ("kitchen", "⌂", "My Kitchen",
     "Pick the appliances you have and how confident you are cooking, so recipes only "
     "use what's in your kitchen.", "Set up my kitchen"),
    ("my_pantry", "☷", "My Pantry",
     "Add what's already at home. Plans use it first, so you buy less.",
     "Add pantry items"),
]


def setup_needed(profile_store) -> bool:
    return profile_store.load() is None


# {step: True} for the steps that already hold something. A step the user opened also
# counts as done (no restrictions is a valid answer); the caller adds those
def steps_with_data(profile_store, appliance_store, pantry_manager) -> dict:
    try:
        profile = profile_store.load()
        has_diet = profile is not None and bool(
            profile.dietary_requirements or profile.allergies
            or profile.custom_restrictions)
        has_kitchen = bool(appliance_store.list()) or (
            profile is not None and bool(profile.cooking.appliances))
        has_pantry = bool(pantry_manager.get_ingredient_names())
    except Exception:
        has_diet = has_kitchen = has_pantry = False
    return {"profile": has_diet, "kitchen": has_kitchen, "my_pantry": has_pantry}


# saves a profile (even an empty one), so Getting started isn't shown again
def finish_setup(profile_store) -> None:
    if profile_store.load() is None:
        profile_store.save(UserProfile())
