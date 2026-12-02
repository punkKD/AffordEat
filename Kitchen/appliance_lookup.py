import json

from AI.ai_manager import _strip_code_fence
from AI.ai_provider_error import AIProviderError
from Kitchen import features as feature_list
from Kitchen.appliance import Appliance

PROMPT = """You help a home cook in Singapore describe one kitchen appliance.
Search the web for this exact model and report what it can do.

Type (as the user chose it): {kind}
Brand: {brand}
Model: {model}

Describe it ONLY with these feature keys:
{feature_keys}

best_for: the features it is designed for and does well, its main functions (usually 1-4).
can_do: other features it can also do, through a secondary mode or less well.
Never list a feature it cannot do. Do not guess: if you cannot find this exact model,
set "found" to false.

Return JSON only, with this structure:
{{"found": true, "name": "brand, model and a short type, e.g. Panasonic NN-CD87 Convection Microwave",
  "kind": one of {kinds},
  "best_for": ["feature_key"], "can_do": ["feature_key"],
  "capacity_litres": 34 or null, "power_watts": 1000 or null,
  "source_urls": ["the web pages you used"]}}
"""


class ApplianceNotFoundError(LookupError):
    """The AI could not find that exact model."""


# finds what an exact appliance model can do. A model is looked up online once, with one
# AI call, and kept in the appliance catalogue; after that it comes from the database
# for free. No model (e.g. just "Oven") needs no lookup at all
class ApplianceLookup:
    def __init__(self, store, ask_ai=None):
        self.__store = store
        self.__ask_ai = ask_ai     # e.g. ProviderChain.get_response; None = no AI set up

    @property
    def available(self):
        return self.__ask_ai is not None

    # returns (appliance, used_ai)
    def lookup(self, kind, brand="", model="") -> tuple[Appliance, bool]:
        brand, model = " ".join(brand.split()), " ".join(model.split())
        if not model:
            return Appliance.generic(kind), False
        cached = self.__store.find_model(brand, model)
        if cached is not None:
            return cached, False
        if self.__ask_ai is None:
            raise RuntimeError("Looking up models needs an AI provider (see ai_providers.toml). "
                               "You can still add it and pick its features yourself.")
        prompt = PROMPT.format(
            kind=feature_list.KINDS.get(kind, kind), brand=brand or "(not given)", model=model,
            feature_keys="\n".join(f"- {key}: {name}"
                                   for key, (name, _) in feature_list.FEATURES.items()),
            kinds=json.dumps(list(feature_list.KINDS)))
        try:
            reply = self.__ask_ai(prompt)
        except AIProviderError as error:
            raise RuntimeError(f"Could not look up the appliance: {error}") from None
        appliance = self.parse(reply, kind, brand, model)
        appliance_id = self.__store.save_model(appliance)   # never looked up again
        return Appliance(**{**appliance.to_dict(), "id": appliance_id}), True

    # turns the AI's reply into an Appliance; anything unknown is dropped
    @staticmethod
    def parse(reply, kind, brand, model) -> Appliance:
        try:
            data = json.loads(_strip_code_fence(reply or ""))
        except json.JSONDecodeError:
            raise RuntimeError("The appliance lookup gave an unreadable answer. "
                               "Please try again.") from None
        if not isinstance(data, dict) or not data.get("found"):
            raise ApplianceNotFoundError(
                f"Couldn't find {brand} {model} online. Check the model number "
                "(it's usually on a sticker at the back or bottom).")
        found_kind = data.get("kind") if data.get("kind") in feature_list.KINDS else kind
        urls = [str(url) for url in data.get("source_urls") or []
                if str(url).startswith(("http://", "https://"))][:5]
        best_for = feature_list.clean(data.get("best_for") or [])
        if not best_for:
            raise ApplianceNotFoundError(f"The lookup didn't say what {brand} {model} does.")
        return Appliance(
            found_kind, brand, model, str(data.get("name") or "").strip()[:80],
            best_for, feature_list.clean(data.get("can_do") or []),
            _positive(data.get("capacity_litres"), float),
            _positive(data.get("power_watts"), int),
            # without a web page to back it up, the answer is the AI's memory
            "web" if urls else "ai", urls)


def _positive(value, kind):
    try:
        number = kind(float(value))
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None
