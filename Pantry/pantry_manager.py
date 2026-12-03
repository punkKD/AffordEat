from datetime import date

from Accounts import session
from Pantry.ingredient_name_matcher import IngredientNameMatcher
from Pantry.pantry_item import PantryItem
from Pantry.shelf_life import estimate_expiry


# loads, stores and searches the household's pantry
# the pantry is the single source of truth for ingredients at home. Each household has
# its own (Accounts/session.py says whose); every household's is kept in memory
class PantryManager:
    TABLE_NAME = "pantry_items"
    COLUMNS = ["name", "quantity", "unit", "purchase_date", "expiry_date", "expiry_notified"]
    # units that all mean "a number of things", so 3 eggs and 2 pcs of egg stack (Kah Ding)
    COUNT_UNITS = PantryItem.COUNT_UNITS

    def __init__(self, storage, db_name):
        self.__storage = storage   # a DBStorage
        self.__db_name = db_name
        self.__households = {}     # household id -> its list of PantryItem
        self.load()

    # the acting household's items, read from the database the first time
    @property
    def __items(self):
        household = session.household_id()
        if household not in self.__households:
            self.load()
        return self.__households[household]

    @property
    def items(self):
        return list(self.__items)   # a copy, so other classes can't change the real list

    # reads every pantry row from the database into PantryItem objects
    def load(self) -> None:
        rows = self.__storage.load_all_data(self.__db_name, self.TABLE_NAME)
        household = session.household_id()
        items = self.__households[household] = []
        for row in rows:   # each row is a dict, e.g. {"id": 1, "name": "milk", ...}
            if row.get("household_id", 1) != household:
                continue
            items.append(PantryItem(
                name=row["name"],
                quantity=row["quantity"],
                unit=row["unit"],
                purchase_date=row["purchase_date"],
                expiry_date=row["expiry_date"],
                item_id=row["id"],
                expiry_notified=row["expiry_notified"],
            ))
        return

    # returns True if the item was stacked onto one already in the pantry, False if it was
    # saved as a new row. "egg" and "eggs" count as the same ingredient (Kah Ding)
    def add_item(self, item: PantryItem) -> bool:
        PantryItem.validate_quantity(item.quantity, item.unit)
        existing = self.find_stackable(item.name, item.unit, expiry_date=item.expiry_date)
        if existing is not None:
            self.__set_quantity(existing, existing.quantity + item.quantity)
            return True
        data = item.to_dict()
        row = [data[column] for column in self.COLUMNS] + [session.household_id()]
        self.__storage.save_data(self.__db_name, self.TABLE_NAME,
                                 self.COLUMNS + ["household_id"], row)
        self.load()   # reload so the new item gets its database id
        return False

    # Match the ingredient, compatible unit and expiry date before stacking (Xie Loong, Kah Ding).
    def find_stackable(self, name: str, unit: str = "", *, expiry_date: date | None = None) -> PantryItem | None:
        unit = (unit or "").strip().lower()
        for item in self.__items:
            if (item.expiry_date == expiry_date
                    and self.__same_unit(item.unit, unit)
                    # Keep older fractional counts separate until they are corrected.
                    and (item.unit not in self.COUNT_UNITS or item.quantity.is_integer())
                    and IngredientNameMatcher.same_ingredient(item.name, name)):
                return item
        return None

    def __same_unit(self, first, second):
        return first == second or (first in self.COUNT_UNITS and second in self.COUNT_UNITS)

    def remove_item(self, name: str) -> None:
        item = self.find_item(name)
        if item is None:
            raise ValueError(f"'{name}' is not in the pantry.")
        self.remove_item_by_id(item.item_id)

    # Remove the exact pantry batch, even when other batches share its name (Xie Loong).
    # ticked as bought on the shopping list: one pack, bought today, with its expiry
    # guessed from its usual shelf life. Returns the expiry used, to undo it later
    def add_bought(self, name: str, today: date | None = None) -> date | None:
        today = today or date.today()
        expiry = estimate_expiry(name, today)
        self.add_item(PantryItem(name, 1, "pack", today, expiry))
        return expiry

    # unticked again: takes that one pack back out. False if it's no longer there
    def remove_bought(self, name: str, expiry_date: date | None) -> bool:
        item = self.find_stackable(name, "pack", expiry_date=expiry_date)
        if item is None:
            return False
        if item.quantity > 1:
            self.__set_quantity(item, item.quantity - 1)
        else:
            self.remove_item_by_id(item.item_id)
        return True

    def remove_item_by_id(self, item_id):
        item = next((batch for batch in self.__items if batch.item_id == item_id), None)
        if item is None:
            raise ValueError(f"Pantry item {item_id} was not found.")
        self.__storage.delete_data(self.__db_name, self.TABLE_NAME, item_id)
        self.__items.remove(item)
        return

    def update_quantity(self, name: str, new_quantity: float, *, item_id: int | None = None) -> None:
        item = self.find_item(name, item_id=item_id)
        if item is None:
            raise ValueError(f"'{name}' is not in the pantry.")
        self.__set_quantity(item, new_quantity)
        return

    # changes the amount and its unit together, e.g. "1 pack" -> "500 g", because a count
    # unit needs a whole number while grams don't
    def update_amount(self, name: str, new_quantity: float, new_unit: str, *,
                      item_id: int | None = None) -> None:
        item = self.find_item(name, item_id=item_id)
        if item is None:
            raise ValueError(f"'{name}' is not in the pantry.")
        quantity = PantryItem.validate_quantity(new_quantity, new_unit)
        old_unit = item.unit
        item.unit = new_unit
        try:
            self.__storage.update_data(self.__db_name, self.TABLE_NAME,
                                       "unit", item.unit, item.item_id)
        except Exception:
            item.unit = old_unit
            raise
        self.__set_quantity(item, quantity)

    # changes this exact row, so stacking never updates a same-named row with another unit
    def __set_quantity(self, item: PantryItem, new_quantity) -> None:
        quantity = PantryItem.validate_quantity(new_quantity, item.unit)
        self.__storage.update_data(self.__db_name, self.TABLE_NAME,
                                   "quantity", quantity, item.item_id)
        item.quantity = quantity

    # sets a new expiry date, e.g. the user checked and the item is still fine.
    # Resets the reminder, so the user is asked again if it expires on the new date
    def update_expiry(self, name: str, new_expiry_date, *, item_id: int | None = None) -> None:
        item = self.find_item(name, item_id=item_id)
        if item is None:
            raise ValueError(f"'{name}' is not in the pantry.")
        self.__set_expiry(item, new_expiry_date)
        return

    def __set_expiry(self, item: PantryItem, new_expiry_date) -> None:
        item.expiry_date = new_expiry_date   # the setter checks the date first
        item.expiry_notified = False
        expiry_text = item.expiry_date.isoformat() if item.expiry_date else None
        self.__storage.update_data(self.__db_name, self.TABLE_NAME,
                                   "expiry_date", expiry_text, item.item_id)
        self.__storage.update_data(self.__db_name, self.TABLE_NAME,
                                   "expiry_notified", 0, item.item_id)

    # items that have expired since the user was last asked about them
    def get_newly_expired(self) -> list[PantryItem]:
        return [item for item in self.__items if item.is_newly_expired()]

    # remembers that the user has been asked about this item, so they aren't asked again
    def mark_notified(self, item: PantryItem) -> None:
        item.expiry_notified = True
        self.__storage.update_data(self.__db_name, self.TABLE_NAME,
                                   "expiry_notified", 1, item.item_id)
        return

    # exact name first; otherwise the same ingredient written differently ("Eggs" finds "egg")
    def find_item(self, name: str, *, item_id: int | None = None) -> PantryItem | None:
        name = name.strip().lower()
        for item in self.__items:
            if item.name == name and (item_id is None or item.item_id == item_id):
                return item
        for item in self.__items:
            if (item_id is None or item.item_id == item_id) and IngredientNameMatcher.same_ingredient(item.name, name):
                return item
        return None

    def has_item(self, name: str) -> bool:
        return self.find_item(name) is not None

    # names of usable (not expired) items, for MealPlanRequest.ingredients_at_home
    def get_ingredient_names(self) -> list[str]:
        return [item.name for item in self.__items if not item.is_expired()]

    def get_expiring(self, within_days=3) -> list[PantryItem]:
        return [item for item in self.__items if item.is_expiring(within_days)]

    def get_expired(self) -> list[PantryItem]:
        return [item for item in self.__items if item.is_expired()]
