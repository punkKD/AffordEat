from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta
from statistics import median

# Shared prices: what people on this server (every household) paid, combined into one
# figure that plans can trust. A figure is only published when enough people agree, so
# one typo, one odd shop or one household can't move it:
#   - one vote per person: their latest price for the item at that shop (in store or
#     online), from the last DAYS days. Promotions are left out (they don't last)
#   - the middle (median) of those votes; votes more than BAND (15%) away from it are
#     ignored as outliers
#   - at least MIN_PEOPLE people must agree, from at least MIN_HOUSEHOLDS households
# The figure is the middle of the votes that agree, shown with their range and how many
# people they came from; never who reported what. People can stop sharing their prices
# (PriceStore.set_sharing). A household's own price always comes first in its plans.

DAYS = 60
BAND = 0.15
MIN_PEOPLE = 3
MIN_HOUSEHOLDS = 2


@dataclass(frozen=True)
class Vote:
    ingredient_key: str
    ingredient: str
    product: str
    store: str
    channel: str
    price: float
    person: int
    household: int | None       # None for reports from before households were recorded
    reported_at: str
    on_promotion: bool = False


@dataclass(frozen=True)
class SharedPrice:
    ingredient: str
    product: str
    store: str
    channel: str
    price: float                # the middle of the votes that agree
    low: float
    high: float
    people: int
    households: int
    latest: str                 # when the newest of them was reported
    origin: str = "here"        # "here" (this server) or "catalogue" (other copies too)

    @property
    def where(self):
        return f"{self.store}, {'online' if self.channel == 'online' else 'in store'}"

    @property
    def label(self):
        return "Catalogue price" if self.origin == "catalogue" else "Shared price"

    def to_json(self):
        return {"ingredient": self.ingredient, "product": self.product, "store": self.store,
                "channel": self.channel, "where": self.where, "price": self.price,
                "low": self.low, "high": self.high, "people": self.people,
                "latest": self.latest, "origin": self.origin, "label": self.label,
                "text": ("In the shared catalogue, " if self.origin == "catalogue" else "")
                        + f"{self.people} people paid ${self.low:.2f}"
                        + (f" to ${self.high:.2f}" if self.high > self.low else "")
                        + f" at {self.where}"}


def _when(text):
    try:
        moment = datetime.fromisoformat(str(text))
    except ValueError:
        return None
    return moment if moment.tzinfo else moment.astimezone()


# every figure that can be published: {ingredient key: [SharedPrice, cheapest first]}
def publish(votes, now=None) -> dict[str, list[SharedPrice]]:
    now = now or datetime.now().astimezone()
    since = now - timedelta(days=DAYS)
    latest = {}
    for vote in votes:
        when = _when(vote.reported_at)
        if vote.on_promotion or when is None or when < since or when > now + timedelta(days=1):
            continue
        key = (vote.ingredient_key, vote.store.lower(), vote.channel, vote.person)
        if key not in latest or when > latest[key][0]:
            latest[key] = (when, vote)
    groups = {}
    for (ingredient_key, store, channel, _person), (_when_, vote) in latest.items():
        groups.setdefault((ingredient_key, store, channel), []).append(vote)

    published = {}
    for (ingredient_key, _store, _channel), group in groups.items():
        if len(group) < MIN_PEOPLE:
            continue
        middle = median(vote.price for vote in group)
        agree = [vote for vote in group if abs(vote.price - middle) <= middle * BAND]
        households = {vote.household if vote.household is not None else f"person {vote.person}"
                      for vote in agree}
        if len(agree) < MIN_PEOPLE or len(households) < MIN_HOUSEHOLDS:
            continue
        prices = [vote.price for vote in agree]
        products = Counter(vote.product for vote in agree if vote.product)
        names = Counter(vote.ingredient for vote in agree)
        published.setdefault(ingredient_key, []).append(SharedPrice(
            ingredient=names.most_common(1)[0][0],
            product=products.most_common(1)[0][0] if products else "",
            store=agree[0].store, channel=agree[0].channel,
            price=round(median(prices), 2), low=round(min(prices), 2),
            high=round(max(prices), 2), people=len(agree), households=len(households),
            latest=max(vote.reported_at for vote in agree)))
    for figures in published.values():
        figures.sort(key=lambda figure: (figure.price, -figure.people))
    return published
