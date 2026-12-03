import sqlite3
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime

from Accounts import session
from Accounts.session import rename_user_column
from Pantry.ingredient_name_matcher import IngredientNameMatcher
from Prices.shared_prices import SharedPrice, Vote, publish

DEFAULT_USER = 1     # before accounts, everything was person 1's

# the supermarket chains offered first; any other name can be typed in
STORES = ["FairPrice", "Sheng Siong", "Giant", "Cold Storage", "Don Don Donki", "Prime"]
CHANNELS = {"in_store": "In store", "online": "Online"}

MAX_PRICE = 500.0    # anything above this for one grocery item is surely a typo


def _now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def ingredient_key(name):
    return IngredientNameMatcher.normalise(name or "")


@dataclass(frozen=True)
class PriceReport:
    ingredient: str
    product: str
    price: float
    store: str
    channel: str              # "in_store" or "online"
    pack_size: str = ""       # e.g. "5 kg"; optional
    on_promotion: bool = False
    reported_at: str = ""

    @property
    def where(self):
        return f"{self.store}, {CHANNELS.get(self.channel, self.channel).lower()}"


# prices the user corrected themselves. The AI's prices are estimates, so the user's
# own price is used first in every plan (apply_to_meals).
#   stores          supermarket chains (a branch and location can be added later)
#   price_reports   every price the user entered: kept, so they can be shared later
#   user_prices     the report each user currently uses for each ingredient
#   price_sharing   people who chose not to share their prices (shared by default)
# Everyone's reports on this server are combined into shared prices
# (Prices/shared_prices.py), used in plans where a household has no price of its own
class PriceStore:
    STORES = "stores"
    REPORTS = "price_reports"
    CURRENT = "user_prices"
    SHARING = "price_sharing"

    def __init__(self, db_name: str):
        self.__db_path = f"{db_name}.db"
        with self.__connect() as connection, connection:
            rename_user_column(connection, self.CURRENT)
            connection.executescript(f"""
                CREATE TABLE IF NOT EXISTS {self.STORES} (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    chain TEXT NOT NULL COLLATE NOCASE,
                    branch TEXT NOT NULL DEFAULT '' COLLATE NOCASE,
                    latitude REAL,
                    longitude REAL,
                    UNIQUE (chain, branch)
                );
                CREATE TABLE IF NOT EXISTS {self.REPORTS} (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL DEFAULT {DEFAULT_USER},
                    ingredient_key TEXT NOT NULL,
                    ingredient TEXT NOT NULL,
                    product TEXT NOT NULL DEFAULT '',
                    pack_size TEXT NOT NULL DEFAULT '',
                    store_id INTEGER NOT NULL REFERENCES {self.STORES}(id),
                    channel TEXT NOT NULL CHECK (channel IN ('in_store', 'online')),
                    price REAL NOT NULL CHECK (price > 0),
                    on_promotion INTEGER NOT NULL DEFAULT 0,
                    reported_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS {self.CURRENT} (
                    household_id INTEGER NOT NULL DEFAULT {DEFAULT_USER},
                    ingredient_key TEXT NOT NULL,
                    report_id INTEGER NOT NULL
                        REFERENCES {self.REPORTS}(id) ON DELETE CASCADE,
                    PRIMARY KEY (household_id, ingredient_key)
                );
                CREATE TABLE IF NOT EXISTS {self.SHARING} (
                    user_id INTEGER PRIMARY KEY,
                    shares INTEGER NOT NULL DEFAULT 1
                );
            """)
            # whose household each report came from (shared prices need 2 households):
            # older reports get the household that uses them, where there is one
            columns = [row[1] for row in connection.execute(f"PRAGMA table_info({self.REPORTS})")]
            if "household_id" not in columns:
                connection.execute(f"ALTER TABLE {self.REPORTS} ADD COLUMN household_id INTEGER")
                connection.execute(
                    f"""UPDATE {self.REPORTS} SET household_id = (
                            SELECT household_id FROM {self.CURRENT} c
                            WHERE c.report_id = {self.REPORTS}.id)""")
            connection.executemany(f"INSERT OR IGNORE INTO {self.STORES} (chain) VALUES (?)",
                                   [(store,) for store in STORES])

    def __connect(self):
        connection = sqlite3.connect(self.__db_path)
        connection.execute("PRAGMA foreign_keys = ON")
        return closing(connection)

    # every chain known so far: the usual ones first, then ones the user typed
    def stores(self) -> list[str]:
        with self.__connect() as connection:
            rows = connection.execute(
                f"SELECT DISTINCT chain FROM {self.STORES} ORDER BY id").fetchall()
        return [row[0] for row in rows]

    # saves a corrected price and makes it the one this user's plans use
    def report(self, ingredient, product, price, store, channel, *, pack_size="",
               on_promotion=False, user_id=None, household_id=None) -> PriceReport:
        user_id = session.user_id(user_id)                 # who sent it
        household_id = session.household_id(household_id)  # whose plans use it
        ingredient = " ".join(str(ingredient or "").split())
        store = " ".join(str(store or "").split())
        key = ingredient_key(ingredient)
        if not key:
            raise ValueError("Which ingredient is this price for?")
        if isinstance(price, bool) or not isinstance(price, (int, float)) \
                or not 0 < price <= MAX_PRICE:
            raise ValueError(f"Enter a price between $0.01 and ${MAX_PRICE:.0f}.")
        if not store:
            raise ValueError("Choose the store you bought it from.")
        if channel not in CHANNELS:
            raise ValueError("Choose in store or online.")
        reported_at = _now()
        with self.__connect() as connection, connection:
            connection.execute(f"INSERT OR IGNORE INTO {self.STORES} (chain) VALUES (?)",
                               (store,))
            store_id = connection.execute(
                f"SELECT id FROM {self.STORES} WHERE chain = ? AND branch = ''",
                (store,)).fetchone()[0]
            report_id = connection.execute(
                f"""INSERT INTO {self.REPORTS} (user_id, household_id, ingredient_key,
                        ingredient, product, pack_size, store_id, channel, price, on_promotion,
                        reported_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (user_id, household_id, key, ingredient, " ".join(str(product or "").split()),
                 " ".join(str(pack_size or "").split()), store_id, channel,
                 round(float(price), 2), int(bool(on_promotion)), reported_at)).lastrowid
            connection.execute(
                f"""INSERT INTO {self.CURRENT} (household_id, ingredient_key, report_id)
                    VALUES (?, ?, ?)
                    ON CONFLICT(household_id, ingredient_key) DO UPDATE
                    SET report_id = excluded.report_id""", (household_id, key, report_id))
        return self.my_price(ingredient, household_id=household_id)

    # the price this user's plans use for an ingredient, or None (the AI's estimate)
    def my_price(self, ingredient, *, household_id=None) -> PriceReport | None:
        return self.my_prices(household_id=household_id).get(ingredient_key(ingredient))

    def my_prices(self, *, household_id=None) -> dict[str, PriceReport]:
        with self.__connect() as connection:
            rows = connection.execute(
                f"""SELECT r.ingredient_key, r.ingredient, r.product, r.price, s.chain,
                           r.channel, r.pack_size, r.on_promotion, r.reported_at
                    FROM {self.CURRENT} c
                    JOIN {self.REPORTS} r ON r.id = c.report_id
                    JOIN {self.STORES} s ON s.id = r.store_id
                    WHERE c.household_id = ?""",
                (session.household_id(household_id),)).fetchall()
        return {row[0]: PriceReport(*row[1:7], bool(row[7]), row[8]) for row in rows}

    # back to the AI's estimate; the report itself is kept in the history
    def reset(self, ingredient, *, household_id=None) -> bool:
        with self.__connect() as connection, connection:
            cursor = connection.execute(
                f"DELETE FROM {self.CURRENT} WHERE household_id = ? AND ingredient_key = ?",
                (session.household_id(household_id), ingredient_key(ingredient)))
        return cursor.rowcount > 0

    # ---------- shared prices (Prices/shared_prices.py) ----------

    # whether this person's prices count towards shared prices (yes unless they said no)
    def sharing(self, *, user_id=None) -> bool:
        with self.__connect() as connection:
            row = connection.execute(f"SELECT shares FROM {self.SHARING} WHERE user_id = ?",
                                     (session.user_id(user_id),)).fetchone()
        return row is None or bool(row[0])

    def set_sharing(self, shares: bool, *, user_id=None) -> None:
        with self.__connect() as connection, connection:
            connection.execute(
                f"""INSERT INTO {self.SHARING} (user_id, shares) VALUES (?, ?)
                    ON CONFLICT(user_id) DO UPDATE SET shares = excluded.shares""",
                (session.user_id(user_id), int(bool(shares))))

    # every published figure: {ingredient key: [SharedPrice, cheapest first]}
    def shared_prices(self, now=None) -> dict[str, list[SharedPrice]]:
        with self.__connect() as connection:
            rows = connection.execute(
                f"""SELECT r.ingredient_key, r.ingredient, r.product, s.chain, r.channel,
                           r.price, r.user_id, r.household_id, r.reported_at, r.on_promotion
                    FROM {self.REPORTS} r
                    JOIN {self.STORES} s ON s.id = r.store_id
                    LEFT JOIN {self.SHARING} p ON p.user_id = r.user_id
                    WHERE COALESCE(p.shares, 1) = 1""").fetchall()
        return publish([Vote(*row[:9], bool(row[9])) for row in rows], now)

    # the shared figures for one ingredient, cheapest first
    def shared_for(self, ingredient, now=None) -> list[SharedPrice]:
        return self.shared_prices(now).get(ingredient_key(ingredient), [])

    # the figure plans use for each ingredient with no price of the household's own:
    # the cheapest shop's
    def shared_in_use(self, *, household_id=None, now=None) -> dict[str, SharedPrice]:
        mine = self.my_prices(household_id=household_id)
        return {key: figures[0] for key, figures in self.shared_prices(now).items()
                if key not in mine}

    # swaps in the household's own product and price for every ingredient they corrected,
    # else the shared price, in the AI's reply (meal dicts), before the budget rules run.
    # Returns how many
    def apply_to_meals(self, meals, *, household_id=None, now=None) -> int:
        prices = dict(self.my_prices(household_id=household_id))
        for key, figure in self.shared_in_use(household_id=household_id, now=now).items():
            prices.setdefault(key, figure)
        if not prices:
            return 0
        changed = 0
        for meal in meals:
            for ingredient in meal.get("ingredients") or []:
                report = prices.get(ingredient_key(ingredient.get("name")))
                if report is None:
                    continue
                ingredient["estimated_price_sgd"] = report.price
                if report.product:
                    ingredient["product"] = report.product
                changed += 1
        return changed
