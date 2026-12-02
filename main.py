import sqlite3

from AI.provider_factory import ProviderConfigError
from IO.io_manager import IOManager
from Kitchen.kitchen_io import KitchenIO
from Meals.meal_plan_request import MealPlanRequest
from Pantry.pantry_io import PantryIO
from Profile.profile_io import ProfileIO
from Recipes.recipe_io import RecipeIO
from app_context import build_app_context


# creates the application objects once, then runs the terminal menu.
# The objects themselves are built in app_context.py, shared with the GUI
class SmartGrocerApp:
    def __init__(self, context=None):
        context = context or build_app_context()
        self.__io = IOManager()
        self.__pantry_io = PantryIO()
        self.__profile_io = ProfileIO(self.__io)
        self.__profiles = context.profile_store
        self.__recipe_io = RecipeIO(self.__io)
        self.__recipes = context.recipe_store       # My saved recipes
        self.__kitchen_io = KitchenIO(self.__io)
        self.__appliances = context.appliance_store  # My Kitchen
        self.__appliance_lookup = context.appliance_lookup
        self.__data = context.data_manager
        self.__pantry = context.pantry_manager
        self.__parser = context.prompt_parser
        self.__service = context.meal_plan_service
        self.__swapper = context.meal_swapper      # swaps a meal for a spare one (Trexi)
        self.__scanner = context.scanner           # None if no vision provider has a key
        self.__annotator = context.annotator
        self.__scan_dir = context.paths.scan_dir

    def run(self):
        # first run only: ask for the diet and allergies used by every plan
        self.__profile_io.ensure_profile(self.__profiles)
        # asks once about anything that expired since the last run
        self.__pantry_io.check_expired_items(self.__pantry)

        while True:
            choice = self.__io.show_main_menu()
            if choice is None or choice == "0":
                print("Goodbye!")
                return
            # a locked or read-only database stops only this action, not the app (Kah Ding)
            try:
                self.__run_choice(choice)
            except (sqlite3.Error, OSError) as error:
                self.__io.display_error(f"Could not read or save your data: {error}. "
                                        "Please try again.")

    def __run_choice(self, choice):
        if choice == "1":
            self.__plan_step_by_step()
        elif choice == "2":
            self.__plan_from_message()
        elif choice == "3":
            self.__pantry_io.update_pantry(self.__pantry)   # add or delete pantry items
        elif choice == "4":
            self.__scan_pantry_photo()
        elif choice == "5":
            self.__pantry_io.display_pantry(self.__pantry)
        elif choice == "6":
            self.__profile_io.manage_profile(self.__profiles)
        elif choice == "7":
            self.__recipe_io.manage_saved(self.__recipes)
        elif choice == "8":
            self.__plan_from_saved_recipes()
        elif choice == "9":
            self.__kitchen_io.manage(self.__appliances, self.__appliance_lookup)

    # ---------- getting the request ----------

    # step-by-step questions, offering last time's answers first (Phase 1 flow)
    def __plan_step_by_step(self):
        try:
            past_data = self.__data.get_past_data()      # PastData, or None if nothing saved
        except RuntimeError as error:                    # saved row is damaged: start fresh
            self.__io.display_error(f"{error} Starting with new inputs.")
            past_data = None
        request = None

        if past_data is not None:
            # use the pantry as it is now in the database, not the old saved list (Jerry)
            pantry_item_names = self.__pantry.get_ingredient_names()
            self.__io.display_past_data(past_data, pantry_item_names)
            reuse = self.__io.ask_reuse_previous()
            if reuse is None:
                return
            if reuse:
                request = self.__io.collect_changed_request(past_data, pantry_item_names)

        if request is None:
            # new inputs: show the pantry first, then ask for the full list of what they have (Jerry)
            self.__io.display_pantry_ingredients(self.__pantry.get_ingredient_names())
            request = self.__io.collect_user_inputs()
            if request is None:   # user cancelled a question
                return

        # new inputs or changed pantry items: ask before removing pantry items left out (Jerry).
        # If the pantry items weren't changed, nothing is left out, so nothing is asked
        self.__remove_untyped_pantry_items(request)
        self.generate_plan(request)

    # one typed message, read by PromptParser, then checked by the user
    def __plan_from_message(self):
        message = self.__io.get_plan_message()
        if message is None:
            return
        draft = self.__parser.parse(message)
        # shows what was understood, asks only for missing fields, lets the user fix any field
        request = self.__io.confirm_inputs(draft, self.__parser.missing_fields,
                                           self.__parser.errors)
        if request is None:
            return
        self.generate_plan(request)

    # no AI: the business rules pick the cheapest saved recipes that fit
    def __plan_from_saved_recipes(self):
        if not self.__has_profile():
            return
        recipes = self.__recipes.list()
        if not recipes:
            self.__io.display_error("You have no saved recipes yet. Make a meal plan and "
                                    "save the recipes you like first.")
            return
        print(f"\nPlanning from your {len(recipes)} saved "
              f"recipe{'s' if len(recipes) != 1 else ''}.")
        budget = self.__io.get_budget()
        if budget is None:
            return
        number_of_meals = self.__io.get_number_of_meals()
        if number_of_meals is None:
            return
        request = self.__add_pantry_items(MealPlanRequest(budget, number_of_meals, [], []))
        try:
            meal_plan = self.__service.generate_plan_from_saved(request, recipes, persist=False)
        except RuntimeError as error:
            self.__io.display_error(str(error))
            return
        self.__finish_plan(meal_plan)

    # the diet and allergies always come from the saved profile; they are only asked
    # here if none is saved yet (e.g. the first-run questions were cancelled)
    def __has_profile(self):
        if self.__profile_io.ensure_profile(self.__profiles) is not None:
            return True
        self.__io.display_error("Please set up your diet and allergies before planning.")
        return False

    # ---------- making the plan ----------

    def generate_plan(self, request):
        if not self.__has_profile():
            return
        self.__save_to_pantry(request)
        request = self.__add_pantry_items(request)

        profile = self.__profiles.load()
        if profile is not None:
            print("\nPlanning with your saved diet and allergies (change them with option 6):")
            self.__profile_io.display_profile(profile)
        print("\nGenerating your meal plan. Please wait...")

        try:
            # applies the saved diet and allergies, asks the AI, then applies the rules.
            # Saved after any swaps, below
            meal_plan = self.__service.generate_plan(request, persist=False)
        except RuntimeError as error:   # AI failed, unusable data, or no meal fits
            self.__io.display_error(str(error))
            return

        self.__finish_plan(meal_plan)

    # shows the plan, lets the user swap meals, saves it, then offers the recipes
    def __finish_plan(self, meal_plan):
        self.__show_plan(meal_plan)
        meal_plan = self.__swap_meals(meal_plan)   # meal swap (Trexi)
        self.__service.save_plan(meal_plan)        # save the final plan, after any swaps
        self.__recipe_io.browse_plan(meal_plan, self.__recipes)

    # shows the meal plan, grocery list and notes
    # (moved out of generate_plan by Trexi so the plan can be shown again after a swap)
    def __show_plan(self, meal_plan):
        self.__io.display_plan(meal_plan)
        self.__io.display_grocery_list(
            [item.to_dict() for item in meal_plan.shopping_list],
            meal_plan.total_cost(),
        )
        self.__io.display_plan_notes(meal_plan)

    # lets the user swap meals until they are happy with the plan (Trexi)
    def __swap_meals(self, meal_plan):
        while meal_plan.spare_meals:   # nothing to offer if the AI gave no spare meals
            meal_index = self.__io.ask_meal_to_swap(meal_plan)
            if meal_index is None:   # user is happy with the plan
                break
            new_plan = self.__swapper.swap(meal_plan, meal_index)
            if new_plan is None:
                self.__io.display_error("No other meal fits your budget and dietary requirements.")
                continue
            meal_plan = new_plan
            self.__show_plan(meal_plan)
        return meal_plan

    # the pantry is the source of truth for ingredients at home:
    # adds pantry items (not expired) to what the user typed, without repeats
    def __add_pantry_items(self, request):
        at_home = list(request.ingredients_at_home or [])
        for name in self.__pantry.get_ingredient_names():
            if name not in at_home:
                at_home.append(name)
        pantry_expiry_dates = {}
        for item in self.__pantry.items:
            if item.expiry_date is None or item.is_expired():
                continue
            previous_date = pantry_expiry_dates.get(item.name)
            if previous_date is None or item.expiry_date < previous_date:
                pantry_expiry_dates[item.name] = item.expiry_date
        return MealPlanRequest(
            request.budget, request.number_of_meals, at_home, request.dietary_requirements,
            pantry_expiry_dates={**request.pantry_expiry_dates, **pantry_expiry_dates},
            allergies=request.allergies,
            custom_restrictions=request.custom_restrictions,
            cooking_preferences=request.cooking_preferences,
        )

    # with new inputs the user types everything they have, so pantry items they left out may be
    # gone; asks before removing them from the pantry table (Jerry)
    def __remove_untyped_pantry_items(self, request):
        typed = [name.strip().lower() for name in request.ingredients_at_home or []]
        missing = []
        for name in self.__pantry.get_ingredient_names():
            # "egg" typed still matches "eggs" in the pantry, and the other way round
            if any(name in (t, t + "s", t + "es") or t in (name + "s", name + "es") for t in typed):
                continue
            if name not in missing:
                missing.append(name)
        if not missing or not self.__io.ask_remove_from_pantry(missing):
            return   # nothing left out, or the user wants to keep them / cancelled

        for name in missing:
            while self.__pantry.has_item(name):   # removes every item with this name
                self.__pantry.remove_item(name)
        print(f"Removed from your pantry: {', '.join(missing)}")

    # the ingredients at home ARE the pantry: typing them is just another way to add to it.
    # Saves any typed ingredient that isn't in the pantry yet, so "View my pantry" shows it (Jerry)
    def __save_to_pantry(self, request):
        new_names = []
        existing_names = []
        for name in request.ingredients_at_home or []:
            if name in new_names or name in existing_names:
                continue
            if self.__pantry.has_item(name):
                existing_names.append(name)
            else:
                new_names.append(name)

        if existing_names:
            bought_more = self.__pantry_io.ask_bought_more(self.__pantry, existing_names)
            new_names = [
                name for name in request.ingredients_at_home
                if name in new_names or name.lower() in bought_more
            ]
            new_names = list(dict.fromkeys(new_names))

        if not new_names:
            return

        print(f"\nPlease enter the details for: {', '.join(new_names)}")
        self.__pantry_io.display_shelf_life_guide()
        added = []
        for name in new_names:
            item = self.__pantry_io.ask_item_details(name)
            if item is None:
                print(f"Skipped {name.title()}, it was not saved to your pantry.")
                continue
            self.__pantry.add_item(item)
            added.append(name)
        if added:
            print(f"\nAdded to your pantry: {', '.join(added)}")

    # ---------- image scanning ----------

    def __scan_pantry_photo(self):
        if self.__scanner is None:
            self.__io.display_error(
                "Image scanning is unavailable. You can enter the items manually instead."
            )
            self.__offer_manual_entry()
            return

        while True:
            image_path = self.__io.get_image_path(str(self.__scan_dir))
            if image_path is None:
                return
            try:
                detections = self.__scanner.scan(image_path)
                break
            except KeyboardInterrupt:
                # Ctrl+C while waiting for the AI: stop this scan, keep the app running
                print("\nScan cancelled.")
                return
            except (FileNotFoundError, ValueError) as error:
                # a problem with the file: let the user pick another one
                self.__io.display_error(str(error))
                if not self.__io.ask_try_another_photo():
                    return
            except RuntimeError as error:
                # Gemini failed both tries (busy, or no answer within the time limit):
                # go straight to typing the items in
                self.__io.display_error(str(error))
                self.__offer_manual_entry()
                return

        # save a copy of the photo with numbered boxes, and open it if possible
        annotated_path = None
        if any(detection.boxes for detection in detections):
            try:
                annotated_path = self.__annotator.draw(self.__scanner.last_image, detections, image_path)
                self.__io.show_image(annotated_path)
            except OSError as error:
                # e.g. disk full or no permission: the list can still be checked without the picture
                self.__io.display_error(f"Couldn't save the boxed copy of the photo ({error.strerror or error}).")
                annotated_path = None

        # user confirms or removes items, then they are added with estimated expiry dates
        try:
            self.__pantry_io.add_scanned_items(self.__pantry, detections, annotated_path)
        except (sqlite3.Error, OSError) as error:
            # e.g. the database file is locked or read-only
            self.__io.display_error(f"Couldn't save the items to your pantry ({error}). Please try again.")

    # asks before opening manual pantry entry when scanning isn't possible
    def __offer_manual_entry(self):
        if self.__io.ask_type_items_instead():
            self.__pantry_io.add_pantry_items(self.__pantry)


def main() -> None:
    try:
        SmartGrocerApp().run()
    except (RuntimeError, ProviderConfigError) as error:
        print(f"Error: {error}")


if __name__ == "__main__":
    main()
