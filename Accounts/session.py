from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass

# who is using the app right now: the person and the household they're in.
#
# The stores ask here, so they don't need a user passed into every method:
#   - the phone server sets it for each request, from the person's login link
#     (server/app.py), so two people using it at once each see their own household
#   - the desktop app sets the default once, for the person using this computer
#
# Shared by the household: pantry, My Kitchen, recipes they wrote, meal plans and
# price corrections. Personal: diet and allergies, cooking skill and spice, ratings
# and favourites.


@dataclass(frozen=True)
class Who:
    user_id: int = 1
    household_id: int = 1
    members: tuple = (1,)        # everyone in the household, this person included


_fallback = Who()                # before accounts existed, everything was user 1's
_current: ContextVar = ContextVar("affordeat_who", default=None)


def who() -> Who:
    return _current.get() or _fallback


def household_id(given: int | None = None) -> int:
    return who().household_id if given is None else given


def user_id(given: int | None = None) -> int:
    return who().user_id if given is None else given


# the desktop app: the person using this computer, for every thread
def set_default(person: Who) -> None:
    global _fallback
    _fallback = person


# one request or one test: the person acting, only inside the "with" block.
# A thread started inside it doesn't inherit this: use contextvars.copy_context()
@contextmanager
def acting_as(person: Who):
    token = _current.set(person)
    try:
        yield person
    finally:
        _current.reset(token)


def set_current(person: Who | None):
    return _current.set(person)


def reset_current(token) -> None:
    _current.reset(token)


# a table from before households has user_id where household_id is meant now; the
# data was person 1's, and person 1's household is household 1, so the numbers still fit
def rename_user_column(connection, table):
    columns = [row[1] for row in connection.execute(f"PRAGMA table_info({table})")]
    if "user_id" in columns and "household_id" not in columns:
        connection.execute(f"ALTER TABLE {table} RENAME COLUMN user_id TO household_id")
