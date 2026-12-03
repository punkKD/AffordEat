import html
import io
import ipaddress
import json
import re
import socket
import unicodedata
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from urllib.parse import parse_qs, urlparse

from AI.ai_manager import _strip_code_fence
from AI.ai_provider_error import AIProviderError
from Meals.servings import format_number
from Prices.price_estimate import PriceEstimator
from Profile.cooking_preferences import APPLIANCES, COOKWARE
from Recipes.recipe_edit import UNITS

# Importing a recipe from a web page or pasted text, as a draft for the recipe editor:
# the user checks it and saves it as their own recipe. No AI unless the user asks:
#   - recipe websites: most include the recipe as schema.org "Recipe" data for search
#     engines, which is read directly. Otherwise the page's text is read like pasted text
#   - pasted text: "Ingredients" and "Method" sections, or lines that look like them
#   - read_with_ai: 1 AI call, when the text has no recognisable recipe
#   - read_images: screenshots, combined into one picture: 1 vision AI call
#   - read_video: a public YouTube video, watched by Gemini: 1 (big) AI call, opt-in
#   - ai_prices: 1 AI call for FairPrice prices; otherwise prices are rough local
#     estimates from similar ingredients (Prices/price_estimate.py)
# TikTok and Instagram can't be read: paste their caption, or use screenshots.

MAX_PAGE_BYTES = 3_000_000
MAX_TEXT = 20_000              # characters of text read (and sent to the AI)
MAX_AI_TEXT = 12_000
MAX_IMAGES = 6                 # screenshots read together in one AI call
MAX_IMAGE_MB = 20
USER_AGENT = "Mozilla/5.0 (compatible; AffordEat recipe import)"
VIDEO_SITES = ("youtube.com", "youtu.be", "tiktok.com", "instagram.com")
_YOUTUBE_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")

_FRACTIONS = {"½": 0.5, "¼": 0.25, "¾": 0.75, "⅓": 1 / 3, "⅔": 2 / 3, "⅛": 0.125}
_FRACTION_CHARS = "".join(_FRACTIONS)
_NUMBER = (rf"(?:\d+\s+\d+/\d+|\d+/\d+|\d+(?:[.,]\d+)?\s*[{_FRACTION_CHARS}]?"
           rf"|[{_FRACTION_CHARS}])")
_AMOUNT = re.compile(rf"^(?P<a>{_NUMBER})(?:\s*(?:-|–|to)\s*(?P<b>{_NUMBER}))?\s*")

# words for units -> the editor's units (Recipes/recipe_edit.UNITS)
_UNITS = {}
for _unit, _words in {
        "g": "g gm gms gram grams gr grs", "kg": "kg kgs kilo kilos kilogram kilograms",
        "ml": "ml mls millilitre millilitres milliliter milliliters",
        "l": "l litre litres liter liters", "tsp": "tsp tsps teaspoon teaspoons",
        "tbsp": "tbsp tbsps tbs tbl tbls tablespoon tablespoons", "cup": "cup cups",
        "cloves": "clove cloves", "slices": "slice slices", "pinch": "pinch pinches dash dashes",
        "pcs": "pc pcs piece pieces"}.items():
    for _word in _words.split():
        _UNITS[_word] = _unit
_CONVERT = {"oz": 28.35, "ounce": 28.35, "ounces": 28.35,
            "lb": 453.6, "lbs": 453.6, "pound": 453.6, "pounds": 453.6}
# counted in other ways: kept as pieces, and the user is asked to check
_COUNTED = set("can cans tin tins stalk stalks sprig sprigs bunch bunches handful handfuls "
               "thumb thumbs knob knobs head heads sheet sheets packet packets pack packs "
               "block blocks bag bags stick sticks sachet sachets bowl bowls".split())
_DROP_WORDS = {"large", "medium", "small", "big", "fresh", "chopped", "minced", "sliced",
               "diced", "grated", "crushed", "finely", "roughly", "thinly", "peeled", "of"}
