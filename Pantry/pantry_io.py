import re
from datetime import date, datetime
from math import isfinite

from ImageScanner.detected_ingredient import DetectedIngredient
from Pantry.ingredient_name_matcher import IngredientNameMatcher
from Pantry.pantry_item import PantryItem
from Pantry.pantry_manager import PantryManager
from Pantry.shelf_life import SHELF_LIFE, describe_days, estimate_expiry, find_shelf_life


# everything the user sees and types for the pantry
class PantryIO:
    WIDTH = 69   # same width as the grocery list
    MAX_QUANTITY = 10000   # anything bigger is almost certainly a typo

    # like IOManager's get_user_input, but optional questions can be left blank
    @staticmethod
    def __get_user_input(prompt_message, allow_empty=False) -> str | None:
        while True:
            try:
                user_input = input(prompt_message).strip()
            except (KeyboardInterrupt, EOFError):   # user pressed Ctrl+C, or there is no more input
                print("\nInput cancelled.")
                return None
            if user_input or allow_empty:
                return user_input
            print("Input cannot be empty. Please try again.")

    # asks a y/n question until the answer is valid; None if cancelled (Kah Ding)
    def __ask_yes_no(self, question) -> bool | None:
        while True:
            answer = self.__get_user_input(question)
            if answer is None:
                return None
            if answer.lower() in ("y", "yes"):
                return True
            if answer.lower() in ("n", "no"):
                return False
            print(f"Invalid input: '{answer}'. Please enter y or n.")

    # accepts 2026-11-20 or 20/11/2026; returns None if the text is not a date
    @staticmethod
    def __to_date(text):
        # "today" can be typed instead of the date (Jerry)
        if text.strip().lower() == "today":
            return date.today()
        for date_format in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
            try:
                return datetime.strptime(text, date_format).date()
            except ValueError:
                continue
        return None

    # ---------- shelf life guide ----------

    # prints roughly how long common foods last, two foods per row
    def display_shelf_life_guide(self) -> None:
        print()
        print("HOW LONG FOOD USUALLY LASTS".center(self.WIDTH))
        separator = "-" * self.WIDTH
        column = f"{'Food':<13}{'Store in':<10}{'Lasts about':<11}"
        print(separator)
        print(f"{column}   {column}")
        print(separator)

        for category, foods in SHELF_LIFE.items():
            print(f"{category.upper()}")
            cells = [f"{food.title():<13}{storage:<10}{describe_days(days):<11}"
                     for food, (days, storage) in foods.items()]
            for index in range(0, len(cells), 2):
                print("   ".join(cells[index:index + 2]).rstrip())

        print(separator)
        print("Rough estimates from FDA and university food storage guides.")
        print("Food can spoil sooner: always check its look and smell.")
        print(separator)
        return

    # ---------- adding items ----------

    # asks for pantry items one at a time until the user types 'done'
    def add_pantry_items(self, pantry) -> None:
        self.display_shelf_life_guide()
        while True:
            item = self.__get_pantry_item(pantry)
            if item is None:   # finished or cancelled
                return
            self.__add_and_report(pantry, item)

    # adds the item and says whether it was stacked onto one already in the pantry
    @staticmethod
    def __add_and_report(pantry, item) -> None:
        if pantry.add_item(item):
            total = pantry.find_stackable(item.name, item.unit, expiry_date=item.expiry_date)
            unit = f" {total.unit}" if total.unit else ""
            print(f"Stacked {item.quantity:g} onto {total.name.title()}: "
                  f"you now have {total.quantity:g}{unit}.")
            return
        expiry = f"expires {item.expiry_date.isoformat()}" if item.expiry_date else "no expiry date"
        print(f"Added {item.name.title()} x{item.quantity:g} ({expiry}).")

    def __get_pantry_item(self, pantry):
        while True:
            name = self.__get_user_input("\nItem name (or 'done' to finish): ")
            if name is None or name.lower() == "done":
                return None
            if IngredientNameMatcher.is_valid_name(name):
                break
            print(f"Invalid item name: '{name}'. Use letters only (spaces, - and ' are fine), "
                  "up to 40 characters. Please try again.")
        name = self.resolve_name(pantry, name)
        if name is None:
            return None
        return self.ask_item_details(name)

    # ---------- matching names ----------

    # checks a name against the pantry and the known foods before it is added (Kah Ding):
    #  - same food already in the pantry ("eggs" vs "egg"): uses the pantry's name, so it stacks
    #  - close to a pantry item ("eg", "brocoli"): asks "Did you mean ...?"
    #  - a word looks misspelt ("chiken"): asks about the corrected name
    # returns the name to use, or None if the user cancels
    def resolve_name(self, pantry, name) -> str | None:
        name = IngredientNameMatcher.clean(name)
        pantry_names = [item.name for item in pantry.items] if pantry is not None else []

        match = IngredientNameMatcher.closest(name, pantry_names)
        if match is not None:
            if IngredientNameMatcher.same_ingredient(match, name):
                return match   # same food, written differently
            answer = self.__ask_yes_no(
                f"Did you mean '{match.title()}' (already in your pantry)? (y/n): ")
            if answer is None:
                return None
            if answer:
                return match

        suggestion = IngredientNameMatcher.correct_words(
            name,
            IngredientNameMatcher.known_words(),
        )
        if suggestion != name:
            answer = self.__ask_yes_no(f"Did you mean '{suggestion.title()}'? (y/n): ")
            if answer is None:
                return None
            if answer:
                return suggestion
        return name

    # asks the quantity, unit, purchase date and expiry date for one item the user named.
    # Used by "Add items" and for the pantry items typed when planning meals (Jerry)
    # returns a PantryItem, or None if the user cancels
    def ask_item_details(self, name):
        label = name.strip().title()   # e.g. "eggs" -> "Eggs", shown in every question
        # each question is repeated until its answer is valid (Kah Ding)
        quantity_prompt = f"Quantity (e.g. 2, 0.5) for {label}: "
        quantity = self.__get_quantity(quantity_prompt)
        if quantity is None:
            return None
        unit = self.__ask_unit(label)
        if unit is None:
            return None
        try:
            PantryItem.validate_quantity(quantity, unit)
        except ValueError as error:
            print(error)
            quantity = self.__get_quantity(f"Enter a whole number for {label}: ", unit=unit)
            if quantity is None:
                return None

        purchase_date = self.__ask_purchase_date(label)
        if purchase_date is None:
            return None
        expiry_date = self.__get_expiry_date(name, purchase_date)
        if expiry_date == "cancel":
            return None
        try:
            # PantryItem checks everything again, in case it is created from elsewhere
            return PantryItem(name, quantity, unit, purchase_date, expiry_date)
        except ValueError as error:
            print(f"{error} This item was not added.")
            return None

    # Checks the quantity before asking for the unit or dates (Xie Loong, Kah Ding).
    def __get_quantity(self, prompt, *, allow_empty=False, unit=None):
        while True:
            text = self.__get_user_input(prompt, allow_empty=allow_empty)
            if text is None or text == "":
                return text
            try:
                quantity = float(text)
            except ValueError:
                print(f"Invalid quantity: '{text}'. Please enter a number, e.g. 2 or 0.5.")
                continue
            if not isfinite(quantity) or not 0 < quantity <= self.MAX_QUANTITY:
                print(f"Invalid quantity: '{text}'. It must be more than 0 and at most "
                      f"{self.MAX_QUANTITY}. Please try again.")
                continue
            if unit is not None:
                try:
                    PantryItem.validate_quantity(quantity, unit)
                except ValueError as error:
                    print(error)
                    continue
            return quantity

    # Checks the unit and lets the user leave it blank (Xie Loong).
    def __ask_unit(self, label) -> str | None:
        while True:
            unit = self.__get_user_input(
                f"Unit (e.g. pcs, g, kg, L), or press Enter to skip for {label}: ", allow_empty=True)
            if unit is None or unit == "":
                return unit
            if PantryItem.is_known_unit(unit):
                return unit.lower()
            print(f"Invalid unit: '{unit}'. Use a recognised unit like pcs, g, kg or L. Please try again.")

    def __ask_purchase_date(self, label) -> date | None:
        while True:
            text = self.__get_user_input(
                f"Purchase date (YYYY-MM-DD or DD/MM/YYYY), or press Enter for today for {label}: ",
                allow_empty=True)
            if text is None:
                return None
            if text == "":
                return date.today()
            purchase_date = self.__to_date(text)
            if purchase_date is None:
                print(f"Invalid date: '{text}'. Use YYYY-MM-DD, DD/MM/YYYY or 'today'.")
            elif purchase_date > date.today():
                print(f"Invalid date: {purchase_date.isoformat()} is in the future. Please try again.")
            else:
                return purchase_date

    # some typed pantry items are already in the pantry: asks which ones the user bought more of,
    # so their details can be added too (Jerry)
    # returns the chosen names (empty list if none)
    def ask_bought_more(self, pantry, names):
        print("\nAlready in your pantry:")
        for name in names:
            item = pantry.find_item(name)
            expiry = item.expiry_date.isoformat() if item.expiry_date else "no expiry date"
            print(f"  - {item.name.title()}: {item.quantity:g} {item.unit} (expires {expiry})")
        while True:
            answer = self.__get_user_input(
                "Did you buy more of any? Type their names separated by commas, or press Enter to skip: ",
                allow_empty=True)
            if not answer:   # Enter or cancelled: nothing bought
                return []
            chosen = []
            for typed in answer.split(","):
                typed = typed.strip().lower()
                if typed and typed not in chosen:
                    chosen.append(typed)
            unknown = [name for name in chosen if name not in [n.lower() for n in names]]
            if not unknown:
                return chosen
            print(f"Not in the list above: {', '.join(unknown)}. Please try again.")

    # suggests an expiry date from the shelf life table; the user can accept or type their own
    def __get_expiry_date(self, name: str, purchase_date: date) -> date | None | str:
        entry = find_shelf_life(name)
        if entry is not None:
            food, days, storage = entry
            estimate = estimate_expiry(name, purchase_date)
            print(f"{food.title()} usually lasts about {describe_days(days)} "
                  f"({storage.lower()}). Estimated expiry: {estimate.isoformat()}.")
            question = "Press Enter to use this, or type the date on the packaging: "
        else:
            estimate = None
            print(f"No estimate for {name.title()}. Check the packaging for a date.")
            question = "Expiry date (YYYY-MM-DD, DD/MM/YYYY or 'today'), or press Enter to skip: "

        while True:
            text = self.__get_user_input(question, allow_empty=True)
            if text is None:
                return "cancel"
            if text == "":
                return estimate
            expiry = self.__to_date(text)
            if expiry is None:
                print(f"Invalid date: '{text}'. Use YYYY-MM-DD, DD/MM/YYYY or 'today'.")
            elif expiry < purchase_date:
                print(f"Invalid date: the expiry date can't be before the purchase date "
                      f"({purchase_date.isoformat()}). Please try again.")
            else:
                return expiry

    # ---------- expiry reminder ----------

    # asks once about each item that has expired since the last check.
    # Call this at start-up; items the user already answered for are not asked again
    def check_expired_items(self, pantry: PantryManager) -> None:
        newly_expired = pantry.get_newly_expired()
        if not newly_expired:
            return

        print(f"\n{len(newly_expired)} item(s) in your pantry have expired:")
        for item in newly_expired:
            quantity = f"{item.quantity:g} {item.unit}".strip()
            print(f"\n{item.name.title()} ({quantity}) expired on {item.expiry_date.isoformat()}.")
            while True:
                answer = self.__get_user_input(
                    f"Remove {item.name.title()} from your pantry? (y/n): ")
                if answer is None:
                    return   # cancelled: not marked, so the user is asked again next time
                if answer.lower() in ("y", "yes"):
                    pantry.remove_item_by_id(item.item_id)
                    print(f"{item.name.title()} removed.")
                    break
                if answer.lower() in ("n", "no"):
                    pantry.mark_notified(item)   # kept: don't ask about it again
                    print(f"{item.name.title()} kept. You won't be reminded again.")
                    break
                print("Please enter y or n.")

    # ---------- viewing and scanning ----------

    # shows everything in the pantry, soonest to expire first
    def display_pantry(self, pantry: PantryManager) -> None:
        items = pantry.items
        print()
        print("MY PANTRY".center(self.WIDTH))
        if not items:
            print("Your pantry is empty. Add items with option 3 or 4.")
            return

        items = self.__sorted_items(pantry)   # same order as the delete option's numbers
        heading = f"{'No.':<5}{'Item':<22}{'Quantity':<12}{'Expires':<12}{'Status':<18}"
        separator = "-" * self.WIDTH
        print(separator)
        print(heading)
        print(separator)
        for number, item in enumerate(items, start=1):
            quantity = f"{item.quantity:g} {item.unit}".strip()
            expires = item.expiry_date.isoformat() if item.expiry_date else "-"
            days_left = item.days_until_expiry()
            if days_left is None:
                status = ""
            elif days_left < 0:
                status = "Expired"
            elif days_left == 0:
                status = "Expires today"
            else:
                status = f"{days_left} day{'s' if days_left > 1 else ''} left"
            print(f"{str(number) + '.':<5}{item.name.title()[:21]:<22}{quantity[:11]:<12}"
                  f"{expires:<12}{status:<18}".rstrip())
        print(separator)
        return

    # the pantry items in the order they are shown and numbered: soonest expiry first,
    # items with no expiry date last (Jerry)
    @staticmethod
    def __sorted_items(pantry: PantryManager) -> list[PantryItem]:
        items = pantry.items
        items.sort(key=lambda item: (item.expiry_date is None, item.expiry_date or date.max))
        return items

    # ---------- updating the pantry ----------

    # shows the pantry and lets the user add or delete items until they choose done (Jerry)
    def update_pantry(self, pantry: PantryManager) -> None:
        while True:
            self.display_pantry(pantry)
            print("\n  [1] Add items")
            print("  [2] Delete items")
            print("  [3] Update quantity")
            print("  [4] Update expiry date")
            print("  [0] Done")
            choice = self.__get_user_input("Choose an option: ")
            if choice is None or choice == "0":   # done or cancelled
                return
            if choice == "1":
                self.add_pantry_items(pantry)
            elif choice == "2":
                self.__delete_pantry_items(pantry)
            elif choice == "3":
                self.__update_quantity(pantry)
            elif choice == "4":
                self.__update_expiry_date(pantry)
            else:
                print("Please choose 1, 2, 3, 4 or 0.")
        return

    # asks which item to change by its number in the pantry list (Jerry)
    # returns the PantryItem, or None if the pantry is empty or the user cancels
    def __choose_item(self, pantry: PantryManager) -> PantryItem | None:
        items = self.__sorted_items(pantry)
        if not items:
            print("Your pantry is empty, so there is nothing to update.")
            return None

        while True:
            text = self.__get_user_input(f"Enter the item number (1 to {len(items)}), or 0 to cancel: ")
            if text is None or text.strip() == "0":   # cancelled
                return None
            text = text.strip()
            if text.isdigit() and 1 <= int(text) <= len(items):
                return items[int(text) - 1]
            print(f"'{text}' is not in the list. Choose from 1 to {len(items)}.")

    # changes how much of one item is in the pantry, e.g. after using some of it (Jerry)
    def __update_quantity(self, pantry: PantryManager) -> None:
        item = self.__choose_item(pantry)
        if item is None:
            return

        unit = f" {item.unit}" if item.unit else ""
        print(f"{item.name.title()}: {item.quantity:g}{unit} now.")
        unit_hint = f" (in {item.unit})" if item.unit else ""
        quantity = self.__get_quantity(
            f"New quantity{unit_hint}, or press Enter to keep it: ",
            allow_empty=True,
            unit=item.unit,
        )
        if quantity is None or quantity == "":
            return
        pantry.update_quantity(item.name, quantity, item_id=item.item_id)
        print(f"{item.name.title()} updated to {item.quantity:g}{unit}.")

    # changes when one item expires, e.g. the packaging shows a different date (Jerry)
    def __update_expiry_date(self, pantry: PantryManager) -> None:
        item = self.__choose_item(pantry)
        if item is None:
            return

        current = item.expiry_date.isoformat() if item.expiry_date else "no expiry date"
        print(f"{item.name.title()} expires: {current}.")
        while True:
            text = self.__get_user_input(
                "New expiry date (YYYY-MM-DD, DD/MM/YYYY or 'today'), or press Enter to keep it: ",
                allow_empty=True)
            if text is None or text == "":   # cancelled, or kept the same
                return
            new_date = self.__to_date(text)
            if new_date is None:
                print("Not a valid date. Use YYYY-MM-DD, DD/MM/YYYY or 'today'.")
                continue
            try:
                pantry.update_expiry(item.name, new_date, item_id=item.item_id)
                print(f"{item.name.title()} now expires on {new_date.isoformat()}.")
                return
            except ValueError as error:
                print(error)   # e.g. expiry date before the purchase date

    # asks which items to delete by their number in the pantry list, then deletes them (Jerry)
    def __delete_pantry_items(self, pantry: PantryManager) -> None:
        items = self.__sorted_items(pantry)
        if not items:
            print("Your pantry is empty, so there is nothing to delete.")
            return

        while True:
            text = self.__get_user_input("Enter the numbers of the items to delete (e.g. 1,3), or 0 to cancel: ")
            if text is None or text.strip() == "0":   # cancelled
                return

            # check every number first, so nothing is deleted if one of them is wrong
            numbers = []
            valid = True
            for part in text.split(","):
                part = part.strip()
                if not part.isdigit() or not 1 <= int(part) <= len(items):
                    print(f"'{part}' is not in the list. Choose from 1 to {len(items)}.")
                    valid = False
                    break
                if int(part) not in numbers:   # repeated numbers only delete once
                    numbers.append(int(part))
            if not valid:
                continue

            for number in numbers:
                pantry.remove_item_by_id(items[number - 1].item_id)
            deleted = ", ".join(items[number - 1].name.title() for number in numbers)
            print(f"Deleted: {deleted}")
            return

    # lets the user check what the image scanner found, then adds the kept items
    # with an estimated expiry date (quantity = number of boxes; it can be updated later)
    # takes DetectedIngredient objects; numbers stay the same after removing items,
    # so they always match the numbered boxes in the annotated photo
    def add_scanned_items(
        self,
        pantry: PantryManager,
        detections: list[DetectedIngredient],
        annotated_path=None,
    ) -> None:
        if not detections:
            print("\nNo food was found in the photo.")
            return

        if annotated_path:
            print(f"\nThe photo with each item boxed and numbered is saved at:\n  {annotated_path}")

        remaining = dict(enumerate(detections, start=1))   # number -> detection
        while True:
            self.__show_detections(remaining)
            answer = self.__get_user_input(
                "Enter the numbers of any wrong items to remove (e.g. 2, 4), "
                "or press Enter to add these: ", allow_empty=True)
            if answer is None:
                return
            if answer == "":
                break
            numbers = self.__read_numbers(answer, remaining)
            if numbers is None:
                continue   # invalid: the reason was printed, ask again
            for number in numbers:
                del remaining[number]
            if not remaining:
                print("No items left to add.")
                return

        for detection in remaining.values():
            # match the scanned name to the pantry, so "eggs" stacks onto "egg"
            name = self.resolve_name(pantry, detection.name)
            if name is None:
                print("Cancelled. Items before this one were already added.")
                return
            expiry = estimate_expiry(name)
            quantity = max(1, len(detection.boxes))   # e.g. 3 tomatoes boxed -> quantity 3
            self.__add_and_report(pantry, PantryItem(name, quantity, "", date.today(), expiry))

    # items without a box were named by the AI but it gave no usable position,
    # so they are not drawn on the photo: say so, so the user knows to check them
    @staticmethod
    def __show_detections(remaining) -> None:
        print("\nFound in the photo:")
        for number, detection in remaining.items():
            count = len(detection.boxes)
            if count == 0:
                note = " (not boxed in the photo)"
            elif count > 1:
                note = f" (x{count})"
            else:
                note = ""
            print(f"  {number}. {detection.name.title()}{note}")

    # reads "2, 4" or "2 4" into numbers that are still in the list.
    # Returns None and says what is wrong if any part is invalid, so nothing is removed by mistake
    @staticmethod
    def __read_numbers(answer, remaining) -> list[int] | None:
        parts = [part for part in re.split(r"[,\s]+", answer.strip()) if part]
        valid = ", ".join(str(number) for number in remaining)
        numbers = []
        for part in parts:
            if not part.isdigit() or int(part) not in remaining:
                print(f"Invalid input: '{part}' is not in the list. Enter numbers from: {valid}.")
                return None
            if int(part) not in numbers:
                numbers.append(int(part))
        return numbers
