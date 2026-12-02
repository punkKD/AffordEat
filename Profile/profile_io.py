import textwrap

from Meals.meal_plan_validator import MealPlanValidator
from Profile import allergen_catalog, cooking_preferences
from Profile.cooking_preferences import CookingPreferences
from Profile.user_profile import UserProfile


# terminal questions for the saved diet, allergies and cooking preferences.
# Uses IOManager for input, so Ctrl+C and empty answers behave like every other question
class ProfileIO:
    def __init__(self, io_manager):
        self.__io = io_manager

    # asks for a profile the first time the app runs; does nothing once one is saved
    def ensure_profile(self, store) -> UserProfile | None:
        profile = store.load()
        if profile is not None:
            return profile
        print("\nWelcome to Smart-Grocer! Let's set up your diet, allergies and kitchen first.")
        print("They are saved and used for every meal plan, so you only enter them once.")
        return self.edit_profile(store, None)

    # main menu option: shows the saved profile and lets the user change it
    def manage_profile(self, store) -> None:
        profile = store.load()
        if profile is not None:
            self.display_profile(profile)
            answer = self.__ask_yes_no("Would you like to change them? (y/n): ")
            if not answer:
                return
        self.edit_profile(store, profile)

    # asks for the diet and allergies and saves them; returns the new profile,
    # or the old one (possibly None) if the user cancels
    def edit_profile(self, store, current) -> UserProfile | None:
        dietary_requirements = self.__io._get_dietary_req()
        if dietary_requirements is None:
            print("Your diet and allergies were not changed.")
            return current
        allergies = self.ask_allergies()
        if allergies is None:
            print("Your diet and allergies were not changed.")
            return current

        cooking = self.ask_cooking()
        if cooking is None:
            print("Your diet and allergies were not changed.")
            return current

        # custom restrictions are added in the GUI; keep any that are saved
        custom = current.custom_restrictions if current is not None else []
        profile = UserProfile(dietary_requirements, allergies, custom, cooking)
        store.save(profile)
        print("\nSaved. Every meal plan will use:")
        self.display_profile(profile)
        return profile

    def ask_allergies(self) -> list[str] | None:
        print("\nFood allergies")
        print("Type them separated by commas, e.g. peanuts, prawns, milk, eggs, gluten, sesame.")
        print("Type none if you have none.")
        while True:
            typed = self.__io.get_user_input("Your allergies: ")
            if typed is None:
                return None
            try:
                allergies = UserProfile.parse_allergies(typed)
            except ValueError as error:
                print(f"{error} Please try again.")
                continue
            self.explain_allergies(allergies)
            return allergies

    # appliances, spice tolerance and cooking skill; None if the user cancels
    def ask_cooking(self) -> CookingPreferences | None:
        keys = list(cooking_preferences.APPLIANCES)
        print("\nKitchen appliances you have")
        for number, key in enumerate(keys, start=1):
            print(f"{number}. {cooking_preferences.APPLIANCES[key][0]}")
        print("0. Skip (recipes may use any appliance)")
        while True:
            typed = self.__io.get_user_input("Your appliances, e.g. 1, 4: ")
            if typed is None:
                return None
            choices = [part.strip() for part in typed.split(",") if part.strip()]
            if choices == ["0"]:
                appliances = []
                break
            if choices and all(c.isdigit() and 1 <= int(c) <= len(keys) for c in choices):
                appliances = [keys[int(c) - 1] for c in choices]
                break
            print(f"Enter numbers from 1 to {len(keys)} separated by commas, or 0 to skip.")

        print("\nSpice tolerance")
        for level, text in cooking_preferences.SPICE_DESCRIPTIONS.items():
            print(f"{level}. {text}")
        spice = self.__ask_number("How spicy can your food be? (0-3): ", 0, 3)
        if spice is None:
            return None

        print("\nCooking skill (recipes harder than this are left out)")
        for level, text in cooking_preferences.SKILL_DESCRIPTIONS.items():
            print(f"{level}. {text}")
        skill = self.__ask_number("Your cooking skill (1-3): ", 1, 3)
        if skill is None:
            return None
        return CookingPreferences(appliances, spice, skill)

    def __ask_number(self, question, low, high) -> int | None:
        while True:
            typed = self.__io.get_user_input(question)
            if typed is None:
                return None
            if typed.isdigit() and low <= int(typed) <= high:
                return int(typed)
            print(f"Please enter a number from {low} to {high}.")

    # what each allergy means and which foods will be avoided, e.g. prawns -> Crustaceans
    @staticmethod
    def explain_allergies(allergies) -> None:
        for allergy in allergies:
            entries = allergen_catalog.resolve(allergy)
            if not entries:
                print(f"\n  {allergy.capitalize()}: not in our list, so meals containing "
                      f"'{allergy}' will be removed.")
                continue
            for entry in entries:
                print(f"\n  {entry.name}")
                for line in (entry.summary,
                             "Avoid: " + ", ".join(entry.examples),
                             "Also found in: " + ", ".join(entry.hidden_sources)):
                    print(textwrap.fill(line, width=69, initial_indent="    ",
                                        subsequent_indent="    "))

    @staticmethod
    def display_profile(profile: UserProfile) -> None:
        print(f"  Diet: {profile.describe_diet()}")
        print(f"  Allergies: {profile.describe_allergies()}")
        if profile.custom_restrictions:
            print(f"  Custom restrictions: {profile.describe_custom_restrictions()}")
        print(f"  Appliances: {profile.cooking.describe_appliances()}")
        print(f"  Spice: {profile.cooking.describe_spice()}")
        print(f"  Cooking skill: {profile.cooking.describe_skill()}")

    # the parsed message mentioned a diet different from the saved one:
    # asks whether to save it. Returns the profile to use
    def offer_diet_update(self, store, profile, dietary_requirements) -> UserProfile | None:
        if not dietary_requirements:
            return profile
        try:
            MealPlanValidator.validate_dietary_requirements(dietary_requirements)
        except ValueError:
            return profile
        current = profile.dietary_requirements if profile is not None else []
        if sorted(dietary_requirements) == sorted(current):
            return profile

        names = ", ".join(MealPlanValidator.DIETARY_OPTIONS.get(code, code)
                          for code in dietary_requirements)
        print(f"\nYour message mentions: {names}.")
        if profile is not None:
            print(f"Your saved diet is: {profile.describe_diet()}.")
        if not self.__ask_yes_no("Save this as your diet for every meal plan? (y/n): "):
            print("Keeping your saved diet.")
            return profile
        updated = (profile or UserProfile()).with_dietary_requirements(dietary_requirements)
        # (keeps the saved allergies and custom restrictions)
        store.save(updated)
        print("Saved.")
        return updated

    def __ask_yes_no(self, question) -> bool:
        while True:
            answer = self.__io.get_user_input(question)
            if answer is None:
                return False
            if answer.lower() in ("y", "yes"):
                return True
            if answer.lower() in ("n", "no"):
                return False
            print("Please enter y or n.")