_EYEBALL_WORDS = ("to taste", "as needed", "as required", "for garnish", "to garnish",
                  "optional", "a little", "some ")
_EYEBALL_NAMES = {"salt", "pepper", "white pepper", "black pepper", "oil", "cooking oil",
                  "vegetable oil", "sesame oil", "olive oil", "soy sauce", "light soy sauce",
                  "dark soy sauce", "oyster sauce", "spring onion", "spring onions", "garlic",
                  "chilli", "chili", "coriander", "water", "msg", "fish sauce"}
_CHILLI = ("chilli", "chili", "cayenne", "sambal", "gochujang", "jalapeno", "jalapeño",
           "bird's eye", "mala", "sriracha")

_INGREDIENT_HEADING = re.compile(
    r"^(?:ingredients?|what you(?:'|’)?ll need|you(?:'| wi)ll need|you need)\b[\s:]*$", re.I)
_METHOD_HEADING = re.compile(
    r"^(?:method|methods|instructions?|directions?|steps|preparation|how to (?:make|cook)"
    r"(?: it)?|cooking (?:steps|instructions))\b[\s:]*$", re.I)
_BULLET = re.compile(r"^\s*(?:[-*•·▢□☐◦‣>]+|\(?\d{1,2}[.)]|step\s*\d+\s*[:.)-]?)\s*", re.I)
_NUMBERED_STEP = re.compile(r"^\s*(?:\(?\d{1,2}[.)]|step\s*\d+)", re.I)


@dataclass
class ImportResult:
    draft: dict | None                 # for the recipe editor; None when nothing was found
    message: str = ""                  # why nothing was found
    can_use_ai: bool = False           # whether reading it with AI is worth offering
    checks: list = field(default_factory=list)


# ---------- fetching a page ----------

# the page's HTML. ValueError with a message the user can act on
def fetch_page(url: str) -> str:
    url = (url or "").strip()
    if url and "://" not in url:
        url = "https://" + url
    parts = urlparse(url)
    host = (parts.hostname or "").lower()
    if parts.scheme not in ("http", "https") or not host:
        raise ValueError("That doesn't look like a web link. It should start with https://")
    if youtube_url(url):
        raise ValueError("That's a YouTube video: use “Watch the video with AI” (1 AI call), "
                         "or paste its description as text.")
    if any(host == site or host.endswith("." + site) for site in VIDEO_SITES):
        raise ValueError("TikTok and Instagram can't be read. Copy the recipe from the "
                         "caption and paste it as text, or use screenshots.")
    try:
        addresses = {info[4][0] for info in socket.getaddrinfo(host, None)}
    except (socket.gaierror, UnicodeError):
        raise ValueError("Couldn't find that website. Check the link.") from None
    for address in addresses:
        ip = ipaddress.ip_address(address.split("%")[0])
        if not ip.is_global:
            raise ValueError("Only public websites can be read.")
    request = urllib.request.Request(url, headers={
        "User-Agent": USER_AGENT, "Accept": "text/html,application/xhtml+xml"})
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            body = response.read(MAX_PAGE_BYTES)
            charset = response.headers.get_content_charset() or "utf-8"
    except urllib.error.HTTPError as error:
        if error.code in (404, 410):
            raise ValueError("That page wasn't found. Check the link.") from None
        raise ValueError(f"That site didn't let the app read the page ({error.code}). Copy "
                         "the recipe from the page and paste it as text instead.") from None
    except (urllib.error.URLError, TimeoutError, OSError):
        raise ValueError("Couldn't open that page. Check the link, or paste the recipe "
                         "as text instead.") from None
    return body.decode(charset, errors="replace")


