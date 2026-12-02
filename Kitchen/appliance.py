from dataclasses import dataclass, field, replace

from Kitchen import features as feature_list


# one appliance: what kind it is, the exact model if known, and its ranked features.
# source: "default" (no model given), "web" (looked up online), "ai" (looked up, but the
# AI found no web page to back it up) or "manual" (typed by the user)
@dataclass(frozen=True)
class Appliance:
    kind: str
    brand: str = ""
    model: str = ""
    name: str = ""
    best_for: list = field(default_factory=list)
    can_do: list = field(default_factory=list)
    capacity_litres: float | None = None
    power_watts: int | None = None
    source: str = "default"
    source_urls: list = field(default_factory=list)
    id: int | None = None

    def __post_init__(self):
        if self.kind not in feature_list.KINDS:
            raise ValueError(f"Unknown kind of appliance: {self.kind}")
        best = feature_list.clean(self.best_for)
        # a feature is only listed once, in its best tier
        can = [f for f in feature_list.clean(self.can_do) if f not in best]
        object.__setattr__(self, "best_for", best)
        object.__setattr__(self, "can_do", can)
        object.__setattr__(self, "brand", " ".join(str(self.brand).split()))
        object.__setattr__(self, "model", " ".join(str(self.model).split()))

    # a plain appliance of this kind, with the usual features
    @classmethod
    def generic(cls, kind, name=""):
        best, can = feature_list.DEFAULT_FEATURES.get(kind, ([], []))
        return cls(kind, name=name or feature_list.KINDS[kind], best_for=best, can_do=can)

    @property
    def display_name(self):
        if self.name:
            return self.name
        model = " ".join(part for part in (self.brand, self.model) if part)
        return model or feature_list.KINDS[self.kind]

    @property
    def verified(self):
        return self.source == "web"

    # appliance categories it covers, for the appliance rule
    def categories(self):
        found = feature_list.categories(self.best_for + self.can_do)
        if self.kind not in feature_list.OTHER_KINDS:
            found.add(self.kind)
        return found

    def with_features(self, best_for, can_do):
        return replace(self, best_for=best_for, can_do=can_do)

    # what the AI is told, e.g. "Panasonic NN-CD87 (microwave, 34 L, 1000 W): best for
    # microwave, bake; can also grill, defrost"
    def describe(self):
        details = [feature_list.KINDS[self.kind].lower()]
        if self.capacity_litres:
            details.append(f"{self.capacity_litres:g} L")
        if self.power_watts:
            details.append(f"{self.power_watts} W")
        text = f"{self.display_name} ({', '.join(details)})"
        parts = []
        if self.best_for:
            parts.append("best for " + ", ".join(feature_list.label(f).lower()
                                                  for f in self.best_for))
        if self.can_do:
            parts.append("can also " + ", ".join(feature_list.label(f).lower()
                                                 for f in self.can_do))
        return text + (": " + "; ".join(parts) if parts else "")

    def to_dict(self):
        return {"kind": self.kind, "brand": self.brand, "model": self.model,
                "name": self.name, "best_for": self.best_for, "can_do": self.can_do,
                "capacity_litres": self.capacity_litres, "power_watts": self.power_watts,
                "source": self.source, "source_urls": self.source_urls}
