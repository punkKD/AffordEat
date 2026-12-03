import json
import os
import sqlite3
import threading
import urllib.error
import urllib.parse
import urllib.request
import uuid
from contextlib import closing
from datetime import datetime

from Kitchen.appliance import Appliance
from Kitchen.appliance_store import compact
from Meals.meal import Meal
from Pantry.ingredient_name_matcher import IngredientNameMatcher

# The shared catalogue: one Supabase database that every copy of AffordEat can use
# (Catalogue/supabase.sql sets it up). Nothing personal goes in it:
#   recipes      only ones the AI wrote (the library), without who they were made for
#   appliances   models looked up online
#   prices       this copy's published shared prices (already the middle of 3+ people's)
# and back come other copies' recipes (so "Plan from my recipes" has more to choose from
# without the AI), appliance models (so a model isn't looked up with AI twice) and price
# figures (used after a household's own and this server's shared prices).
#
# Turned on by SUPABASE_URL and SUPABASE_KEY (the publishable key) in .env. Each copy
# is a random id, not a person. When Supabase can't be reached, everything carries on
# without it.

USER_AGENT = "AffordEat/1.0 (personal meal planner)"
TIMEOUT_SECONDS = 15
BATCH = 100
SYNC_EVERY_SECONDS = 6 * 3600


class CatalogueError(RuntimeError):
    """Supabase couldn't be reached or refused the request."""


def _now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def name_key(name):
    return IngredientNameMatcher.clean(str(name or ""))[:80]


def appliance_key(appliance):
    return "|".join([appliance.kind, compact(appliance.brand), compact(appliance.model)]).lower()


# a library recipe as it goes into the catalogue: who it was made for is left out
def shareable_recipe(meal) -> dict:
    data = meal.to_dict()
    for ingredient in data.get("ingredients") or []:
        if isinstance(ingredient, dict):
            ingredient["already_at_home"] = False       # this household's pantry
    for dish in data.get("dishes") or []:
        if isinstance(dish, dict):
            dish.pop("not_for", None)                   # names of people who skip it
    data.pop("notes", None)
    return data


# talks to Supabase's REST API (PostgREST) with urllib: no extra package needed
class SupabaseClient:
    def __init__(self, url, key, opener=None):
        self.url = url.rstrip("/")
        self.__key = key
        self.__open = opener or urllib.request.urlopen

    def __headers(self):
        headers = {"apikey": self.__key, "User-Agent": USER_AGENT,
                   "Content-Type": "application/json", "Accept": "application/json"}
        if not self.__key.startswith("sb_"):            # an older anon key is a JWT
            headers["Authorization"] = f"Bearer {self.__key}"
        return headers

    def __request(self, method, path, body=None):
        data = None if body is None else json.dumps(body).encode("utf-8")
        request = urllib.request.Request(f"{self.url}/rest/v1/{path}", data=data,
                                         headers=self.__headers(), method=method)
        try:
            with self.__open(request, timeout=TIMEOUT_SECONDS) as response:
                text = response.read().decode("utf-8")
        except urllib.error.HTTPError as error:
            detail = ""
            try:
                detail = json.loads(error.read().decode("utf-8")).get("message", "")
            except (ValueError, AttributeError, OSError):
                pass
            if error.code in (401, 403) and "permission denied" in detail:
                raise CatalogueError("Supabase said: " + detail + ". Run the latest "
                                     "Catalogue/supabase.sql in Supabase's SQL editor.")                     from None
            if error.code in (401, 403):
                raise CatalogueError("Supabase refused the key. Check SUPABASE_KEY in .env "
                                     "(the publishable key) and that supabase.sql was run.") \
                    from None
            if error.code == 404:
                raise CatalogueError("The catalogue tables aren't there yet: run "
                                     "Catalogue/supabase.sql in Supabase's SQL editor.") from None
            raise CatalogueError(f"Supabase answered {error.code}"
                                 + (f": {detail}" if detail else ".")) from None
        except (urllib.error.URLError, OSError, TimeoutError) as error:
            reason = getattr(error, "reason", error)
            raise CatalogueError(f"Couldn't reach Supabase ({reason}). If the project was "
                                 "paused, restore it in the Supabase dashboard.") from None
        try:
            return json.loads(text) if text.strip() else None
        except ValueError:
            raise CatalogueError("Supabase gave an unreadable answer.") from None

    def select(self, table, **filters):
        query = urllib.parse.urlencode(filters, safe="*,.():")
        return self.__request("GET", f"{table}?{query}") or []

    def call(self, function, **arguments):
        return self.__request("POST", f"rpc/{function}", arguments)