# a YouTube video's plain link (https://www.youtube.com/watch?v=ID), or None for any
# other link. Takes watch links, youtu.be, Shorts and live links, with or without https
def youtube_url(url):
    url = (url or "").strip()
    if url and "://" not in url:
        url = "https://" + url
    parts = urlparse(url)
    host = (parts.hostname or "").lower().removeprefix("www.").removeprefix("m.")
    video = None
    if host == "youtu.be":
        video = parts.path.strip("/").split("/")[0]
    elif host in ("youtube.com", "music.youtube.com"):
        if parts.path == "/watch":
            video = (parse_qs(parts.query).get("v") or [""])[0]
        else:
            pieces = parts.path.strip("/").split("/")
            if len(pieces) >= 2 and pieces[0] in ("shorts", "live", "embed"):
                video = pieces[1]
    if video and _YOUTUBE_ID.match(video):
        return f"https://www.youtube.com/watch?v={video}"
    return None


# ---------- reading the page ----------

def _clean(text) -> str:
    text = html.unescape(re.sub(r"<[^>]+>", " ", str(text or "")))
    return " ".join(text.split())


# the schema.org Recipe in the page's JSON-LD, or None
def find_recipe_data(page: str):
    for block in re.findall(r"<script[^>]*application/ld\+json[^>]*>(.*?)</script>",
                            page, re.S | re.I):
        try:
            data = json.loads(block.strip())
        except json.JSONDecodeError:
            try:
                data = json.loads(html.unescape(block.strip()))
            except json.JSONDecodeError:
                continue
        found = _find_recipe(data)
        if found is not None:
            return found
    return None


def _find_recipe(data):
    if isinstance(data, list):
        for item in data:
            found = _find_recipe(item)
            if found is not None:
                return found
        return None
    if not isinstance(data, dict):
        return None
    kinds = data.get("@type")
    kinds = kinds if isinstance(kinds, list) else [kinds]
    if "Recipe" in kinds:
        return data
    for key in ("@graph", "mainEntity", "itemListElement"):
        if key in data:
            found = _find_recipe(data[key])
            if found is not None:
                return found
    return None


def _instructions(value) -> list[str]:
    if isinstance(value, str):
        text = re.sub(r"<(?:br|/p|/li)[^>]*>", "\n", value, flags=re.I)
        return [line for line in (_clean(part) for part in text.split("\n")) if line]
    if isinstance(value, list):
        steps = []
        for item in value:
            steps += _instructions(item)
        return steps
    if isinstance(value, dict):
        if "itemListElement" in value:              # a HowToSection
            return _instructions(value["itemListElement"])
        text = value.get("text") or value.get("name") or ""
        return [_clean(text)] if _clean(text) else []
    return []


# ISO 8601, e.g. "PT1H30M" -> 90
def iso_minutes(value) -> int:
    match = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:\d+S)?",
                         str(value or "").strip().upper())
    if not match or not any(match.groups()):
        return 0
    days, hours, minutes = (int(part or 0) for part in match.groups())
    return days * 1440 + hours * 60 + minutes


def _first_number(value) -> int:
    if isinstance(value, list):
        value = value[0] if value else ""
    match = re.search(r"\d+", str(value or ""))
    return int(match.group()) if match else 0


# the page's visible text, one line per block, for pages without recipe data
def page_text(page: str) -> str:
    page = re.sub(r"<(script|style|noscript|svg|nav|footer|header)[^>]*>.*?</\1>", " ", page,
                  flags=re.S | re.I)
    page = re.sub(r"<(?:br|/p|/li|/h\d|/div|/tr|li)[^>]*>", "\n", page, flags=re.I)
    lines = (_clean(line) for line in re.sub(r"<[^>]+>", " ", page).split("\n"))
    return "\n".join(line for line in lines if line)[:MAX_TEXT]


# ---------- reading ingredient lines ----------

def _number(text) -> float:
    text = text.strip().replace(",", ".")
    total = 0.0
    for part in re.findall(rf"\d+/\d+|\d+(?:\.\d+)?|[{_FRACTION_CHARS}]", text):
        if part in _FRACTIONS:
            total += _FRACTIONS[part]
        elif "/" in part:
            top, bottom = part.split("/")
            total += float(top) / float(bottom) if float(bottom) else 0
        else:
            total += float(part)
    return total


