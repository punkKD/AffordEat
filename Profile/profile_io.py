import textwrap

from Meals.meal_plan_validator import MealPlanValidator
from Profile import allergen_catalog
from Profile.user_profile import UserProfile


# terminal questions for the saved diet and allergies.
# Uses IOManager for input, so Ctrl+C and empty answers behave like every other question
class ProfileIO:
    def __init__(self, io_manager):
        self.__io = io_manager

    # asks for a profile the first time the app runs; does nothing once one is saved
    def ensure_profile(self, store) -> UserProfile | None:
        profile = store.load()
        if profile is not None:
            return profile
        print("\nWelcome to Smart-Grocer! Let's set up your diet and allergies first.")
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

        # custom restrictions are added in the GUI; keep any that are saved
        custom = current.custom_restrictions if current is not None else []
        profile = UserProfile(dietary_requirements, allergies, custom)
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
