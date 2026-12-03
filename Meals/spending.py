import math
from dataclasses import dataclass, field

# What the user actually paid for a plan's shopping, next to what it was estimated to
# cost. Two ways to say it, both optional:
#   receipt_total  the total on the receipt(s), compared with the whole plan's estimate
#   paid           what each item cost ({shopping-list name: amount}), compared only
#                  with the estimate for those same items, so a half-done shop is fair
# Saved with the plan (Data/DataManager.py, the "spending" column). Typed, or filled in
# from a scanned receipt (Prices/receipts.py, MealPlanService.add_receipt).

MAX_AMOUNT = 10_000


def _amount(value, what="an amount") -> float:
    try:
        amount = round(float(value), 2)
    except (TypeError, ValueError):
        raise ValueError(f"Type {what} in dollars, e.g. 4.50.") from None
    if not math.isfinite(amount) or amount <= 0 or amount > MAX_AMOUNT:
        raise ValueError(f"Type {what} between $0.01 and ${MAX_AMOUNT:,}.")
    return amount


@dataclass(frozen=True)
class Spending:
    paid: dict = field(default_factory=dict)      # item name -> amount paid
    receipt_total: float | None = None

    @property
    def empty(self):
        return not self.paid and self.receipt_total is None

    # checked and cleaned; only items on the shopping list (names) are kept
    @classmethod
    def clean(cls, paid=None, receipt_total=None, names=None):
        names = None if names is None else set(names)
        cleaned = {}
        for name, amount in (paid or {}).items():
            if amount in (None, ""):
                continue                              # left blank: not entered
            if names is not None and name not in names:
                raise ValueError(f"{name} is not on the shopping list.")
            cleaned[name] = _amount(amount, f"what {name} cost")
        total = None if receipt_total in (None, "") else _amount(receipt_total,
                                                                 "the receipt total")
        return cls(cleaned, total)

    def to_json(self):
        return {"paid": dict(self.paid), "receipt_total": self.receipt_total}

    @classmethod
    def from_json(cls, data):
        if not isinstance(data, dict):
            return cls()
        try:
            return cls.clean(data.get("paid") or {}, data.get("receipt_total"))
        except (ValueError, AttributeError):
            return cls()

    # the comparison for a plan whose shopping list is items (GroceryItems, or the
    # dictionaries saved with a plan); None when nothing was entered
    def compare(self, items) -> dict | None:
        if self.empty:
            return None
        estimates = {_field(item, "name"): float(_field(item, "estimated_price_sgd") or 0)
                     for item in items}
        if self.receipt_total is not None:
            estimate, actual, basis = sum(estimates.values()), self.receipt_total, "receipt"
        else:
            priced = [name for name in self.paid if name in estimates]
            estimate = sum(estimates[name] for name in priced)
            actual, basis = sum(self.paid[name] for name in priced), "items"
        difference = round(actual - estimate, 2)
        return {
            "basis": basis,                       # "receipt" or "items"
            "estimate": round(estimate, 2),
            "actual": round(actual, 2),
            "difference": difference,             # more than estimated when positive
            "percent": round(difference / estimate * 100) if estimate else None,
            "items_priced": len([n for n in self.paid if n in estimates]),
            "item_count": len(estimates),
            "paid_total": round(sum(self.paid.values()), 2),
            "receipt_total": self.receipt_total,
            "text": describe(actual, estimate, basis, len(self.paid), len(estimates)),
        }


def _field(item, name):
    return item.get(name) if isinstance(item, dict) else getattr(item, name, None)


def describe(actual, estimate, basis, priced, count) -> str:
    difference = actual - estimate
    what = ("the whole plan" if basis == "receipt"
            else "all items" if priced == count
            else f"{priced} of {count} items")
    if abs(difference) < 0.005:
        gap = "exactly the estimate"
    else:
        gap = (f"${abs(difference):.2f} {'more' if difference > 0 else 'less'} than estimated"
               + (f" ({difference / estimate * 100:+.0f}%)" if estimate else ""))
    return f"You paid ${actual:.2f} for {what}: {gap}."


# how far off the estimates have been, over plans with something entered:
# comparisons is a list of compare() results (newest first)
def track_record(comparisons) -> dict | None:
    found = [c for c in comparisons if c and c["estimate"] > 0]
    if not found:
        return None
    estimate = sum(c["estimate"] for c in found)
    actual = sum(c["actual"] for c in found)
    percent = round((actual - estimate) / estimate * 100)
    plans = "1 plan" if len(found) == 1 else f"{len(found)} plans"
    text = (f"Across {plans} with what you paid, you spent "
            + ("about the same as estimated." if percent == 0 else
               f"{abs(percent)}% {'more' if percent > 0 else 'less'} than estimated."))
    return {"plans": len(found), "estimate": round(estimate, 2), "actual": round(actual, 2),
            "percent": percent, "text": text}
