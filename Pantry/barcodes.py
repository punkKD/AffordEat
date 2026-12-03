import json
import re
import sqlite3
import urllib.error
import urllib.request
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timedelta

from Accounts import session
from Meals.shop_sections import known_food

# Barcode scanning for the pantry, without the AI: a product's barcode (the EAN or UPC
# number under the stripes) is looked up in Open Food Facts, a free, open database of
# food products that anyone can add to (openfoodfacts.org, no key, no cost). Only the
# barcode number is sent. What it says is kept here, so a product scanned before is
# known straight away, even offline. When it doesn't know a product (common for local
# brands), the name the user types is remembered for their household instead.
#
#   barcode_products   code, household_id (0 = from Open Food Facts), name for the
#                      pantry, product name, brand, pack size, when it was checked

LOOKUP_URL = "https://world.openfoodfacts.org/api/v2/product/{code}.json" \
             "?fields=code,product_name,product_name_en,generic_name,brands,quantity"
# Open Food Facts asks apps to name themselves; no personal details are sent
USER_AGENT = "AffordEat/1.0 (personal meal planner)"
TIMEOUT_SECONDS = 8
KEEP_FOUND = timedelta(days=90)      # look a known product up again after this
KEEP_MISSING = timedelta(days=7)     # and one it didn't know, sooner
MAX_NAME = 60


def _now():
    return datetime.now().astimezone()


# the barcode's digits, or ValueError when it isn't a real product barcode (8, 12, 13 or
# 14 digits with the right check digit at the end)
def clean_code(text) -> str:
    code = re.sub(r"[\s-]", "", str(text or ""))
    if not code.isdigit() or len(code) not in (8, 12, 13, 14):
        raise ValueError("A barcode is the 8 to 14 digit number under the stripes.")
    digits = [int(d) for d in code]
    total = sum(d * (3 if i % 2 == 0 else 1) for i, d in enumerate(reversed(digits[:-1])))
    if (10 - total % 10) % 10 != digits[-1]:
        raise ValueError("That barcode doesn't add up. Check the number and try again.")
    return code


@dataclass(frozen=True)
class Product:
    code: str
    name: str = ""          # what it's called in the pantry, e.g. "jasmine rice"
    product: str = ""       # the full product name, e.g. "Songhe Thai Hom Mali Jasmine Rice"
    brand: str = ""
    pack_size: str = ""     # e.g. "5 kg"
    source: str = ""        # "openfoodfacts", "yours" or "" (not known)

    @property
    def found(self):
        return bool(self.name)

    def to_json(self):
        return {"code": self.code, "name": self.name, "product": self.product,
                "brand": self.brand, "pack_size": self.pack_size, "source": self.source,
                "found": self.found}


def _text(value, limit=120):
    return " ".join(str(value or "").split())[:limit]


# a short, general name for the pantry, so plans can use it: the food it's known to be
# ("Songhe Thai Hom Mali Jasmine Rice 5kg" -> "jasmine rice"), else the product name
# without the brand and pack size
def pantry_name(product, generic="", brand="") -> str:
    for text in (generic, product):
        food = known_food(text)
        if food:
            return food
    name = _text(generic or product).lower()
    for word in re.split(r"[,;]", brand or ""):
        word = word.strip().lower()
        if word:
            name = re.sub(rf"(?<!\w){re.escape(word)}(?!\w)", " ", name)
    name = re.sub(r"\b\d+(\.\d+)?\s*(kg|g|ml|l|pcs|pc|x)\b", " ", name)
    return " ".join(name.split())[:MAX_NAME]


