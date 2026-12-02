import sqlite3

from Kitchen import features as feature_list
from Kitchen.appliance import Appliance

WIDTH = 69


# terminal screen for My Kitchen: exact appliance models (looked up online once, then
# saved) and other equipment. Quick appliance picks and skill stay in menu 6
class KitchenIO:
    def __init__(self, io_manager):
        self.__io = io_manager

    @staticmethod
    def describe(appliance):
        lines = [f"{appliance.display_name}  ({feature_list.KINDS[appliance.kind]}"
                 + (", checked online)" if appliance.source == "web" else
                    ", not verified online)" if appliance.source == "ai" else ")")]
        if appliance.best_for:
            lines.append("    Best for: " + ", ".join(feature_list.label(f)
                                                     for f in appliance.best_for))
        if appliance.can_do:
            lines.append("    Can also: " + ", ".join(feature_list.label(f)
                                                     for f in appliance.can_do))
        return lines

    def manage(self, store, lookup=None):
        while True:
            appliances = store.list()
            print("\n" + "MY KITCHEN".center(WIDTH))
            if not appliances:
                print("Nothing added yet.")
            for number, appliance in enumerate(appliances, start=1):
                first, *rest = self.describe(appliance)
                print(f"  [{number}] {first}")
                for line in rest:
                    print("  " + line)
            print("\n  [a] Add an exact model (looked up online once)")
            print("  [o] Add other equipment, e.g. bread maker")
            if appliances:
                print("  [d1] Remove number 1")
            print("  [0] Back")
            answer = self.__io.get_user_input("Choose: ")
            if answer is None or answer == "0":
                return
            answer = answer.lower()
            if answer == "a":
                self.__add_model(store, lookup)
            elif answer == "o":
                self.__add_other(store)
            elif answer.startswith("d") and answer[1:].isdigit() \
                    and 1 <= int(answer[1:]) <= len(appliances):
                removed = appliances[int(answer[1:]) - 1]
                store.remove(removed.id)
                print(f"Removed {removed.display_name}.")
            else:
                print("Please choose a, o, d with a number, or 0.")

    def __add_other(self, store):
        name = self.__io.get_user_input("Name of the equipment (blank line cancels): ")
        if not name:
            return
        name = " ".join(name.split())[:40]
        store.add(Appliance("other", name=name[:1].upper() + name[1:], source="manual"))
        print(f"Added {name}.")

    def __add_model(self, store, lookup):
        kinds = [k for k in feature_list.KINDS if k != "other"]
        for number, kind in enumerate(kinds, start=1):
            print(f"  [{number}] {feature_list.KINDS[kind]}")
        answer = self.__io.get_user_input("Type of appliance (0 to cancel): ")
        if answer is None or not answer.isdigit() or not 1 <= int(answer) <= len(kinds):
            return
        kind = kinds[int(answer) - 1]
        brand = self.__io.get_user_input("Brand, e.g. Panasonic: ")
        model = self.__io.get_user_input("Model (on a sticker at the back or bottom): ")
        if not brand or not model:
            return
        if lookup is None:
            print("Looking up models isn't available, so its typical features are used.")
            found, used_ai = Appliance(kind, brand, model, source="manual",
                                       best_for=Appliance.generic(kind).best_for,
                                       can_do=Appliance.generic(kind).can_do), False
        else:
            print("Looking up the model... this can take up to a minute.")
            try:
                found, used_ai = lookup.lookup(kind, brand, model)
            except (RuntimeError, LookupError, sqlite3.Error) as error:
                self.__io.display_error(str(error))
                return
        print("Found online:" if used_ai else "Already looked up before (no AI call):")
        for line in self.describe(found):
            print("  " + line)
        confirm = self.__io.get_user_input("Add it to your kitchen? (y/n): ")
        if confirm and confirm.lower().startswith("y"):
            store.add(found)
            print(f"Added {found.display_name}. Used for every meal plan.")