# what this copy has sent and when it last looked, kept in its own database
class CatalogueState:
    SENT = "catalogue_sent"
    SETTINGS = "catalogue_settings"

    def __init__(self, db_name):
        self.__path = f"{db_name}.db"
        with closing(sqlite3.connect(self.__path)) as connection, connection:
            connection.executescript(f"""
                CREATE TABLE IF NOT EXISTS {self.SENT} (
                    kind TEXT NOT NULL,
                    key TEXT NOT NULL,
                    PRIMARY KEY (kind, key)
                );
                CREATE TABLE IF NOT EXISTS {self.SETTINGS} (
                    name TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
            """)

    def get(self, name, default=None):
        with closing(sqlite3.connect(self.__path)) as connection:
            row = connection.execute(f"SELECT value FROM {self.SETTINGS} WHERE name = ?",
                                     (name,)).fetchone()
        return row[0] if row else default

    def set(self, name, value):
        with closing(sqlite3.connect(self.__path)) as connection, connection:
            connection.execute(f"""INSERT INTO {self.SETTINGS} (name, value) VALUES (?, ?)
                                   ON CONFLICT(name) DO UPDATE SET value = excluded.value""",
                               (name, str(value)))

    # a random id for this copy of AffordEat (not a person), made the first time
    def install_id(self):
        found = self.get("install_id")
        if not found:
            found = str(uuid.uuid4())
            self.set("install_id", found)
        return found

    def sent(self, kind) -> set:
        with closing(sqlite3.connect(self.__path)) as connection:
            return {row[0] for row in connection.execute(
                f"SELECT key FROM {self.SENT} WHERE kind = ?", (kind,))}

    def mark_sent(self, kind, keys):
        with closing(sqlite3.connect(self.__path)) as connection, connection:
            connection.executemany(f"INSERT OR IGNORE INTO {self.SENT} (kind, key) VALUES (?, ?)",
                                   [(kind, key) for key in keys])