# asks Open Food Facts about a barcode: its answer, or None when it doesn't know it.
# Raises OSError when it can't be reached
def fetch_open_food_facts(code) -> dict | None:
    request = urllib.request.Request(LOOKUP_URL.format(code=code),
                                     headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            data = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return None             # unknown products may come back as 404
        raise OSError(f"Open Food Facts answered {error.code}.") from error
    except (urllib.error.URLError, TimeoutError, ValueError) as error:
        raise OSError("Couldn't reach Open Food Facts. Check the internet connection, "
                      "or type the name yourself.") from error
    if data.get("status") != 1 or not isinstance(data.get("product"), dict):
        return None
    return data["product"]


class BarcodeStore:
    TABLE = "barcode_products"

    def __init__(self, db_name: str, fetch=fetch_open_food_facts):
        self.__db_path = f"{db_name}.db"
        self.__fetch = fetch
        with closing(sqlite3.connect(self.__db_path)) as connection, connection:
            connection.execute(f"""
                CREATE TABLE IF NOT EXISTS {self.TABLE} (
                    code TEXT NOT NULL,
                    household_id INTEGER NOT NULL,
                    name TEXT NOT NULL DEFAULT '',
                    product TEXT NOT NULL DEFAULT '',
                    brand TEXT NOT NULL DEFAULT '',
                    pack_size TEXT NOT NULL DEFAULT '',
                    checked_at TEXT NOT NULL,
                    PRIMARY KEY (code, household_id)
                )""")

    def __row(self, code, household_id):
        with closing(sqlite3.connect(self.__db_path)) as connection:
            return connection.execute(
                f"SELECT name, product, brand, pack_size, checked_at FROM {self.TABLE} "
                f"WHERE code = ? AND household_id = ?", (code, household_id)).fetchone()

    def __save(self, code, household_id, name, product="", brand="", pack_size=""):
        with closing(sqlite3.connect(self.__db_path)) as connection, connection:
            connection.execute(
                f"""INSERT INTO {self.TABLE} (code, household_id, name, product, brand,
                        pack_size, checked_at) VALUES (?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(code, household_id) DO UPDATE SET name = excluded.name,
                        product = excluded.product, brand = excluded.brand,
                        pack_size = excluded.pack_size, checked_at = excluded.checked_at""",
                (code, household_id, name, product, brand, pack_size,
                 _now().isoformat(timespec="seconds")))

    # what a barcode is: the household's own name for it first, then what Open Food
    # Facts said (asked again when it's old). Raises ValueError for a wrong number and
    # OSError when Open Food Facts can't be reached and nothing is known yet
    def find(self, code) -> Product:
        code = clean_code(code)
        mine = self.__row(code, session.household_id())
        if mine is not None:
            return Product(code, mine[0], mine[1], mine[2], mine[3], "yours")
        saved = self.__row(code, 0)
        if saved is not None:
            age = _now() - datetime.fromisoformat(saved[4])
            if age < (KEEP_FOUND if saved[0] else KEEP_MISSING):
                return self.__from_saved(code, saved)
        try:
            found = self.__fetch(code)
        except OSError:
            if saved is not None:
                return self.__from_saved(code, saved)    # old, but better than nothing
            raise
        if found is None:
            self.__save(code, 0, "")
            return Product(code)
        product = _text(found.get("product_name") or found.get("product_name_en")
                        or found.get("generic_name"))
        brand = _text(found.get("brands"), 60)
        name = pantry_name(product, _text(found.get("generic_name")), brand)
        pack_size = _text(found.get("quantity"), 30)
        self.__save(code, 0, name, product, brand, pack_size)
        return Product(code, name, product, brand, pack_size, "openfoodfacts")

    @staticmethod
    def __from_saved(code, row):
        return Product(code, row[0], row[1], row[2], row[3], "openfoodfacts" if row[0] else "")

    # the household's own name for a product, used from then on (e.g. a local brand Open
    # Food Facts doesn't know, or a better pantry name than the one suggested)
    def remember(self, code, name, product="") -> Product:
        code = clean_code(code)
        name = " ".join(str(name or "").split()).lower()[:MAX_NAME]
        if not name:
            raise ValueError("Type what it is, e.g. jasmine rice.")
        known = self.__row(code, 0)
        product = _text(product) or (known[1] if known else "")
        brand, pack_size = (known[2], known[3]) if known else ("", "")
        self.__save(code, session.household_id(), name, product, brand, pack_size)
        return Product(code, name, product, brand, pack_size, "yours")

    # forget the household's own name (back to Open Food Facts' answer)
    def forget(self, code) -> bool:
        code = clean_code(code)
        with closing(sqlite3.connect(self.__db_path)) as connection, connection:
            cursor = connection.execute(
                f"DELETE FROM {self.TABLE} WHERE code = ? AND household_id = ?",
                (code, session.household_id()))
        return cursor.rowcount > 0
