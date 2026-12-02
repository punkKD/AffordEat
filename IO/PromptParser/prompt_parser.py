import json
import math
import re

from IO.PromptParser.budget_text import get_budget_range
from IO.ingredient_input import is_known_ingredient


# turns one free-text message into draft inputs for a MealPlanRequest
# regex first: fast, free, works offline and gives the same answer every time.
# The AI is only asked for the required fields regex could not find, if ask_ai is given.
class PromptParser:
    MIN_BUDGET = 5.0
    MIN_MEALS = 1
    MAX_MEALS = 21
    REQUIRED_FIELDS = ["budget", "number_of_meals"]
    MAIN_DIETS = ["vegetarian", "vegan", "pescatarian"]   # only one can be chosen

    NUMBER_WORDS = {
        "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
        "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13,
        "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18,
        "nineteen": 19, "twenty": 20, "twenty-one": 21,
    }
    # "5 meals", "five dinners", "7 lunches"
    MEALS_PATTERN = (
        r"\b(\d+|twenty-one|" + "|".join(sorted(NUMBER_WORDS, key=len, reverse=True)) + r")"
        r"\s+(?:\w+\s+)?(?:meals?|dinners?|lunch(?:es)?|breakfasts?)\b"
    )
    # dietary requirement -> phrases that mean it (same names as get_dietary_req)
    DIET_PATTERNS = {
        "vegetarian": r"\b(?:vegetarian|veggie|no meat)\b",
        "vegan": r"\bvegan\b",
        "pescatarian": r"\b(?:pescatarian|pescetarian)\b",
        "halal": r"\bhalal\b",
        "kosher": r"\bkosher\b",
        "gluten_free": r"\b(?:gluten[- ]?free|no gluten|coeliac|celiac)\b",
        "dairy_free": r"\b(?:dairy[- ]?free|no dairy|lactose[- ]intolerant)\b",
        "egg_free": r"\b(?:egg[- ]?free|no eggs?)\b",
    }
    # the part of the message after "I have ...", "at home I've got ...", "leftover ..."
    INGREDIENT_TRIGGERS = (
        r"(?:\bi\s+(?:already\s+)?(?:have|got)|\bi've\s+got|\bat\s+home(?:\s+i\s+have)?"
        r"|\bin\s+my\s+(?:fridge|pantry))"
    )
    INGREDIENTS_PATTERN = INGREDIENT_TRIGGERS + r"\s*:?\s*(.+?)(?:[.;!?]|\bbut\b|$)"
    # quantities and filler words in front of an ingredient: "2 eggs", "some rice", "500g chicken"
    QUANTITY_PATTERN = (
        r"^(?:\d+(?:\.\d+)?\s*(?:g|kg|ml|l|pcs|packs?|cups?|tbsp|tsp)?\b\s*(?:of\s+)?"
        r"|(?:a|an|some|half\s+a|a\s+bit\s+of|a\s+few|leftover)\s+)"
    )

    AI_PROMPT = (
        "Extract these fields from the user's message: {fields}.\n"
        "Respond ONLY with a JSON object using those keys. Use a number for budget (SGD) "
        "and an integer for number_of_meals, or null if the user did not say.\n\n"
        "User message: {text}"
    )

    # ask_ai: optional function that takes a prompt and returns the AI's text,
    # e.g. ai_manager.get_api. Leave it out for regex only.
    def __init__(self, ask_ai=None):
        self.__ask_ai = ask_ai
        self.__missing_fields = []
        self.__errors = {}

    @property
    def missing_fields(self):
        return list(self.__missing_fields)

    @property
    def errors(self):
        return dict(self.__errors)

    # returns a dict with the same keys as MealPlanRequest's constructor.
    # Missing or invalid values are None and listed in missing_fields, so the
    # IO only asks for those. Not a MealPlanRequest yet, as it may be incomplete.
    def parse(self, text: str) -> dict:
        if not text or not text.strip():
            raise ValueError("Message cannot be empty.")
        self.__missing_fields = []
        self.__errors = {}
        text = text.strip().lower()

        draft = {
            "budget": self.__check_budget(self.__find_budget(text)),
            "number_of_meals": self.__check_meals(self.__find_meals(text)),
            "ingredients_at_home": self.__find_ingredients(text),
            "dietary_requirements": self.__find_diets(text),
        }

        # only ask the AI for required fields regex missed and the user didn't get wrong
        gaps = [field for field in self.REQUIRED_FIELDS
                if draft[field] is None and field not in self.__errors]
        if gaps and self.__ask_ai is not None:
            self.__fill_with_ai(text, draft, gaps)

        for field in self.REQUIRED_FIELDS:
            if draft[field] is None:
                self.__missing_fields.append(field)
        return draft

    # ---------- regex ----------

    @staticmethod
    def __find_budget(text: str) -> float:
        budget = get_budget_range(text)   # the same patterns get_budget() uses
        if isinstance(budget, dict):      # e.g. {"week": (45.0, 55.0)} for "around $50 a week"
            low, high = next(iter(budget.values()))
            return round((low + high) / 2, 2)
        return budget

    def __find_meals(self, text: str) -> int | None:
        match = re.search(self.MEALS_PATTERN, text)
        if match is None:
            return None
        number = match.group(1)
        return int(number) if number.isdigit() else self.NUMBER_WORDS[number]

    def __find_diets(self, text: str) -> list[str]:
        diets = [diet for diet, pattern in self.DIET_PATTERNS.items()
                 if re.search(pattern, text)]
        main = [diet for diet in diets if diet in self.MAIN_DIETS]
        if len(main) > 1:
            self.__errors["dietary_requirements"] = (
                "Choose only one main diet: vegetarian, vegan or pescatarian.")
            diets = [diet for diet in diets if diet not in self.MAIN_DIETS]
        return diets

    def __find_ingredients(self, text: str) -> list[str]:
        ingredients = []
        for match in re.finditer(self.INGREDIENTS_PATTERN, text):
            # split "eggs, rice and some spinach" into separate items
            for item in re.split(r",|\band\b|&", match.group(1)):
                # "i already have eggs" inside a longer match -> "eggs"
                item = re.split(self.INGREDIENT_TRIGGERS, item)[-1].strip(" :")
                item = re.sub(self.QUANTITY_PATTERN, "", item).strip()
                # keep it only if it looks like food, so "$40" or "5 meals" are skipped
                if item and is_known_ingredient(item) and item not in ingredients:
                    ingredients.append(item)
        return ingredients

    # ---------- AI fallback ----------

    def __fill_with_ai(self, text: str, draft: dict, gaps: list[str]) -> None:
        try:
            raw = self.__ask_ai(self.AI_PROMPT.format(fields=", ".join(gaps), text=text))
            data = json.loads(raw.replace("```json", "").replace("```", "").strip())
        except Exception:
            return   # AI unavailable or unreadable: the IO just asks for the missing fields
        if not isinstance(data, dict):
            return
        if "budget" in gaps:
            draft["budget"] = self.__check_budget(data.get("budget"))
        if "number_of_meals" in gaps:
            draft["number_of_meals"] = self.__check_meals(data.get("number_of_meals"))
            
        return

    # ---------- the same limits as the step-by-step questions ----------

    def __check_budget(self, value: str) -> float | None:
        if value is None:
            return None
        if isinstance(value, bool):
            self.__errors["budget"] = "Budget must be a number."
            return None
        try:
            budget = float(value)
        except (TypeError, ValueError):
            self.__errors["budget"] = "Budget must be a number."
            return None
        if not math.isfinite(budget) or budget < self.MIN_BUDGET:
            self.__errors["budget"] = f"Budget must be at least ${self.MIN_BUDGET:.0f}."
            return None
        return round(budget, 2)

    def __check_meals(self, value):
        if value is None:
            return None
        if isinstance(value, bool) or (isinstance(value, float) and not value.is_integer()):
            self.__errors["number_of_meals"] = "Number of meals must be a whole number."
            return None
        try:
            meals = int(value)
        except Exception:
            self.__errors["number_of_meals"] = "Number of meals must be a whole number."
            return None
        if not self.MIN_MEALS <= meals <= self.MAX_MEALS:
            self.__errors["number_of_meals"] = (
                f"Number of meals must be between {self.MIN_MEALS} and {self.MAX_MEALS}.")
            return None
        return meals