# one ingredient line -> an editor row (name, amount, unit, product, price, agar_agar),
# plus "line" (what it said) and "check" (what to look at), e.g.
# "2 stalks spring onions, chopped" -> 2 pcs "spring onions", check "was “stalks”"
def read_ingredient_line(line: str) -> dict:
    original = " ".join(_BULLET.sub("", line, count=1).split())
    text = re.sub(r"\([^)]*\)", " ", original)          # "(about 200 g)", "(optional)"
    lower = text.lower()
    eyeball = any(word in f" {lower} " for word in _EYEBALL_WORDS) or "(optional)" in \
        original.lower()
    checks = []
    amount, unit = None, ""
    text = re.sub(r"^\s*(?:an?|one)\s+(?=[A-Za-z])", "1 ", text.strip(), flags=re.I)
    first_word = (text.split() or [""])[0].lower()
    if first_word in _COUNTED or first_word in _UNITS:      # "Handful of coriander"
        text = "1 " + text
    match = _AMOUNT.match(text)
    rest = text
    if match:
        first, second = _number(match.group("a")), match.group("b")
        amount = max(first, _number(second)) if second else first
        if second:
            checks.append("was a range")
        rest = text[match.end():]
        word = re.match(r"([A-Za-z]+)\.?\b\s*", rest)
        if word:
            unit_word = word.group(1).lower()
            if unit_word in _UNITS:
                unit, rest = _UNITS[unit_word], rest[word.end():]
            elif unit_word in _CONVERT:
                amount = round(amount * _CONVERT[unit_word])
                unit, rest = "g", rest[word.end():]
                checks.append(f"converted from {unit_word}")
            elif unit_word in _COUNTED:
                unit, rest = "pcs", rest[word.end():]
                checks.append(f"was “{unit_word}”")
        if not unit:
            unit = "pcs"
    name = rest.split(",")[0]
    name = re.split(r"\s+(?:to taste|as needed|as required|for garnish|to garnish|"
                    r"or more|or to taste)\b", name, flags=re.I)[0]
    words = [w for w in re.sub(r"[^\w\s'’-]", " ", name).lower().split()]
    while words and words[0] in _DROP_WORDS:
        words.pop(0)
    if unit == "pcs" and len(words) > 1 and words[-1] in ("clove", "cloves"):
        unit, words = "cloves", words[:-1]                   # "2 garlic cloves"
    name = " ".join(words)
    if not name:
        checks.append("add the ingredient's name")
    if amount is not None and amount <= 0:
        amount = None
    if amount is None and not eyeball and name not in _EYEBALL_NAMES:
        checks.append("no amount")
    return {"name": name[:60], "amount": format_number(amount) if amount else "",
            "unit": unit if amount else "", "product": "", "price": "",
            "agar_agar": bool(eyeball or name in _EYEBALL_NAMES),
            "line": original[:160], "check": "; ".join(checks)}


def _step(line) -> str:
    return " ".join(_BULLET.sub("", line, count=1).split())


def _split_long(steps):
    if len(steps) == 1 and len(steps[0]) > 300:
        return [s.strip() for s in re.split(r"(?<=[.!?])\s+(?=[A-Z])", steps[0]) if s.strip()]
    return steps


def _title(line) -> str:
    text = "".join(ch for ch in line if not unicodedata.category(ch).startswith("S"))
    text = re.sub(r"^\s*(?:recipe\s*[:-]\s*)", "", text, flags=re.I)
    return " ".join(text.split()).strip(" -:|·")[:80]


def _looks_like_ingredient(line) -> bool:
    text = _BULLET.sub("", line, count=1) if not _NUMBERED_STEP.match(line) else line
    return bool(_AMOUNT.match(text.strip())) and len(text.split()) <= 10 \
        and not _NUMBERED_STEP.match(line)


