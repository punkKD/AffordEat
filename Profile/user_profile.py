import re

from Meals.meal_plan_request import MealPlanRequest
from Meals.meal_plan_validator import MealPlanValidator


# the user's saved diet and allergies. Asked once on first use, then applied to every
# meal plan, so they never have to be entered again (see MealPlanService)
class UserProfile:
    MAX_ALLERGIES = 20
    MAX_ALLERGY_LENGTH = 40
    # letters, spaces, hyphens and apostrophes, e.g. "tree nuts", "shellfish", "soy-bean"
    __ALLERGY_PATTERN = re.compile(r"[a-z][a-z' -]*")

    def __init__(self, dietary_requirements=None, allergies=None):
        dietary_requirements = list(dietary_requirements or [])
        MealPlanValidator.validate_dietary_requirements(dietary_requirements)
        # menu order, so the same choices always look the same
        self.__dietary_requirements = [code for code in MealPlanValidator.DIETARY_OPTIONS
                                       if code in dietary_requirements]
        self.__allergies = self.clean_allergies(allergies or [])

    @property
    def dietary_requirements(self):
        return list(self.__dietary_requirements)

    @property
    def allergies(self):
        return list(self.__allergies)

    # checks and tidies a list of allergies: lowercase, no repeats.
    # Raises ValueError with a message the user can act on
    @classmethod
    def clean_allergies(cls, allergies):
        if not isinstance(allergies, (list, tuple)):
            raise ValueError("Allergies must be a list.")
        cleaned = []
        for allergy in allergies:
            if not isinstance(allergy, str):
                raise ValueError("Each allergy must be text.")
            allergy = " ".join(allergy.strip().lower().split())
            if not allergy or allergy in cleaned:
                continue
            if len(allergy) > cls.MAX_ALLERGY_LENGTH:
                raise ValueError(f"'{allergy}' is too long. Use a short name such as 'peanuts'.")
            if not cls.__ALLERGY_PATTERN.fullmatch(allergy):
                raise ValueError(f"'{allergy}' is not valid. Use letters only, such as 'shellfish'.")
            cleaned.append(allergy)
        if len(cleaned) > cls.MAX_ALLERGIES:
            raise ValueError(f"Enter at most {cls.MAX_ALLERGIES} allergies.")
        return cleaned

    # reads typed allergies, e.g. "peanuts, shellfish" or "none"
    @classmethod
    def parse_allergies(cls, text):
        text = (text or "").strip()
        if text.lower() in ("", "none", "no", "nil", "0", "-"):
            return []
        return cls.clean_allergies([part for part in re.split(r"[,;]", text) if part.strip()])

    # the request with this profile's diet and allergies, keeping everything else.
    # The profile is the source of truth, so it replaces what the request had
    def apply_to(self, request):
        return MealPlanRequest(
            request.budget, request.number_of_meals, request.ingredients_at_home,
            self.dietary_requirements,
            pantry_expiry_dates=request.pantry_expiry_dates,
            allergies=self.allergies,
        )

    # a copy with new dietary requirements and the same allergies
    def with_dietary_requirements(self, dietary_requirements):
        return UserProfile(dietary_requirements, self.__allergies)

    def describe_diet(self):
        return ", ".join(MealPlanValidator.DIETARY_OPTIONS[code]
                         for code in self.__dietary_requirements) or "No dietary requirements"

    def describe_allergies(self):
        return ", ".join(self.__allergies) or "No allergies"

    def to_dict(self):
        return {"dietary_requirements": self.dietary_requirements, "allergies": self.allergies}

    @classmethod
    def from_dict(cls, data):
        return cls(data.get("dietary_requirements"), data.get("allergies"))

    def __eq__(self, other):
        return isinstance(other, UserProfile) and self.to_dict() == other.to_dict()

    def __repr__(self):
        return f"UserProfile({self.dietary_requirements!r}, {self.allergies!r})"
