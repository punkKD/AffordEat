import json
import math
import re
from dataclasses import dataclass, field
from datetime import date

from AI.ai_manager import _strip_code_fence
from AI.ai_provider_error import AIProviderError
from AI.vision_provider import ask_vision
from Meals.shop_sections import known_food
from Pantry.ingredient_name_matcher import IngredientNameMatcher
from Pantry.pantry_item import PantryItem
from Pantry.shelf_life import estimate_expiry
from Prices.price_store import MAX_PRICE, STORES

# Receipt scanning: photos of a shop receipt -> 1 vision AI call -> what was bought and
# what it cost. Everything after that is local: each line is matched to the shopping
# list and the store to a known chain, then the user ticks what to use:
#   - its price becomes their own price (Prices/price_store.py), so plans use it
#   - it goes into the pantry (a shopping-list item is ticked as bought, like by hand)
#   - what it cost counts towards what they paid for the current plan (Meals/spending.py)
# The photos are only kept while the AI reads them.

MAX_PHOTOS = 3          # a long receipt in parts, read together in one AI call
MAX_LINES = 80
PHOTO_SIZE = (1400, 2800)  # each photo at most this big, so the print stays readable
PHOTO_LIMIT = 3000
MAX_TOTAL = 10_000

RECEIPT_PROMPT = """Read this shop receipt from Singapore. It may be in parts, side by side: read left to right, then top to bottom, and count each line once.
Reply with JSON only, in this shape:
{"store": "the shop's name, e.g. FairPrice", "total": the amount paid in dollars after discounts,
 "items": [{"text": "the line as printed, e.g. SONGHE JASMINE RICE 5KG",
            "name": "a short general food name in lower case, e.g. jasmine rice, or empty for anything that isn't food or drink",
            "quantity": how many packs or pieces (1 for things sold by weight),
            "price": what the line cost in dollars after any discount on it}]}
Leave out subtotals, GST, rounding, payment, change, points, bag charges, and card or member numbers. Add a discount line into the price of the item it belongs to.
If the picture isn't a receipt, reply {"error": "not a receipt"}."""

# names on receipts that aren't the chain's own name
STORE_ALIASES = {"ntuc": "FairPrice", "fair price": "FairPrice", "donki": "Don Don Donki",
                 "cs fresh": "Cold Storage", "giant hypermarket": "Giant"}


def _words(text):
    return IngredientNameMatcher.normalise(re.sub(r"[^A-Za-z' -]", " ", str(text or ""))).split()


def _number(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, str):
        value = value.replace("$", "").replace(",", "").strip()
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


# a name the pantry and the price list accept: letters, spaces, hyphens, apostrophes
def food_name(name, text="") -> str:
    name = " ".join(re.sub(r"[^a-z' -]", " ", str(name or "").lower()).split())[:40].strip(" -'")
    if name and IngredientNameMatcher.is_valid_name(name):
        return name
    return known_food(text) or ""


# the chain a receipt's shop name belongs to ("NTUC FAIRPRICE CO-OP" -> "FairPrice"), or
# the name tidied up when it's a shop the app doesn't know
def match_store(name, stores=STORES) -> str:
    text = " ".join(str(name or "").split())[:40]
    key = re.sub(r"[^a-z]", "", text.lower())
    if not key:
        return ""
    for alias, chain in STORE_ALIASES.items():
        if re.sub(r"[^a-z]", "", alias) in key:
            return chain
    for chain in stores:
        chain_key = re.sub(r"[^a-z]", "", chain.lower())
        if chain_key and (chain_key in key or key in chain_key):
            return chain
    return text.title() if text.isupper() else text


# the shopping-list item a receipt line is for, or None: the same food ("eggs" ->
# "egg"), or a list item whose every word is on the line ("chicken thigh" for
# "boneless chicken thigh"; the longest wins)
def match_item(name, text, items):
    items = list(items)
    if not items:
        return None
    if name:
        same = IngredientNameMatcher.closest(name, items)
        if same:
            return same
    words = set(_words(name)) | set(_words(text))
    best = None
    for item in items:
        needed = _words(item)
        if needed and set(needed) <= words and (best is None or len(needed) > len(_words(best))):
            best = item
    return best


@dataclass(frozen=True)
class ReceiptLine:
    text: str            # as printed
    name: str            # a general food name, "" for things that aren't food
    quantity: int
    price: float         # what the whole line cost

    @property
    def unit_price(self):
        return round(self.price / max(1, self.quantity), 2)

    @property
    def food(self):
        return bool(self.name)


@dataclass(frozen=True)
class Receipt:
    store: str
    total: float | None
    lines: list = field(default_factory=list)

    @property
    def lines_total(self):
        return round(sum(line.price for line in self.lines), 2)

    # for the review screen: each line with the shopping-list item it seems to be for
    # (items: the current plan's shopping-list names) and what's ticked to start with
    def to_json(self, items=()):
        items = list(items)
        lines = []
        for line in self.lines:
            item = match_item(line.name, line.text, items) if line.food else None
            lines.append({"text": line.text, "name": line.name or "", "quantity": line.quantity,
                          "price": line.price, "unit_price": line.unit_price, "food": line.food,
                          "item": item, "use_price": line.food and line.unit_price <= MAX_PRICE,
                          "pantry": line.food})
        return {"store": self.store, "total": self.total, "lines_total": self.lines_total,
                "lines": lines}