def _servings(text) -> int:
    match = (re.search(r"\b(?:serves|servings?|makes|yields?|portions?)\s*:?\s*(\d+)", text, re.I)
             or re.search(r"\b(\d+)\s*(?:servings|portions|people|pax)\b", text, re.I))
    return int(match.group(1)) if match else 0


def text_minutes(text) -> int:
    def minutes(part):
        hours = re.search(r"(\d+)\s*(?:h|hr|hrs|hour|hours)\b", part, re.I)
        mins = re.search(r"(\d+)\s*(?:m|min|mins|minute|minutes)\b", part, re.I)
        return (int(hours.group(1)) * 60 if hours else 0) + (int(mins.group(1)) if mins else 0)

    for label in (r"total(?: time)?", r"ready in", r"takes"):
        match = re.search(rf"\b{label}\s*:?\s*([^\n]{{0,30}})", text, re.I)
        if match and minutes(match.group(1)):
            return minutes(match.group(1))
    total = 0
    for label in (r"prep(?:aration)?(?: time)?", r"cook(?:ing)?(?: time)?"):
        match = re.search(rf"\b{label}\s*:?\s*([^\n]{{0,30}})", text, re.I)
        if match:
            total += minutes(match.group(1))
    return total


# pasted text -> (name, ingredient lines, steps, servings, minutes)
def split_text(text: str):
    lines = [line.strip() for line in str(text or "")[:MAX_TEXT].splitlines()]
    name, ingredients, steps, section = "", [], [], None
    for line in lines:
        if not line:
            continue
        bare = _BULLET.sub("", line, count=1) if not _NUMBERED_STEP.match(line) else line
        if _INGREDIENT_HEADING.match(bare.strip()):
            section = "ingredients"
            continue
        if _METHOD_HEADING.match(bare.strip()):
            section = "method"
            continue
        if line.endswith(":") and len(line) < 40:           # "For the sauce:"
            continue
        if section == "ingredients":
            ingredients.append(line)
        elif section == "method":
            steps.append(_step(line))
        elif not name and not _looks_like_ingredient(line) and len(line) <= 90 \
                and not _servings(line) and not text_minutes(line):
            name = _title(line)
        elif _looks_like_ingredient(line):
            ingredients.append(line)
        elif _NUMBERED_STEP.match(line) or len(line.split()) > 8:
            steps.append(_step(line))
    return name, ingredients, _split_long([s for s in steps if s]), _servings(text), \
        text_minutes(text)


# the equipment the steps mention, e.g. "Heat the wok" -> ["wok"]
def equipment_from(steps) -> list[str]:
    text = " " + " ".join(steps).lower() + " "
    words = sorted({word for _key, (_label, names) in list(APPLIANCES.items())
                    + list(COOKWARE.items()) for word in names}, key=len, reverse=True)
    found = []
    for word in words:
        if re.search(rf"\b{re.escape(word)}\b", text) and \
                not any(word in longer for longer in found):
            found.append(word)
    return found


# ---------- screenshots ----------

# several screenshots -> one JPEG, side by side in rows of up to 3 (phone screenshots
# are tall), so the AI reads them all in one call. ValueError for anything not an image
def combine_images(images) -> bytes:
    from PIL import Image, ImageOps, UnidentifiedImageError

    images = [data for data in images if data][:MAX_IMAGES]
    if not images:
        raise ValueError("Choose at least one screenshot.")
    pictures = []
    for data in images:
        if len(data) > MAX_IMAGE_MB * 1024 * 1024:
            raise ValueError(f"A screenshot is over {MAX_IMAGE_MB} MB.")
        try:
            with Image.open(io.BytesIO(data)) as opened:
                picture = ImageOps.exif_transpose(opened).convert("RGB")
        except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
            raise ValueError("One of those files couldn't be opened as a picture.") from None
        picture.thumbnail((1000, 2000))
        pictures.append(picture)
    columns = min(3, len(pictures))
    rows = [pictures[i:i + columns] for i in range(0, len(pictures), columns)]
    gap = 16
    width = max(sum(p.width for p in row) + gap * (len(row) - 1) for row in rows)
    height = sum(max(p.height for p in row) for row in rows) + gap * (len(rows) - 1)
    sheet = Image.new("RGB", (width, height), "white")
    top = 0
    for row in rows:
        left = 0
        for picture in row:
            sheet.paste(picture, (left, top))
            left += picture.width + gap
        top += max(p.height for p in row) + gap
    sheet.thumbnail((2400, 2400))
    buffer = io.BytesIO()
    sheet.save(buffer, "JPEG", quality=85)
    return buffer.getvalue()


