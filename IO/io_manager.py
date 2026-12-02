import math
import os
import subprocess
import sys
import textwrap
from datetime import date, datetime

from IO.PromptParser.budget_text import get_budget_range
from IO.ingredient_input import parse_ingredients
from Meals.grocery_item import GroceryItem
from Meals.meal_plan import MealPlan
from Meals.meal_plan_notes import get_plan_notes
from Recipes.recipe_io import badge_text
from Meals.meal_plan_request import MealPlanRequest   # created by IOManager.collect_user_inputs() (Jerry)

class IOManager:
    # Collect user input and display application output in the terminal.

    def display_grocery_list(self, grocery_list: list, total_cost: float) -> None: #Xie Loong
        print()                                              
        title = "GROCERY LIST".center(69)
        print(title)

        # Check grocery list is stored as a list.
        if not isinstance(grocery_list, list):
            print("Unable to display grocery list. Grocery data is invalid.")
            return

        # The new plan uses GroceryItem objects. Saved plans still use dictionaries.
        grocery_list = [item.to_dict() if isinstance(item, GroceryItem) else item for item in grocery_list]

        # Total cost must be a normal number and cannot be negative.
        if (not isinstance(total_cost, (int, float))
                or isinstance(total_cost, bool)
                or not math.isfinite(total_cost)
                or total_cost < 0):
            print("Unable to display grocery list. Total cost is invalid.")
            return

        # If list is empty, user does not need to buy anything.
        if not grocery_list:
            print("No groceries are required.")
            print(f"Estimated total (SGD): ${total_cost:.2f}")
            return

        # Check every grocery item before displaying anything.
        for item in grocery_list:
            if not isinstance(item, dict):
                print("Unable to display grocery list. Grocery data is invalid.")
                return

            # Each grocery item must have name, product and estimated price.
            required_fields = ["name", "product", "estimated_price_sgd"]
            if not all(field in item for field in required_fields):
                print("Unable to display grocery list. Grocery data is incomplete.")
                return

            # Name and product must be text and cannot be empty.
            name_is_valid = isinstance(item["name"], str) and item["name"].strip() != ""
            product_is_valid = (
                isinstance(item["product"], str)
                and item["product"].strip() != ""
            )

            # Estimated price must be a normal number and cannot be negative.
            price_is_valid = (
                isinstance(item["estimated_price_sgd"], (int, float))
                and not isinstance(item["estimated_price_sgd"], bool)
                and math.isfinite(item["estimated_price_sgd"])
                and item["estimated_price_sgd"] >= 0
            )

            # If any item check fail, reject the grocery data.
            if not name_is_valid or not product_is_valid or not price_is_valid:
                print("Unable to display grocery list. Grocery data is invalid.")
                return

        # Make each column wide enough for its heading and items.
        number_width = max(3, len(str(len(grocery_list))) + 1)
        name_width = max(len("Ingredient"), max(len(item["name"].strip().title()) for item in grocery_list))
        price_width = max(
            len("Price (SGD)"), len(f"${total_cost:.2f}"),
            max(len(f"${item['estimated_price_sgd']:.2f}") for item in grocery_list),
        )
        # Product gets the rest of the 69 characters (2 spaces between each of the 4 columns),
        # and wraps onto more lines if needed.
        product_width = max(len("Product"), 69 - number_width - name_width - price_width - 6)
        heading = (
            f"{'No.':<{number_width}}  {'Ingredient':<{name_width}}  "
            f"{'Product':<{product_width}}  {'Price (SGD)':>{price_width}}"
        )
        separator = "-" * len(heading)
        print(separator)
        print(heading)
        print(separator)

        # Keep the product's original spelling and align prices on the right.
        for number, item in enumerate(grocery_list, start=1):
            price_text = f"${item['estimated_price_sgd']:.2f}"
            # Cut the product name into lines that fit its column.
            lines = textwrap.wrap(item["product"].strip(), width=product_width) or [""]

            # First line has the number, ingredient, product and price; the other lines only have the product.
            print(
                f"{str(number) + '.':<{number_width}}  "
                f"{item['name'].strip().title():<{name_width}}  "
                f"{lines[0]:<{product_width}}  {price_text:>{price_width}}"
            )
            for line in lines[1:]:
                print(f"{'':<{number_width}}  {'':<{name_width}}  {line}")

        print(separator)
        total_text = f"${total_cost:.2f}"
        print(f"{'Estimated total (SGD):':<{len(heading) - price_width}}{total_text:>{price_width}}")
        print(separator)
        return

    # prompts the user for input and returns the input as a string. (Jerry)
    def get_user_input(self, prompt_message: str) -> str | None:
        while True:
            try:
                user_input = input(prompt_message).strip()
            except (KeyboardInterrupt, EOFError):   # user pressed Ctrl+C, or there is no more input
                print("\nInput cancelled.")
                return None

            if user_input:
                return user_input

            print("Input cannot be empty. Please try again.")
    
    # asks the user for the ingredients they already have at home (Jerry)
    def get_ingredients(self) -> list[str]:
        question = (
            "Enter your pantry items, separated by commas "
            "\nE.g rice, eggs, garlic"
            "\n(or type 'none' if you have none): "
            "\nPantry items: "
        )

        while True:
            try:
                text = self.get_user_input(question)
                if text is None:   # input cancelled
                    return None

                ingredients, unrecognized = parse_ingredients(text)
                for item in unrecognized:
                    answer = self.get_user_input(
                        f"'{item}' is not an ingredient we recognise. Keep it anyway? (y/n): "
                    )
                    if answer is None:   # input cancelled
                        return None
                    if answer.lower() not in ("y", "yes"):
                        raise ValueError(f"'{item}' was not kept.")
                return ingredients

            except ValueError as error:
                # One of the checks above failed: show why, then the loop asks the user again.
                print(error)
                print("Please try again.")

    # asks for an optional expiry date for each ingredient already at home (Xie Loong)
    def get_pantry_expiry_dates(self, ingredients: list[str]) -> dict[str, date]:
        expiry_dates = {}
        for ingredient in ingredients:
            while True:
                answer = self.get_user_input(
                    f"Expiry date for {ingredient} (YYYY-MM-DD or type 'skip'): "
                )
                if answer is None:
                    return None
                if answer.lower() == "skip":
                    break
                try:
                    expiry_date = date.fromisoformat(answer)
                    if expiry_date.isoformat() != answer:
                        raise ValueError
                except ValueError:
                    print("Enter a valid date in YYYY-MM-DD format or type 'skip'.")
                    continue

                expiry_dates[ingredient] = expiry_date
                break
        return expiry_dates

    # asks user how many meals to plan for the week (trexi)
    def get_number_of_meals(self) -> int | None:
        while True:
            number_of_meals = self.get_user_input("How many meals would you like to plan for this week? ")
            if number_of_meals is None:   # input cancelled
                return None

            if number_of_meals.isdigit():
                number_of_meals = int(number_of_meals)

                if 1 <= number_of_meals <= 21:
                    return number_of_meals

            print("Invalid input. Please enter a number between 1 and 21.")

    # asks every question, then creates a MealPlanRequest holding the answers
    # returns None if the user cancels a question.
    # Dietary requirements are not asked here: they come from the saved profile
    # (ProfileIO), which MealPlanService applies to every plan
    def collect_user_inputs(self) -> MealPlanRequest | None:
        budget = self.get_budget()                       # Kah Ding
        if budget is None:
            return None

        number_of_meals = self.get_number_of_meals()   # Trexi
        if number_of_meals is None:
            return None

        ingredients_at_home = self.get_ingredients()   # Jerry
        if ingredients_at_home is None:
            return None

        return MealPlanRequest(budget, number_of_meals, ingredients_at_home, [])

    # displays the chosen meals and their ingredients as a table (Trexi)
    def display_plan(self, meal_plan: MealPlan) -> None:
        meals = meal_plan.meals
        print()                                            # blank line before the title
        title = "MEAL PLAN".center(69)
        print(title)

        # If list is empty, there are no meals to show.
        if not meals:
            print("No meals to display.")
            return

        # Make each column wide enough for its heading and items.
        number_width = max(3, len(str(len(meals))) + 1)
        name_width = max(len("Meal"), max(len(meal.name.strip().title()) for meal in meals))
        # Ingredients get the rest of the 69 characters, and wrap onto more lines if needed.
        ingredients_width = max(len("Ingredients"), 69 - number_width - name_width - 4)
        heading = (
            f"{'No.':<{number_width}}  {'Meal':<{name_width}}  "
            f"{'Ingredients':<{ingredients_width}}"
        )
        separator = "-" * len(heading)
        print(separator)
        print(heading)
        print(separator)

        # Show each meal with its ingredients separated by commas.
        for number, meal in enumerate(meals, start=1):
            # Blank line between meals (not before the first one), so they are easier to tell apart.
            if number > 1:
                print()

            ingredients_text = ", ".join(ingredient.name.strip().title() for ingredient in meal.ingredients)
            # Cut the ingredients into lines that fit their column.
            lines = textwrap.wrap(ingredients_text, width=ingredients_width) or [""]

            # First line has the number and meal name; the other lines only have ingredients.
            print(
                f"{str(number) + '.':<{number_width}}  "
                f"{meal.name.strip().title():<{name_width}}  {lines[0]}"
            )
            for line in lines[1:]:
                print(f"{'':<{number_width}}  {'':<{name_width}}  {line}")
            # time, steps, equipment, spice, difficulty and advance prep
            if getattr(meal, "has_recipe", False):
                for line in textwrap.wrap(badge_text(meal), width=69 - number_width - 2):
                    print(f"{'':<{number_width}}  {line}")
        print(separator + "\n")
        return


    # asks for the weekly budget (Kah Ding)
    # uses the same budget patterns as PromptParser, so "$40", "40 bucks" and "$30 to $50" all work
    def get_budget(self) -> float | None:
        while True:
            typed = self.get_user_input("\nEnter your budget: ")
            if typed is None:   # input cancelled
                return None

            budget_text = typed.lower()
            amount = budget_text.replace("sgd", "").replace("s$", "").replace("$", "")
            amount = "".join(amount.split()).replace("\u2212", "-")
            if amount.startswith(("-", "minus")) or "to-" in amount or "--" in amount:
                print("Invalid input. Enter a budget of at least $5, such as 40 or $30 to $50.")
                continue

            parsed_budget = get_budget_range(f"budget {budget_text}")
            if isinstance(parsed_budget, dict):   # e.g. "$50 a week" -> {"week": (50.0, 50.0)}
                budget_range = next(iter(parsed_budget.values()))
                budget = round(sum(budget_range) / 2, 2)
            else:
                budget = parsed_budget

            if isinstance(budget, (int, float)) and math.isfinite(budget) and budget >= 5:
                return float(budget)
            print("Invalid input. Enter a budget of at least $5, such as 40 or $30 to $50.")

    # asks for dietary requirements from a numbered menu (Xie Loong)
    def _get_dietary_req(self) -> list[str]: # Xie Loong
        dietary_options = [
            #Normal restrictions
            ("vegetarian", "Vegetarian - no meat or seafood but eggs and dairy allowed"),
            ("vegan", "Vegan - no animal products, including eggs, dairy and honey"),
            ("pescatarian", "Pescatarian - no meat or poultry; seafood allowed"),
            #Religious restrictions
            ("halal", "Halal - No pork, alcohol, blood-based products"),
            ("kosher", "Kosher - No pork, shellfish"),
            #Personal restrictions
            ("gluten_free", "Gluten-free"),
            ("dairy_free", "Dairy-free"),
            ("egg_free", "Egg-free"),
        ]

        print("\nDietary requirements")
        print("0. No dietary requirements")

        valid_choices = ["0"]
        for number, option in enumerate(dietary_options, start=1):
            print(f"{number}. {option[1]}")
            valid_choices.append(str(number))

        print("Enter the numbers separated by commas. Example: 1, 6")
        print("Choose one main diet from 1-3. Other requirements can be combined.")

        while True:
            user_input = self.get_user_input("Your dietary requirements: ")
            if user_input is None:
                return None

            choices = [entry.strip() for entry in user_input.split(",")]
            if any(choice not in valid_choices for choice in choices):
                print(f"Enter whole menu numbers from 0 to {len(dietary_options)}.")
                print("Separate choices with commas and do not leave empty entries.")
                continue

            # Ask again if the same menu option was picked more than once.
            if len(choices) != len(set(choices)):
                print("Choose each dietary option only once. Please try again.")
                continue

            # Cant choose "0" cannot be selected together with a restriction
            if "0" in choices:
                if len(choices) > 1:
                    print("You cannot combine 0 with another choice. Please try again.")
                    continue
                return []

            #Can only choose 1 of 3 main dietary restriction
            main_diet_count = 0
            for choice in choices:
                if choice in ["1", "2", "3"]:
                    main_diet_count += 1

            if main_diet_count > 1:
                print("Choose only one main diet: vegetarian, vegan or pescatarian.")
                continue

            # Return names in menu order. Can overlap some restrictions that are personal/religious
            dietary_requirements = []
            for number, option in enumerate(dietary_options, start=1):
                if str(number) in choices:
                    dietary_requirements.append(option[0])

            return dietary_requirements

    #Menu for user to choose which previous inputs to change (Trexi)
    # (dietary requirements are changed in the main menu's "My diet & allergies")
    def __get_changed_inputs(self) -> list[str] | None:
        input_options = [
            ("budget", "Budget"),
            ("number_of_meals", "Number of meals"),
            ("ingredients", "Pantry items"),
        ]
        valid_choices = {str(number) for number in range(len(input_options) + 1)}
        fields_to_change = []
        while True:
            print("\nWhat would you like to change?")
            for number, (field, label) in enumerate(input_options, start=1):
                if field in fields_to_change:
                    label = f"{label}  (selected)"
                print(f"  [{number}] {label}")
            print("  ---------------------------")
            print("  [0] Continue")

            answer = self.get_user_input("\nEnter one or more numbers (e.g. 1,2), or 0 to continue: ")
            if answer is None:
                return None

            # Split "1, 2" into ["1", "2"] so several inputs can be picked at once
            choices = [choice.strip() for choice in answer.split(",")]
            if any(choice not in valid_choices for choice in choices):
                print(f"\nInvalid choice. Enter numbers from 0 to {len(input_options)}, "
                      "separated by commas.")
                continue

            if "0" in choices:
                if len(choices) > 1:
                    print("\n0 cannot be combined with other numbers. Please try again.")
                    continue
                if not fields_to_change:
                    print("\nNo changes selected. Using your previous inputs.")
                # Ask for the new values in menu order, not the order they were picked
                return [field for field, _ in input_options if field in fields_to_change]

            selected_labels = []
            for choice in choices:
                field, label = input_options[int(choice) - 1]
                if field not in fields_to_change:
                    fields_to_change.append(field)
                    selected_labels.append(label)
            if selected_labels:
                print(f"\nYou have {' and '.join(selected_labels)} selected.")

    # asks only for the inputs the user picked to change; returns the new value,
    # or None if cancelled
    def __ask_field(self, field):
        getters = {
            "budget": self.get_budget,
            "number_of_meals": self.get_number_of_meals,
            "dietary_requirements": self._get_dietary_req,
            "ingredients": self.get_ingredients,
        }
        return getters[field]()

    # prints a request's values, used before reusing or confirming inputs
    @staticmethod
    def __display_inputs(budget: float, number_of_meals: int, ingredients: list[str], dietary_requirements: list[str]) -> None:
        budget_text = f"${budget:.2f}" if budget is not None else "(missing)"
        meals_text = number_of_meals if number_of_meals is not None else "(missing)"
        print(f"  Budget: {budget_text}")
        print(f"  Number of meals: {meals_text}")
        print(f"  Pantry items: {', '.join(ingredients or []) or '(none)'}")
        if dietary_requirements is None:
            print("  Diet & allergies: from your saved profile (menu option 6)")
        else:
            print(f"  Dietary requirements: "
                  f"{', '.join(dietary_requirements or []) or '(none)'}")
        return

    # shows the latest saved plan and the inputs used for it (Kah Ding)
    # pantry_item_names: the pantry as it is now in the database, shown instead of the
    # pantry items saved with the old plan, which may be out of date (Jerry)
    def display_past_data(self, past_data, pantry_item_names=None) -> None:
        created_at = datetime.fromisoformat(past_data.get_data("date_created"))
        print(f"\nMEAL PLAN & GROCERY LIST ON {created_at.strftime('%Y-%m-%d %H:%M')}")
        request = past_data.to_request()
        self.display_plan(MealPlan(past_data.get_meals(), [], request))
        self.display_grocery_list(past_data.get_data("shopping_list"),
                                  past_data.get_data("estimated_total_sgd"))
        print(f"Budget remaining: ${past_data.get_data('budget_remaining_sgd'):.2f}")
        print("\nPrevious user inputs:")
        if pantry_item_names is None:
            pantry_item_names = request.ingredients_at_home
        self.__display_inputs(request.budget, request.number_of_meals,
                              pantry_item_names, request.dietary_requirements)

    # asks whether to reuse the saved inputs: True = reuse, False = start fresh, None = cancelled (Kah Ding)
    def ask_reuse_previous(self) -> bool | None:
        while True:
            answer = self.get_user_input("Would you like to use these previous inputs? (y/n): ")
            if answer is None:
                return None
            if answer.lower() in ("y", "yes"):
                return True
            if answer.lower() in ("n", "no"):
                return False
            print("Please enter y or n.")

    # starts from the saved inputs and asks only for the ones the user picks;
    # returns a MealPlanRequest, or None if cancelled (Trexi)
    # pantry_item_names: the current pantry from the database, used instead of the saved list (Jerry)
    def collect_changed_request(self, past_data, pantry_item_names=None) -> MealPlanRequest | None:
        previous = past_data.to_request()
        if pantry_item_names is None:
            pantry_item_names = previous.ingredients_at_home
        values = {
            "budget": previous.budget,
            "number_of_meals": previous.number_of_meals,
            "ingredients": list(pantry_item_names),
            "dietary_requirements": [],   # the saved profile is used instead of the old plan's
        }
        fields_to_change = self.__get_changed_inputs()
        if fields_to_change is None:
            return None
        for field in fields_to_change:
            if field == "ingredients":
                # show what they have now (includes the pantry items merged in last time), so
                # they can see what to keep before typing the new list (Jerry)
                current = ", ".join(values["ingredients"] or []) or "none"
                print(f"\nCurrent pantry items: {current}")
                print("Type the full list you have now. New items are added to your pantry,")
                print("and you'll be asked before removing any pantry items you leave out.")
            values[field] = self.__ask_field(field)
            if values[field] is None:   # input cancelled
                return None
        return MealPlanRequest(values["budget"], values["number_of_meals"],
                               values["ingredients"], values["dietary_requirements"])

    # ---------- one-message input ----------

    # asks for the whole plan in one sentence, for PromptParser (Kah Ding)
    def get_plan_message(self) -> str:
        print("\nDescribe what you need in one message, e.g.")
        print("  I have $40 for 5 dinners and I already have eggs and rice")
        print("(Your diet and allergies come from your profile, menu option 6.)")
        return self.get_user_input("Your message: ")

    # shows what PromptParser understood, asks only for missing fields,
    # then lets the user fix any field before planning (Kah Ding)
    def confirm_inputs(self, draft: dict, missing_fields: list[str], errors: dict) -> MealPlanRequest | None:
        values = {
            "budget": draft["budget"],
            "number_of_meals": draft["number_of_meals"],
            "ingredients": draft["ingredients_at_home"],
            "dietary_requirements": None,   # always from the saved profile
        }
        for message in errors.values():   # e.g. "Budget must be at least $5."
            print(message)
        for field in missing_fields:
            if field == "budget":
                print("\nI couldn't find your budget.")
            elif field == "number_of_meals":
                print("\nI couldn't find how many meals you need.")
            values[field] = self.__ask_field(field)
            if values[field] is None:
                return None

        while True:
            print("\nHere's what I understood:")
            self.__display_inputs(values["budget"], values["number_of_meals"],
                                  values["ingredients"], values["dietary_requirements"])
            answer = self.get_user_input("Is this correct? (y/n): ")
            if answer is None:
                return None
            if answer.lower() in ("y", "yes"):
                return MealPlanRequest(values["budget"], values["number_of_meals"],
                                       values["ingredients"], [])
            if answer.lower() not in ("n", "no"):
                print("Please enter y or n.")
                continue
            # only re-asks the fields the user picks, instead of retyping the whole message
            fields_to_change = self.__get_changed_inputs()
            if fields_to_change is None:
                return None
            for field in fields_to_change:
                values[field] = self.__ask_field(field)
                if values[field] is None:
                    return None

    # ---------- menu, scanning and messages ----------

    # main menu; returns the choice as text, or None if cancelled
    def show_main_menu(self) -> str:
        options = ["0", "1", "2", "3", "4", "5", "6", "7", "8", "9"]
        print("\n" + "SMART GROCER".center(69))
        print("  [1] Plan meals (step by step)")
        print("  [2] Plan meals (describe in one message)")
        print("  [3] Update my pantry items")
        print("  [4] Scan pantry items from a photo")
        print("  [5] View my pantry")
        print("  [6] My diet, allergies & kitchen")
        print("  [7] My saved recipes")
        print("  [8] Plan meals from my saved recipes (no AI)")
        print("  [9] My kitchen: exact appliance models & other equipment")
        print("  [0] Exit")
        while True:
            choice = self.get_user_input("Choose an option: ")
            if choice is None or choice in options:
                return choice
            print("Please enter a number from 0 to 9.")

    # lists the photos in the scans folder so the user picks one by number.
    # This also works in Docker, where the container can't see the rest of your computer:
    # compose.yaml shares the project's scans/ folder with the container
    def get_image_path(self, scan_dir: str) -> str:
        supported = (".jpg", ".jpeg", ".png", ".webp")
        try:
            os.makedirs(scan_dir, exist_ok=True)
            photos = sorted(name for name in os.listdir(scan_dir)
                            if name.lower().endswith(supported))
        except OSError as error:
            # the folder can't be created or read (e.g. no permission): pasting a path still works
            print(f"\nCouldn't open the scans folder ({error.strerror or error}).")
            photos = []

        print("\nSCAN A PHOTO")
        if photos:
            print(f"Photos in your scans folder ({scan_dir}):")
            for number, name in enumerate(photos, start=1):
                print(f"  [{number}] {name}")
        else:
            print(f"No photos found in {scan_dir}.")
        print("Copy a photo into that folder and enter its number, or paste the full path")
        print("to a photo (when running without Docker, you can drag the file into this window).")

        while True:
            answer = self.get_user_input("Photo number or path (or 0 to go back): ")
            if answer is None or answer == "0":
                return None
            if answer.isdigit() and 1 <= int(answer) <= len(photos):
                return os.path.join(scan_dir, photos[int(answer) - 1])
            if answer.isdigit():
                print(f"Enter a number from 1 to {len(photos)}, a path, or 0." if photos
                      else "There are no photos to pick. Paste a path, or enter 0.")
                continue
            return answer   # a typed or dragged-in path; the scanner cleans and checks it

    # after a file problem (wrong path, not an image), offer another try
    def ask_try_another_photo(self) -> bool:
        while True:
            answer = self.get_user_input("Try another photo? (y/n): ")
            if answer is None or answer.lower() in ("n", "no"):
                return False
            if answer.lower() in ("y", "yes"):
                return True
            print("Please enter y or n.")

    def ask_type_items_instead(self) -> bool:
        while True:
            answer = self.get_user_input("Would you like to enter the items manually instead? (y/n): ")
            if answer is None or answer.lower() in ("n", "no"):
                return False
            if answer.lower() in ("y", "yes"):
                return True
            print("Please enter y or n.")

    # opens the annotated photo in the computer's image viewer.
    # Inside Docker there is no screen, so this quietly does nothing; the path is printed instead
    @staticmethod
    def show_image(path: str) -> None:
        try:
            if sys.platform.startswith("win"):
                os.startfile(path)
            elif sys.platform == "darwin":
                subprocess.Popen(["open", path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            elif os.environ.get("DISPLAY"):
                subprocess.Popen(["xdg-open", path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            pass
        return

    # one place for error messages, so main doesn't print directly
    def display_error(self, message: str) -> None:
        print(f"\nError: {message}")

    # shows what is already in the pantry before asking for ingredients at home, so the
    # user only needs to type anything else they have (Jerry)
    def display_pantry_ingredients(self, names: list[str]) -> None:
        if not names:
            return
        print(f"\nAlready in your pantry: {', '.join(names)}")
        print("Type everything you have now. New items are added to your pantry,")
        print("and you'll be asked before removing any pantry items you leave out.")

    # asks if pantry items the user didn't type this time should be removed from the pantry (Jerry)
    # returns True or False, or None if the user cancels
    def ask_remove_from_pantry(self, names: list[str]) -> bool | None:
        print(f"\nThese pantry items weren't in your list: {', '.join(names)}")
        while True:
            answer = self.get_user_input("Remove them from your pantry? (y/n): ")
            if answer is None:   # input cancelled
                return None
            if answer.lower() in ("y", "yes"):
                return True
            if answer.lower() in ("n", "no"):
                return False
            print("Please enter y or n.")

    # the budget remaining and any warnings about the plan (Trexi)
    def display_plan_notes(self, meal_plan: MealPlan) -> None:
        print(f"Budget remaining: ${meal_plan.budget_remaining():.2f}")
        for note in get_plan_notes(meal_plan):
            print(f"\n{note}")

    # asks which meal the user wants to swap; returns its index (meal 1 = index 0),
    # or None to keep the plan as it is (Trexi)
    def ask_meal_to_swap(self, meal_plan: MealPlan) -> int | None:
        number_of_meals = len(meal_plan.meals)
        while True:
            answer = self.get_user_input(
                f"\nEnter a meal number to swap it (1-{number_of_meals}), or 0 to keep this plan: "
            )
            if answer is None or answer == "0":   # cancelled, or happy with the plan
                return None
            if answer.isdigit() and 1 <= int(answer) <= number_of_meals:
                return int(answer) - 1   # the list starts at 0, so meal 1 is index 0
            print(f"Invalid input. Please enter a number from 0 to {number_of_meals}.")