class CatalogueSync:
    def __init__(self, client, state, recipe_store, appliance_store, price_store):
        self.__client = client
        self.__state = state
        self.__recipes = recipe_store
        self.__appliances = appliance_store
        self.__prices = price_store
        self.__lock = threading.Lock()
        self.__thread = None

    @classmethod
    def from_env(cls, db_name, recipe_store, appliance_store, price_store, env=None):
        env = os.environ if env is None else env
        url, key = (env.get("SUPABASE_URL") or "").strip(), (env.get("SUPABASE_KEY") or "").strip()
        if not url or not key:
            return None
        return cls(SupabaseClient(url, key), CatalogueState(db_name), recipe_store,
                   appliance_store, price_store)

    @property
    def address(self):
        return self.__client.url

    # what the last sync did, for the Household page
    def status(self) -> dict:
        return {"address": self.address, "last_sync": self.__state.get("last_sync"),
                "last_error": self.__state.get("last_error") or None,
                "summary": self.__state.get("last_summary") or "",
                "sent": {kind: len(self.__state.sent(kind))
                         for kind in ("recipe", "appliance")}}

    # ---------- the whole sync: send what's new, fetch what's new ----------

    def sync(self) -> dict:
        with self.__lock:
            try:
                done = {"recipes_sent": self.__send_recipes(),
                        "appliances_sent": self.__send_appliances(),
                        "prices_sent": self.__send_prices(),
                        "recipes_added": self.__fetch_recipes(),
                        "appliances_added": self.fetch_appliances(),
                        "prices_fetched": self.__fetch_prices()}
            except CatalogueError as error:
                self.__state.set("last_error", str(error))
                raise
            summary = (f"Sent {done['recipes_sent']} recipes, {done['appliances_sent']} "
                       f"appliances, {done['prices_sent']} prices; got {done['recipes_added']} "
                       f"new recipes, {done['appliances_added']} appliances and "
                       f"{done['prices_fetched']} prices.")
            self.__state.set("last_sync", _now())
            self.__state.set("last_error", "")
            self.__state.set("last_summary", summary)
            return {**done, "summary": summary}

    # a sync now, then every few hours, in the background (the server; the desktop
    # just syncs once when it opens). Problems are kept for the status, never raised
    def start(self, every=SYNC_EVERY_SECONDS, once=False):
        if self.__thread is not None:
            return

        def run():
            stop = threading.Event()
            while True:
                try:
                    self.sync()
                except (CatalogueError, sqlite3.Error) as error:
                    print(f"AffordEat catalogue: {error}", flush=True)
                if once or stop.wait(every):
                    return

        self.__thread = threading.Thread(target=run, name="catalogue-sync", daemon=True)
        self.__thread.start()

    # ---------- recipes ----------

    def __send_recipes(self):
        sent = self.__state.sent("recipe")
        new = [meal for meal in self.__recipes.ai_library() if name_key(meal.name) not in sent]
        for start in range(0, len(new), BATCH):
            batch = new[start:start + BATCH]
            self.__client.call("add_recipes", p_install=self.__state.install_id(), p_recipes=[
                {"name_key": name_key(meal.name), "name": meal.name[:80],
                 "recipe": shareable_recipe(meal)} for meal in batch])
            self.__state.mark_sent("recipe", [name_key(meal.name) for meal in batch])
        return len(new)

    def __fetch_recipes(self):
        since = self.__state.get("recipes_since", "1970-01-01T00:00:00+00:00")
        added = 0
        while True:
            rows = self.__client.select("catalogue_recipes", select="name_key,name,recipe,added_at",
                                        added_at=f"gt.{since}", order="added_at.asc",
                                        limit=str(BATCH))
            meals = []
            for row in rows:
                try:
                    meal = Meal.from_dict(row["recipe"])
                except (TypeError, ValueError, KeyError):
                    continue                  # one damaged recipe doesn't stop the rest
                if meal.has_recipe:
                    meals.append(meal)
            added += self.__recipes.add_to_library(meals)
            self.__state.mark_sent("recipe", [row.get("name_key") for row in rows
                                              if row.get("name_key")])
            if rows:
                since = rows[-1]["added_at"]
                self.__state.set("recipes_since", since)
            if len(rows) < BATCH:
                return added

    # ---------- appliances ----------

    def __send_appliances(self):
        sent = self.__state.sent("appliance")
        new = [appliance for appliance in self.__appliances.looked_up_models()
               if appliance.model and appliance_key(appliance) not in sent]
        for start in range(0, len(new), BATCH):
            batch = new[start:start + BATCH]
            self.__client.call("add_appliances", p_install=self.__state.install_id(),
                               p_appliances=[{**self.__appliance_json(a),
                                              "lookup_key": appliance_key(a)} for a in batch])
            self.__state.mark_sent("appliance", [appliance_key(a) for a in batch])
        return len(new)

    @staticmethod
    def __appliance_json(appliance):
        data = appliance.to_dict()
        return {key: data[key] for key in ("kind", "brand", "model", "name", "best_for",
                                           "can_do", "capacity_litres", "power_watts",
                                           "source", "source_urls")}

    # also used by the appliance lookup, before asking the AI
    def fetch_appliances(self):
        since = self.__state.get("appliances_since", "1970-01-01T00:00:00+00:00")
        added = 0
        while True:
            rows = self.__client.select(
                "catalogue_appliances",
                select="lookup_key,kind,brand,model,name,best_for,can_do,capacity_litres,"
                       "power_watts,source,source_urls,added_at",
                added_at=f"gt.{since}", order="added_at.asc", limit=str(BATCH))
            for row in rows:
                try:
                    appliance = Appliance(
                        row["kind"], row.get("brand") or "", row.get("model") or "",
                        row.get("name") or "", list(row.get("best_for") or []),
                        list(row.get("can_do") or []), row.get("capacity_litres"),
                        row.get("power_watts"), row.get("source") or "web",
                        [str(url) for url in row.get("source_urls") or []][:5])
                except (KeyError, TypeError, ValueError):
                    continue
                if self.__appliances.find_model(appliance.brand, appliance.model) is None:
                    self.__appliances.save_model(appliance)
                    added += 1
            self.__state.mark_sent("appliance", [row.get("lookup_key") for row in rows
                                                 if row.get("lookup_key")])
            if rows:
                since = rows[-1]["added_at"]
                self.__state.set("appliances_since", since)
            if len(rows) < BATCH:
                return added

    # straight after the AI found a model: shared now rather than at the next sync
    def share_appliances(self, appliances):
        try:
            with self.__lock:
                found = [a for a in appliances if a.model and a.source in ("web", "ai")]
                if found:
                    self.__client.call(
                        "add_appliances", p_install=self.__state.install_id(),
                        p_appliances=[{**self.__appliance_json(a), "lookup_key": appliance_key(a)}
                                      for a in found])
                    self.__state.mark_sent("appliance", [appliance_key(a) for a in found])
        except CatalogueError:
            pass                              # sent at the next sync instead

    # ---------- prices ----------

    def __send_prices(self):
        rows = []
        for key, found in self.__prices.shared_prices().items():
            for figure in found:
                rows.append({"ingredient_key": key, "ingredient": figure.ingredient[:60],
                             "product": figure.product[:80], "store": figure.store[:40],
                             "channel": figure.channel, "price": figure.price,
                             "people": figure.people})
        self.__client.call("set_prices", p_install=self.__state.install_id(), p_prices=rows)
        return len(rows)

    def __fetch_prices(self):
        rows = self.__client.call("price_figures") or []
        self.__prices.set_catalogue_prices(rows)
        return len(rows)