# ---------- the importer ----------

class RecipeImporter:
    # vision: the image AI providers (as for Scan Items), tried in order.
    # video: something with read(youtube_url, prompt), e.g. AI/gemini_video_reader.py
    def __init__(self, recipe_store=None, price_store=None, ask_ai=None, fetch=fetch_page,
                 vision=None, video=None):
        self.__estimator = PriceEstimator(recipe_store, price_store)
        self.__ask_ai = ask_ai
        self.__fetch = fetch
        self.__vision = list(vision or [])
        self.__video = video

    @property
    def video_available(self) -> bool:
        return self.__video is not None

    # 1 big AI call: Gemini watches a public YouTube video
    def read_video(self, url) -> ImportResult:
        link = youtube_url(url)
        if link is None:
            raise ValueError("That isn't a YouTube video link.")
        if self.__video is None:
            raise ValueError("Watching videos needs a Gemini key (GEMINI_API_KEY in .env).")
        prompt = AI_READ_PROMPT.format(units=", ".join(UNITS)).replace(
            "The recipe:\n", AI_VIDEO_NOTE)
        return self.__from_ai(self.__video.read(link, prompt), link,
                              "Read by AI from the video")

    @property
    def ai_available(self) -> bool:
        return self.__ask_ai is not None

    @property
    def images_available(self) -> bool:
        return bool(self.__vision)

    # 1 AI call for all the screenshots (bytes of each picture)
    def read_images(self, images) -> ImportResult:
        if not self.__vision:
            raise ValueError("Reading screenshots needs an image AI key, e.g. GEMINI_API_KEY "
                             "in .env (the same one Scan Items uses).")
        picture = combine_images(images)
        prompt = (AI_READ_PROMPT.format(units=", ".join(UNITS))
                  + "[the recipe is in this picture: screenshots side by side, read left "
                    "to right, then top to bottom]")
        errors = []
        for provider in self.__vision:
            try:
                reply = provider.analyse_image(picture, "image/jpeg", prompt)
            except Exception as error:     # the next provider may work
                errors.append(f"{getattr(provider, 'model_name', 'AI')}: "
                              f"{str(error).split('{')[0].strip() or type(error).__name__}")
                continue
            return self.__from_ai(reply, "", "Read by AI from your screenshots")
        raise AIProviderError("; ".join(errors) or "No image AI is set up.")

    # no AI. ValueError for a link that can't be opened
    def read(self, *, url=None, text=None) -> ImportResult:
        source = (url or "").strip()
        if source:
            page = self.__fetch(source)
            data = find_recipe_data(page)
            if data is not None:
                return self.__from_data(data, source)
            text = page_text(page)
        name, lines, steps, servings, minutes = split_text(text)
        what = "page" if source else "text"
        if not lines or not steps:
            missing = " or ".join(part for part, found in (("ingredients", lines),
                                                           ("steps", steps)) if not found)
            return ImportResult(None, f"Couldn't find the recipe's {missing} in that {what}.",
                                can_use_ai=self.ai_available)
        return ImportResult(self.__draft(
            name, [read_ingredient_line(line) for line in lines], steps, servings, minutes,
            source, f"Read from the {what}"))

    # 1 AI call: for text the local reading couldn't follow
    def read_with_ai(self, *, url=None, text=None) -> ImportResult:
        if self.__ask_ai is None:
            raise ValueError("No AI is set up for reading recipes.")
        source = (url or "").strip()
        if source:
            text = page_text(self.__fetch(source))
        text = str(text or "").strip()[:MAX_AI_TEXT]
        if not text:
            raise ValueError("Paste the recipe first.")
        reply = self.__ask_ai(AI_READ_PROMPT.format(units=", ".join(UNITS)) + text)
        return self.__from_ai(reply, source, "Read by AI")

    # the AI's JSON (AI_READ_PROMPT) -> a draft
    def __from_ai(self, reply, source, how) -> ImportResult:
        try:
            data = json.loads(_strip_code_fence(reply or ""))
        except json.JSONDecodeError:
            raise AIProviderError("The AI's reply couldn't be read. Please try again.") from None
        if not isinstance(data, dict) or data.get("error") or not data.get("ingredients"):
            return ImportResult(None, "The AI couldn't find a recipe in that.")
        rows = []
        for item in data.get("ingredients") or []:
            if not isinstance(item, dict):
                continue
            row = read_ingredient_line(str(item.get("line") or item.get("name") or ""))
            name = " ".join(str(item.get("name") or "").lower().split())[:60]
            quantity = item.get("quantity")
            unit = str(item.get("unit") or "").strip().lower()
            row.update({"name": name or row["name"],
                        "amount": format_number(float(quantity))
                        if isinstance(quantity, (int, float)) and quantity > 0 else "",
                        "unit": unit if unit in UNITS else ("pcs" if quantity else ""),
                        "agar_agar": bool(item.get("agar_agar")),
                        "check": "read by AI"})
            rows.append(row)
        steps = [" ".join(str(step).split()) for step in data.get("steps") or [] if str(step).strip()]
        draft = self.__draft(_title(str(data.get("name") or "")), rows, steps,
                             _first_number(data.get("servings")), _first_number(
                                 data.get("total_minutes")), source, how,
                             equipment=[str(e) for e in data.get("equipment") or []],
                             spice=_first_number(data.get("spice_level")))
        return ImportResult(draft)

    # 1 AI call: FairPrice products and prices for the rows whose price is only a rough
    # guess (or missing). Rows with the user's own price, or this ingredient's price from
    # their other recipes, are kept
    def ai_prices(self, rows) -> list[dict]:
        if self.__ask_ai is None:
            raise ValueError("No AI is set up for prices.")
        wanted = [row for row in rows if str(row.get("name") or "").strip()
                  and row.get("price_basis") not in ("yours", "same", "typed")]
        if not wanted:
            return rows
        items = [{"name": row["name"], "amount": f"{row.get('amount', '')} "
                  f"{row.get('unit', '')}".strip()} for row in wanted]
        reply = self.__ask_ai(AI_PRICE_PROMPT + json.dumps(items, ensure_ascii=False))
        try:
            data = json.loads(_strip_code_fence(reply or ""))
        except json.JSONDecodeError:
            raise AIProviderError("The AI's reply couldn't be read. Please try again.") from None
        prices = data.get("prices") if isinstance(data, dict) else data
        by_name = {}
        for item in prices or []:
            if isinstance(item, dict):
                by_name[" ".join(str(item.get("name") or "").lower().split())] = item
        for row in wanted:
            item = by_name.get(" ".join(row["name"].lower().split()))
            try:
                price = float((item or {}).get("estimated_price_sgd") or 0)
            except (TypeError, ValueError):
                price = 0
            if 0 < price <= 500:
                row["price"] = f"{price:.2f}"
                row["product"] = " ".join(str(item.get("product") or "").split())[:100]
                row["price_note"] = "AI estimate of the FairPrice price"
                row["price_basis"] = "ai"
        return rows

    def __from_data(self, data, source) -> ImportResult:
        lines = [_clean(line) for line in (data.get("recipeIngredient")
                                           or data.get("ingredients") or [])
                 if isinstance(line, str) and _clean(line)]
        steps = _split_long(_instructions(data.get("recipeInstructions")))
        if not lines or not steps:
            return ImportResult(None, "That page's recipe has no ingredients or steps listed.",
                                can_use_ai=self.ai_available)
        minutes = iso_minutes(data.get("totalTime")) or (
            iso_minutes(data.get("prepTime")) + iso_minutes(data.get("cookTime")))
        tools = [_clean(t.get("name") if isinstance(t, dict) else t)
                 for t in (data.get("tool") or []) if t]
        return ImportResult(self.__draft(
            _title(_clean(data.get("name"))), [read_ingredient_line(line) for line in lines],
            steps, _first_number(data.get("recipeYield")), minutes, source,
            "Read from the website's recipe", equipment=[t for t in tools if t]))

    def __draft(self, name, rows, steps, servings, minutes, source, how, *,
                equipment=None, spice=None) -> dict:
        rows = [row for row in rows if row["name"] or row["amount"]][:60]
        self.__estimator.fill(rows)
        steps = steps[:60]
        found = list(equipment or [])
        for word in equipment_from(steps):
            if word.lower() not in {item.lower() for item in found}:
                found.append(word)
        hot = any(word in row["name"] for row in rows for word in _CHILLI)
        if spice is None:
            spice = 1 if hot else 0
        checks = [f"{how}. Check each ingredient against its original words (shown under "
                  "it), then save."]
        flagged = sum(1 for row in rows if row["check"] and row["check"] != "read by AI")
        if flagged:
            checks.append(f"{flagged} ingredient{'s' if flagged != 1 else ''} marked "
                          "“Check” need a look.")
        if not name:
            checks.append("Give the recipe a name.")
        if not minutes:
            checks.append("Add the total time.")
        if hot:
            checks.append("It has chilli: check the spice level.")
        return {"name": name, "servings": max(1, min(servings or 1, 12)),
                "total_minutes": max(0, min(minutes or 0, 600)),
                "spice_level": max(0, min(spice or 0, 3)), "difficulty": 0,
                "ingredients": rows, "steps": [s[:600] for s in steps], "equipment": found,
                "notes": f"Source: {source}" if source else "", "source": source,
                "checks": checks}


