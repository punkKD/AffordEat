import re

from Meals.meal_plan_request import MealPlanRequest
from Meals.meal_plan_validator import MealPlanValidator
from Profile import allergen_catalog
from Profile.cooking_preferences import CookingPreferences
from Profile.custom_restriction import CustomRestriction


# the user's saved diet, allergies, custom restrictions and cooking preferences. Asked once on first use, then
# applied to every meal plan, so they never have to be entered again (see MealPlanService)
class UserProfile:
    MAX_ALLERGIES = 20
    MAX_ALLERGY_LENGTH = 40
    MAX_CUSTOM_RESTRICTIONS = 20
    # letters, spaces, hyphens, apostrophes and underscores (catalogue keys such as
    # "tree_nuts"), e.g. "shellfish", "soy-bean"
    __ALLERGY_PATTERN = re.compile(r"[a-z][a-z'_ -]*")

    def __init__(self, dietary_requirements=None, allergies=None, custom_restrictions=None,
                 cooking=None):
        dietary_requirements = list(dietary_requirements or [])
        MealPlanValidator.validate_dietary_requirements(dietary_requirements)
        # menu order, so the same choices always look the same
        self.__dietary_requirements = [code for code in MealPlanValidator.DIETARY_OPTIONS
                                       if code in dietary_requirements]
        self.__allergies = self.clean_allergies(allergies or [])

        restrictions = [restriction if isinstance(restriction, CustomRestriction)
                        else CustomRestriction.from_dict(restriction)
                        for restriction in custom_restrictions or []]
        if len(restrictions) > self.MAX_CUSTOM_RESTRICTIONS:
            raise ValueError(f"Add at most {self.MAX_CUSTOM_RESTRICTIONS} custom restrictions.")
        names = [restriction.name.lower() for restriction in restrictions]
        if len(names) != len(set(names)):
            raise ValueError("Each custom restriction needs a different name.")
        self.__custom_restrictions = restrictions
        self.__cooking = (cooking if isinstance(cooking, CookingPreferences)
                          else CookingPreferences.from_dict(cooking))

    @property
    def dietary_requirements(self):
        return list(self.__dietary_requirements)

    @property
    def allergies(self):
        return list(self.__allergies)

    @property
    def custom_restrictions(self):
        return list(self.__custom_restrictions)

    @property
    def cooking(self):
        return self.__cooking

    # checks and tidies a list of allergies: lowercase, no repeats, and a known allergy is
    # saved under its catalogue key ("prawns" -> "crustaceans"), so it is shown and
    # filtered the same way however it was typed.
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
            if not allergy:
                continue
            if len(allergy) > cls.MAX_ALLERGY_LENGTH:
                raise ValueError(f"'{allergy}' is too long. Use a short name such as 'peanuts'.")
            if not cls.__ALLERGY_PATTERN.fullmatch(allergy):
                raise ValueError(f"'{allergy}' is not valid. Use letters only, such as 'shellfish'.")
            entries = allergen_catalog.resolve(allergy)
            if len(entries) == 1:
                allergy = entries[0].key
            if allergy not in cleaned:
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

    # the name shown for a saved allergy, e.g. "crustaceans" -> "Crustaceans (shellfish)"
    @staticmethod
    def allergy_label(allergy):
        entries = allergen_catalog.resolve(allergy)
        if len(entries) == 1:
            return entries[0].name
        if entries:
            return f"{allergy.capitalize()} ({', '.join(entry.name for entry in entries)})"
        return allergy.capitalize()

    # the request with this profile's diet, allergies and custom restrictions, keeping
    # everything else. The profile is the source of truth, so it replaces what the request had
    def apply_to(self, request):
        return MealPlanRequest(
            request.budget, request.number_of_meals, request.ingredients_at_home,
            self.dietary_requirements,
            pantry_expiry_dates=request.pantry_expiry_dates,
            allergies=self.allergies,
            custom_restrictions=self.custom_restrictions,
            cooking_preferences=self.__cooking,
            budget_mode=request.budget_mode,
            recipe_ratings=request.recipe_ratings,
        )

    # copies with one part changed and the rest kept
    def with_dietary_requirements(self, dietary_requirements):
        return UserProfile(dietary_requirements, self.__allergies, self.__custom_restrictions,
                           self.__cooking)

    def with_allergies(self, allergies):
        return UserProfile(self.__dietary_requirements, allergies, self.__custom_restrictions,
                           self.__cooking)

    def with_custom_restrictions(self, custom_restrictions):
        return UserProfile(self.__dietary_requirements, self.__allergies, custom_restrictions,
                           self.__cooking)

    def with_cooking(self, cooking):
        return UserProfile(self.__dietary_requirements, self.__allergies,
                           self.__custom_restrictions, cooking)

    def describe_diet(self):
        return ", ".join(MealPlanValidator.DIETARY_OPTIONS[code]
                         for code in self.__dietary_requirements) or "No dietary requirements"

    def describe_allergies(self):
        return ", ".join(self.allergy_label(allergy) for allergy in self.__allergies) \
            or "No allergies"

    def describe_custom_restrictions(self):
        return ", ".join(restriction.name for restriction in self.__custom_restrictions) \
            or "None"

    def to_dict(self):
        return {"dietary_requirements": self.dietary_requirements,
                "allergies": self.allergies,
                "custom_restrictions": [r.to_dict() for r in self.__custom_restrictions],
                "cooking": self.__cooking.to_dict()}

    @classmethod
    def from_dict(cls, data):
        return cls(data.get("dietary_requirements"), data.get("allergies"),
                   data.get("custom_restrictions"), data.get("cooking"))

    def __eq__(self, other):
        return isinstance(other, UserProfile) and self.to_dict() == other.to_dict()

    def __repr__(self):
        return (f"UserProfile({self.dietary_requirements!r}, {self.allergies!r}, "
                f"{self.__custom_restrictions!r}, {self.__cooking!r})")
