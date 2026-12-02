import re

# Budget patterns moved out of io_manager.py so both get_budget() and
# PromptParser can use them without copying the code.
# In io_manager.py, replace the originals with:
#     from IO.budget_text import get_budget_range

NUM = r"(?:s?\$|sgd)?\s*(\d[\d,]*(?:\.\d{1,2})?)\s*(k)?(?:\s*(?:sgd|dollars?|bucks))?"
UNIT_WORDS = (
    r"\s*(?:meals?|eggs?|g\b|kg|grams?|people|persons?|days?|servings?|"
    r"pcs|packs?|cups?|tbsp|tsp|ounces?|oz|pounds?|lbs?)"
)
BUDGET_WORDS = ("budget", "spend", "afford", "$", "sgd", "dollar", "bucks")
RANGE_PATTERNS = [
    ("range", rf"between\s+{NUM}\s+(?:and|to)\s+{NUM}"),
    ("range", rf"{NUM}\s*(?:-|{chr(0x2013)}|to)\s*{NUM}"),
    ("max", rf"(?:up to|under|below|less than|no more than|at most|max(?:imum)?(?: of)?)\s+{NUM}"),
    ("max_after", rf"{NUM}(?!{UNIT_WORDS})[^.?!]{{0,30}}?\b(?:at most|max(?:imum)?|or less|tops)\b"),
    ("min", rf"(?:at least|minimum(?: of)?|more than|over)\s+{NUM}"),
    ("approx", rf"(?:around|about|roughly|approx(?:imately)?|~)\s*{NUM}"),
    ("exact", NUM),
]


def to_number(digits: str, shorthand: bool) -> float:
    value = float(digits.replace(",", ""))
    return value * 1000 if shorthand else value


def find_amount(text: str) -> tuple[float, float, int] | None:
    for kind, pattern in RANGE_PATTERNS:
        for match in re.finditer(pattern, text):
            if re.match(UNIT_WORDS, text[match.end():]):
                continue

            numbers = []
            for index in (1, 3):
                if index <= match.re.groups and match.group(index):
                    numbers.append(
                        to_number(
                            match.group(index),
                            match.group(index + 1) is not None,
                        )
                    )

            if kind == "exact":
                nearby_text = text[max(0, match.start() - 25):match.end() + 10]
                if (
                    text.strip() != match.group(0).strip()
                    and not any(word in nearby_text for word in BUDGET_WORDS)
                ):
                    continue

            if kind == "range":
                low, high = sorted(numbers[:2])
            elif kind in ("max", "max_after"):
                low, high = 0, numbers[0]
            elif kind == "min":
                low = high = numbers[0]
            elif kind == "approx":
                low = round(numbers[0] * 0.9, 2)
                high = round(numbers[0] * 1.1, 2)
            else:
                low = high = numbers[0]

            end_index = match.end(1) if kind == "max_after" else match.end()
            return low, high, end_index
    return None


def get_budget_range(prompt: str) -> None| float:
    text = prompt.lower()
    amount = find_amount(text)
    if amount is None:
        min_budget = max_budget = None
        search_areas = [text]
    else:
        min_budget, max_budget, end_index = amount
        search_areas = [text[end_index:end_index + 25], text]

    defaults = {
        "day": (7.5, 12),
        "week": (52.5, 84),
        "month": (228, 365),
        "year": (2738, 4380),
    }
    aliases = {
        "daily": "day",
        "weekly": "week",
        "monthly": "month",
        "yearly": "year",
        "annually": "year",
    }

    for area in search_areas:
        for keyword in ("daily", "day", "weekly", "week", "monthly", "month", "yearly", "annually", "year"):
            if re.search(rf"\b{keyword}\b", area):
                period = aliases.get(keyword, keyword)
                if amount is None:
                    min_budget, max_budget = defaults[period]
                return {period: (min_budget, max_budget)}

    if amount is None:
        return None
    if min_budget == max_budget:
        return min_budget
    return round((min_budget + max_budget) / 2, 2)