AI_READ_PROMPT = """Turn this recipe into JSON for a home cook in Singapore. Reply with JSON only:
{{"name": "the dish", "servings": 2, "total_minutes": 30, "spice_level": 0,
 "ingredients": [{{"line": "the original words", "name": "simple generic lowercase name, e.g. chicken thigh",
   "quantity": 2, "unit": "one of: {units}, or empty", "agar_agar": false}}],
 "steps": ["one instruction per step, in order, without numbers"],
 "equipment": ["every pot, pan and appliance, e.g. wok, rice cooker"]}}
Keep the recipe as written: never invent ingredients, amounts or steps. quantity is a
number, or null when none is given. Use "pcs" for whole things you count. agar_agar is
true when the amount can be eyeballed to taste (salt, oil, garlic, soy sauce).
spice_level: 0 not spicy, 1 mild, 2 medium, 3 hot.
If the text has no recipe, reply {{"error": "no recipe"}}.

The recipe:
"""

AI_VIDEO_NOTE = """The recipe is in this cooking video. Use what is said, what is shown and any
text on screen. "line" is how the video gives that ingredient, e.g. "two eggs" or
"a splash of soy sauce". When the video gives no amount, use null: don't guess one.
If it isn't a cooking video, reply {"error": "no recipe"}.
"""

AI_PRICE_PROMPT = """Estimate current FairPrice (Singapore) prices. For each ingredient give the
cheapest suitable product to buy (brand and product, without the pack size) and its pack
price in SGD as a number above 0. Reply with JSON only:
{"prices": [{"name": "the ingredient name as given", "product": "...", "estimated_price_sgd": 2.5}]}

Ingredients:
"""