# the AI's reply -> a Receipt. AIProviderError when it can't be read; ValueError when the
# picture wasn't a receipt
def parse_receipt(reply, stores=STORES) -> Receipt:
    try:
        data = json.loads(_strip_code_fence(reply or ""))
    except json.JSONDecodeError:
        text = reply or ""
        start, end = text.find("{"), text.rfind("}")
        try:
            data = json.loads(text[start:end + 1]) if 0 <= start < end else None
        except json.JSONDecodeError:
            data = None
        if data is None:
            raise AIProviderError("The AI's reply couldn't be read. Please try again.") from None
    if not isinstance(data, dict) or data.get("error"):
        raise ValueError("That doesn't look like a receipt. Take the photo again, flat and "
                         "in good light, with the whole receipt in view.")
    lines = []
    for row in data.get("items") or []:
        if not isinstance(row, dict) or len(lines) >= MAX_LINES:
            continue
        price = _number(row.get("price"))
        text = " ".join(str(row.get("text") or row.get("name") or "").split())[:80]
        if price is None or price <= 0 or price > MAX_TOTAL or not text:
            continue                          # a discount on its own, or unreadable
        quantity = _number(row.get("quantity"))
        quantity = int(round(quantity)) if quantity and 1 <= quantity <= 99 else 1
        lines.append(ReceiptLine(text, food_name(row.get("name"), text), quantity,
                                 round(price, 2)))
    if not lines:
        raise ValueError("No items could be read from that receipt. Try a sharper photo, "
                         "flat and in good light.")
    total = _number(data.get("total"))
    total = round(total, 2) if total and 0 < total <= MAX_TOTAL else None
    return Receipt(match_store(data.get("store"), stores), total, lines)


class ReceiptReader:
    # vision: the image AI providers (as for Scan Items), tried in order.
    # stores: the chains the user can pick from (PriceStore.stores)
    def __init__(self, vision=None, stores=None):
        self.__vision = list(vision or [])
        self.__stores = stores or (lambda: STORES)

    @property
    def available(self) -> bool:
        return bool(self.__vision)

    # photos of one receipt (bytes each, up to MAX_PHOTOS): 1 AI call for all of them.
    # joined: the phone already put them side by side in one picture
    def read(self, photos, joined=False) -> Receipt:
        from Recipes.recipe_import import combine_images
        if not self.__vision:
            raise ValueError("Reading receipts needs an image AI key, e.g. GEMINI_API_KEY in "
                             ".env (the same one Scan Items uses).")
        photos = [photo for photo in photos if photo]
        if len(photos) > MAX_PHOTOS:
            raise ValueError(f"Choose up to {MAX_PHOTOS} photos of one receipt.")
        # bigger than for screenshots: receipt print is small
        size = (PHOTO_LIMIT, PHOTO_LIMIT) if joined else PHOTO_SIZE
        picture = combine_images(photos, "photo", size=size, limit=PHOTO_LIMIT)
        reply = ask_vision(self.__vision, picture, "image/jpeg", RECEIPT_PROMPT)
        return parse_receipt(reply, self.__stores())


# ---------- using what the user ticked ----------

# a line the user kept, checked
@dataclass(frozen=True)
class ChosenLine:
    text: str
    name: str             # the food name (may have been changed)
    quantity: int
    price: float
    item: str | None      # the shopping-list item it's for
    use_price: bool       # becomes the user's own price
    pantry: bool          # goes into the pantry

    @property
    def unit_price(self):
        return round(self.price / max(1, self.quantity), 2)

    @property
    def unit_price_ok(self):
        return 0 < self.unit_price <= MAX_PRICE

    @classmethod
    def clean(cls, line: dict, items=()):
        text = " ".join(str(line.get("text") or "").split())[:80]
        name = food_name(line.get("name"))
        item = line.get("item") or None
        if item is not None and item not in set(items):
            raise ValueError(f"{item} is not on the shopping list.")
        price = _number(line.get("price"))
        if price is None or not 0 < price <= MAX_TOTAL:
            raise ValueError(f"Check the price of {text or name or 'a line'}.")
        quantity = _number(line.get("quantity"))
        quantity = int(round(quantity)) if quantity and 1 <= quantity <= 99 else 1
        use_price, pantry = bool(line.get("use_price")), bool(line.get("pantry"))
        if (use_price or pantry) and not (item or name):
            raise ValueError(f"Give {text or 'a line'} a food name, e.g. eggs, "
                             "or untick it.")
        return cls(text, name, quantity, round(price, 2), item, use_price, pantry)


# what the ticked lines do. prices: PriceStore; pantry: PantryManager; tick(name): ticks
# a shopping-list item as bought (one pack into the pantry, as by hand); bought: items
# already ticked. Returns {"prices": [...], "pantry": [...], "ticked": [...],
# "paid": {item: amount}} - paid is for the caller to save with the plan
def apply_receipt(lines, store, *, prices, pantry, tick=None, bought=(), today=None):
    today = today or date.today()
    store = " ".join(str(store or "").split())[:40]
    if any(line.use_price for line in lines) and not store:
        raise ValueError("Which shop is the receipt from?")
    bought = set(bought)
    done = {"prices": [], "pantry": [], "ticked": [], "paid": {}}
    for line in lines:
        target = line.item or line.name
        if line.use_price and line.unit_price_ok:
            prices.report(target, line.text.title(), line.unit_price, store, "in_store")
            done["prices"].append(target)
        if line.pantry:
            packs = line.quantity
            if line.item and tick is not None and line.item not in bought:
                tick(line.item)
                bought.add(line.item)
                done["ticked"].append(line.item)
                packs -= 1
            if packs > 0:
                pantry.add_item(PantryItem(target, packs, "pack", today,
                                           estimate_expiry(target, today)))
            done["pantry"].append(target)
        if line.item:
            done["paid"][line.item] = round(done["paid"].get(line.item, 0) + line.price, 2)
    return done

