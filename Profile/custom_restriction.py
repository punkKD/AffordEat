import re


# a restriction the user adds themselves when the app doesn't list it, e.g. an allergy to
# kiwi or a "no beef" diet. Saved in that user's profile only, and applied like an allergy:
# sent to the AI and filtered by AllergyRule
class CustomRestriction:
    KINDS = {"allergy": "Allergy", "diet": "Dietary restriction"}
    MAX_NAME_LENGTH = 40
    MAX_FOODS = 30
    MAX_NOTE_LENGTH = 200
    __WORD = re.compile(r"[a-z][a-z' -]*")

    def __init__(self, name, avoid, kind="allergy", note=""):
        name = " ".join(str(name or "").split())
        if not name:
            raise ValueError("Give the restriction a name, e.g. 'Kiwi allergy' or 'No beef'.")
        if len(name) > self.MAX_NAME_LENGTH:
            raise ValueError(f"Keep the name under {self.MAX_NAME_LENGTH} characters.")
        if kind not in self.KINDS:
            raise ValueError("Choose whether this is an allergy or a dietary restriction.")
        note = " ".join(str(note or "").split())
        if len(note) > self.MAX_NOTE_LENGTH:
            raise ValueError(f"Keep the note under {self.MAX_NOTE_LENGTH} characters.")

        self.__name = name
        self.__kind = kind
        self.__avoid = self.clean_foods(avoid)
        self.__note = note

    @classmethod
    def clean_foods(cls, foods):
        if isinstance(foods, str):
            foods = re.split(r"[,;\n]", foods)
        cleaned = []
        for food in foods or []:
            if not isinstance(food, str):
                raise ValueError("Each food to avoid must be text.")
            food = " ".join(food.strip().lower().split())
            if not food or food in cleaned:
                continue
            if not cls.__WORD.fullmatch(food) or len(food) > cls.MAX_NAME_LENGTH:
                raise ValueError(f"'{food}' is not valid. Use food names only, e.g. 'kiwi'.")
            cleaned.append(food)
        if not cleaned:
            raise ValueError("List at least one food to avoid, separated by commas.")
        if len(cleaned) > cls.MAX_FOODS:
            raise ValueError(f"List at most {cls.MAX_FOODS} foods to avoid.")
        return cleaned

    @property
    def name(self):
        return self.__name

    @property
    def kind(self):
        return self.__kind

    @property
    def kind_label(self):
        return self.KINDS[self.__kind]

    @property
    def avoid(self):
        return list(self.__avoid)

    @property
    def note(self):
        return self.__note

    def to_dict(self):
        return {"name": self.__name, "kind": self.__kind, "avoid": self.avoid, "note": self.__note}

    @classmethod
    def from_dict(cls, data):
        if not isinstance(data, dict):
            raise ValueError("A custom restriction must be an object.")
        return cls(data.get("name"), data.get("avoid"), data.get("kind", "allergy"),
                   data.get("note", ""))

    def __eq__(self, other):
        return isinstance(other, CustomRestriction) and self.to_dict() == other.to_dict()

    def __repr__(self):
        return f"CustomRestriction({self.__name!r}, {self.__avoid!r}, {self.__kind!r})"
