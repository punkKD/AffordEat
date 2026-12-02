from datetime import date
from math import isfinite


class PantryItem:
    COUNT_UNITS = frozenset({"", "pc", "pcs", "piece", "pieces", "x"})

    # Use the same stored unit for abbreviations, full names and plurals (Xie Loong).
    _UNIT_NAMES = {
        "piece": "pcs",
        "gram": "g",
        "kilogram": "kg",
        "millilitre": "ml",
        "milliliter": "ml",
        "litre": "l",
        "liter": "l",
        "cup": "cup",
        "pack": "pack",
        "packet": "packet",
        "bag": "bag",
        "box": "box",
        "can": "can",
        "bottle": "bottle",
        "jar": "jar",
        "bunch": "bunch",
    }
    _UNIT_ALIASES = {
        **{unit: unit for unit in _UNIT_NAMES.values()},
        **_UNIT_NAMES,
        **{
            name + ("es" if name.endswith(("ch", "x")) else "s"): unit
            for name, unit in _UNIT_NAMES.items()
        },
        "pc": "pcs",
        "dozen": "dozen",
        "tsp": "tsp",
        "tbsp": "tbsp",
        "oz": "oz",
        "lb": "lb",
        "lbs": "lb",
    }

    def __init__(self, name, quantity, unit, purchase_date=None,
                 expiry_date=None, item_id=None, expiry_notified=False):
        self.__item_id = item_id
        # True once the user has been asked about this item expiring, so they are
        # only asked once, when it first expires 
        self.__expiry_notified = bool(expiry_notified)
        # Assign through the setters so validation lives in one place
        self.name = name
        self.quantity = quantity
        self.unit = unit
        self.purchase_date = purchase_date
        self.expiry_date = expiry_date

    @staticmethod
    def __to_date(value:str) -> date | None:
        if value is None or value == "":
            return None
        if isinstance(value, date):
            return value
        return date.fromisoformat(value)  # raises ValueError on bad format

    @property
    def item_id(self):
        return self.__item_id

    @item_id.setter
    def item_id(self, item_id):
        self.__item_id = item_id

    @property
    def name(self):
        return self.__name

    @name.setter
    def name(self, name):
        if not isinstance(name, str) or not name.strip():
            raise ValueError("Item name cannot be empty.")
        self.__name = name.strip().lower()

    @property
    def quantity(self):
        return self.__quantity

    @quantity.setter
    def quantity(self, quantity):
        quantity = float(quantity)
        if quantity <= 0:
            raise ValueError("Quantity must be more than 0.")
        self.__quantity = quantity

    @property
    def unit(self):
        return self.__unit

    @unit.setter
    def unit(self, unit):
        unit = unit.strip().lower() if unit else ""
        self.__unit = self._UNIT_ALIASES.get(unit, unit)

    @classmethod
    def is_known_unit(cls, unit):
        return unit.strip().lower() in cls._UNIT_ALIASES

    # Check quantities before saving so older fractional counts can still be loaded (Xie Loong).
    @classmethod
    def validate_quantity(cls, quantity, unit) -> float:
        quantity = float(quantity)
        if not isfinite(quantity) or quantity <= 0:
            raise ValueError("Quantity must be a finite number greater than 0.")
        if (unit or "").strip().lower() in cls.COUNT_UNITS and not quantity.is_integer():
            raise ValueError("Quantity must be a whole number when the unit is pieces or blank.")
        return quantity

    @property
    def purchase_date(self):
        return self.__purchase_date

    @purchase_date.setter
    def purchase_date(self, purchase_date):
        self.__purchase_date = self.__to_date(purchase_date) or date.today()

    @property
    def expiry_date(self):
        return self.__expiry_date

    @expiry_date.setter
    def expiry_date(self, expiry_date):
        expiry = self.__to_date(expiry_date)
        if expiry is not None and expiry < self.__purchase_date:
            raise ValueError("Expiry date cannot be before the purchase date.")
        self.__expiry_date = expiry

    @property
    def expiry_notified(self):
        return self.__expiry_notified

    @expiry_notified.setter
    def expiry_notified(self, notified):
        self.__expiry_notified = bool(notified)

    # True only the first time the item is seen as expired
    def is_newly_expired(self, today=None) -> bool:
        return self.is_expired(today) and not self.__expiry_notified

    def days_until_expiry(self, today=None) -> int | None:
        if self.__expiry_date is None:
            return None
        today = today or date.today()
        return (self.__expiry_date - today).days

    def is_expired(self, today=None) -> bool:
        days_left = self.days_until_expiry(today)
        return days_left is not None and days_left < 0

    def is_expiring(self, within_days=3, today=None) -> bool:
        if within_days < 0:
            raise ValueError("within_days cannot be negative.")
        days_left = self.days_until_expiry(today)
        if days_left is None:
            return False
        return 0 <= days_left <= within_days

    def to_dict(self):
        return {
            "item_id": self.__item_id,
            "name": self.__name,
            "quantity": self.__quantity,
            "unit": self.__unit,
            "purchase_date": self.__purchase_date.isoformat(),
            "expiry_date": self.__expiry_date.isoformat() if self.__expiry_date else None,
            "expiry_notified": int(self.__expiry_notified),   # SQLite stores booleans as 0/1
        }

    @classmethod
    def from_dict(cls, data):
        return cls(
            name=data["name"],
            quantity=data["quantity"],
            unit=data["unit"],
            purchase_date=data.get("purchase_date"),
            expiry_date=data.get("expiry_date"),
            item_id=data.get("item_id"),
            expiry_notified=data.get("expiry_notified", False),
        )
