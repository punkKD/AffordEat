import json
import sqlite3

from AI.ai_manager import _strip_code_fence
from AI.ai_provider_error import AIProviderError
from Kitchen import features as feature_list
from Kitchen.appliance import Appliance

MAX_MATCHES = 5

PROMPT = """You help a home cook in Singapore identify a kitchen appliance.
Search the web for this model number and report what each matching appliance can do.

Type (as the user chose it): {kind}
Brand: {brand}
Model (as typed, may be partial): {model}

If the model number belongs to exactly one appliance, return just that one. If it is
partial or shared (e.g. a series with regional or colour variants that differ in
features), return each different matching appliance, at most {max_matches}.

Describe each appliance ONLY with these feature keys:
{feature_keys}

best_for: the features it is designed for and does well, its main functions (usually 1-4).
can_do: other features it can also do, through a secondary mode or less well.
Never list a feature it cannot do. Do not guess: if you cannot find the model, return
"matches": [].

Return JSON only, with this structure:
{{"matches": [{{"brand": "Panasonic", "model": "the full model number, e.g. NN-CD87",
  "name": "brand, model and a short type, e.g. Panasonic NN-CD87 Convection Microwave",
  "kind": one of {kinds},
  "best_for": ["feature_key"], "can_do": ["feature_key"],
  "capacity_litres": 34 or null, "power_watts": 1000 or null,
  "source_urls": ["the web pages you used"]}}]}}
"""


class ApplianceNotFoundError(LookupError):
    """The AI could not find that model."""


# finds what an appliance model can do. Every model the AI finds is saved in the
# appliance catalogue straight away, so searching it again is free; it only joins the
# user's kitchen when they choose it (ApplianceStore.add). No model (e.g. just "Oven")
# needs no lookup at all
class ApplianceLookup:
    # catalogue: the shared catalogue (Catalogue/cloud_catalogue.py), checked before the AI
    # and told about every model the AI finds; None when it isn't set up
    def __init__(self, store, ask_ai=None, catalogue=None):
        self.__store = store
        self.__ask_ai = ask_ai     # e.g. ProviderChain.get_response; None = no AI set up
        self.__catalogue = catalogue

    @property
    def available(self):
        return self.__ask_ai is not None

    # returns (appliances, used_ai). Saved models are offered first for free;
    # online=True searches the web anyway (e.g. "not in this list")
    def lookup(self, kind, brand="", model="", *, online=False) -> tuple[list[Appliance], bool]:
        brand, model = " ".join(brand.split()), " ".join(model.split())
        if not model:
            return [Appliance.generic(kind)], False
        if not online:
            cached = self.__store.find_models(brand, model)
            if not cached and self.__catalogue is not None:
                try:            # someone else may have looked it up already: no AI call
                    if self.__catalogue.fetch_appliances():
                        cached = self.__store.find_models(brand, model)
                except (RuntimeError, sqlite3.Error):   # a bonus: the AI still works
                    pass
            if cached:
                return cached, False
        if self.__ask_ai is None:
            raise RuntimeError("Looking up models needs an AI provider (see ai_providers.toml). "
                               "You can still add it and pick its features yourself.")
        prompt = PROMPT.format(
            kind=feature_list.KINDS.get(kind, kind), brand=brand or "(not given)", model=model,
            max_matches=MAX_MATCHES,
            feature_keys="\n".join(f"- {key}: {name}"
                                   for key, (name, _) in feature_list.FEATURES.items()),
            kinds=json.dumps(list(feature_list.KINDS)))
        try:
            reply = self.__ask_ai(prompt)
        except AIProviderError as error:
            raise RuntimeError(f"Could not look up the appliance: {error}") from None
        found = []
        for appliance in self.parse(reply, kind, brand, model):
            appliance_id = self.__store.save_model(appliance)   # never looked up again
            found.append(Appliance(**{**appliance.to_dict(), "id": appliance_id}))
        if self.__catalogue is not None:
            self.__catalogue.share_appliances(found)
        return found, True

    # turns the AI's reply into Appliances; anything unknown is dropped. Also reads the
    # older single-appliance answer ({"found": true, ...})
    @staticmethod
    def parse(reply, kind, brand, model) -> list[Appliance]:
        try:
            data = json.loads(_strip_code_fence(reply or ""))
        except json.JSONDecodeError:
            raise RuntimeError("The appliance lookup gave an unreadable answer. "
                               "Please try again.") from None
        if isinstance(data, dict) and "matches" in data:
            entries = data.get("matches") or []
        elif isinstance(data, dict) and data.get("found"):
            entries = [data]
        else:
            entries = []
        found, seen = [], set()
        for entry in entries if isinstance(entries, list) else []:
            appliance = _appliance(entry, kind, brand, model)
            if appliance is not None and (appliance.brand.lower(), appliance.model.lower()) not in seen:
                seen.add((appliance.brand.lower(), appliance.model.lower()))
                found.append(appliance)
        if not found:
            raise ApplianceNotFoundError(
                f"Couldn't find {brand} {model} online. Check the model number "
                "(it's usually on a sticker at the back or bottom).")
        return found[:MAX_MATCHES]


def _appliance(entry, kind, brand, model):
    if not isinstance(entry, dict):
        return None
    best_for = feature_list.clean(entry.get("best_for") or [])
    if not best_for:
        return None          # it didn't say what the appliance does
    found_kind = entry.get("kind") if entry.get("kind") in feature_list.KINDS else kind
    urls = [str(url) for url in entry.get("source_urls") or []
            if str(url).startswith(("http://", "https://"))][:5]
    return Appliance(
        found_kind,
        str(entry.get("brand") or brand).strip()[:40],
        str(entry.get("model") or model).strip()[:40],
        str(entry.get("name") or "").strip()[:80],
        best_for, feature_list.clean(entry.get("can_do") or []),
        _positive(entry.get("capacity_litres"), float),
        _positive(entry.get("power_watts"), int),
        # without a web page to back it up, the answer is the AI's memory
        "web" if urls else "ai", urls)


def _positive(value, kind):
    try:
        number = kind(float(value))
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None
