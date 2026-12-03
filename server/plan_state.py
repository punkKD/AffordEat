import contextvars
import secrets
import sqlite3
import threading
from dataclasses import dataclass, field

from Accounts import session

# what the server remembers between requests about one household's meal plans
# (HouseholdPlans keeps one PlanState per household):
#   current - the saved plan the user is cooking from (survives a restart: it's in the
#             database, see MealPlanService.current_plan)
#   draft   - a new plan not saved yet, which the user can still swap meals in
#   job     - the AI making a plan. That takes a while, longer than a phone browser
#             keeps a request open, so it runs in the background and the phone asks
#             how it's going


class Busy(Exception):
    pass


@dataclass
class HeldPlan:
    plan: object                                  # MealPlan
    bought: dict = field(default_factory=dict)    # item name -> pantry expiry date
    plan_id: int | None = None                    # None while it's a draft
    saved_on: str | None = None


@dataclass
class PlanJob:
    id: str
    status: str = "running"                       # running, done or failed
    message: str = "Asking the AI chef..."
    error: str | None = None

    def to_json(self):
        return {"id": self.id, "status": self.status, "message": self.message,
                "error": self.error}


class PlanState:
    def __init__(self, service, pantry_manager, meal_swapper, lock=None):
        self.lock = lock or threading.RLock()   # one request at a time touches the plans
        self._service = service
        self._pantry = pantry_manager
        self._swapper = meal_swapper
        self.current: HeldPlan | None = None
        self.draft: HeldPlan | None = None
        self.job: PlanJob | None = None
        self.reload()

    def reload(self):
        with self.lock:
            found = self._service.current_plan()
            if found is None:
                self.current = None
            else:
                plan_id, plan, bought, saved_on = found
                self.current = HeldPlan(plan, dict(bought), plan_id, saved_on)

    def held(self, which) -> HeldPlan:
        held = {"current": self.current, "draft": self.draft}.get(which)
        if held is None:
            raise LookupError(f"There is no {which} plan.")
        return held

    # ---------- making a plan ----------

    # runs the AI in a background thread; the result becomes the draft
    def start_job(self, request, run=None) -> PlanJob:
        with self.lock:
            if self.job is not None and self.job.status == "running":
                raise Busy("A meal plan is already being made.")
            job = PlanJob(secrets.token_hex(4))
            self.job = job

        def switched(failed, following):
            job.message = f"{failed} didn't answer, asking {following} instead..."

        def work():
            try:
                plan = self._service.generate_plan(request, persist=False,
                                                   on_switch=switched)
            except Exception as error:     # any failure must reach the phone, not hang
                job.status, job.error = "failed", str(error) or type(error).__name__
                return
            with self.lock:
                self.draft = HeldPlan(plan)
                job.status, job.message = "done", "Your meal plan is ready."

        # the AI runs in another thread: it must still act for this household
        acting = contextvars.copy_context()
        (run or self._run_in_thread)(lambda: acting.run(work))
        return job

    @staticmethod
    def _run_in_thread(work):
        threading.Thread(target=work, name="affordeat-plan", daemon=True).start()

    # no AI: the rules pick from the user's recipes, so this is instant
    def plan_from_recipes(self, request, recipes) -> HeldPlan:
        with self.lock:
            plan = self._service.generate_plan_from_saved(request, recipes, persist=False)
            self.draft = HeldPlan(plan)
            return self.draft

    # ---------- the draft ----------

    def swap(self, meal_index) -> HeldPlan:
        with self.lock:
            draft = self.held("draft")
            if not 0 <= meal_index < len(draft.plan.meals):
                raise ValueError("There is no such meal in the plan.")
            swapped = self._swapper.swap(draft.plan, meal_index)
            if swapped is None:
                raise ValueError("No other meal fits your budget and dietary requirements.")
            draft.plan = swapped
            return draft

    # the draft becomes the current plan; the old current plan is closed as replaced
    def save_draft(self) -> HeldPlan:
        with self.lock:
            draft = self.held("draft")
            plan_id = self._service.save_plan(draft.plan, draft.bought)
            draft.plan_id = plan_id if isinstance(plan_id, int) else None
            draft.saved_on = draft.plan.date_created
            self.current, self.draft = draft, None
            return self.current

    def discard_draft(self):
        with self.lock:
            self.draft = None

    # ---------- the current plan ----------

    # ticked: one pack goes into the pantry; unticked (a mis-tap): it comes out again
    def mark_bought(self, which, name, bought) -> HeldPlan:
        with self.lock:
            held = self.held(which)
            if name not in {item.name for item in held.plan.shopping_list}:
                raise ValueError(f"{name} is not on the shopping list.")
            if bought and name not in held.bought:
                held.bought[name] = self._pantry.add_bought(name)
            elif not bought and name in held.bought:
                self._pantry.remove_bought(name, held.bought.pop(name))
            if held.plan_id is not None:
                try:        # so the ticks are still there after a restart
                    self._service.remember_bought(held.plan_id, held.bought)
                except sqlite3.Error:
                    pass
            return held

    # after the user corrects a price: the open plans use it straight away
    def reprice(self):
        with self.lock:
            for held in (self.draft, self.current):
                if held is not None:
                    held.plan = self._service.reprice(held.plan)

    # a past plan becomes the current plan again, as a fresh copy (see
    # MealPlanService.reuse_plan); a draft being looked at is kept
    def reuse(self, plan_id) -> HeldPlan:
        with self.lock:
            self._service.reuse_plan(plan_id)
            self.reload()
            return self.current

    def finish_current(self):
        with self.lock:
            held = self.held("current")
            if held.plan_id is not None:
                self._service.finish_plan(held.plan_id)
            self.current = None


# each household's PlanState, made the first time it's needed. Used like one PlanState:
# it passes everything on to the acting household's (Accounts/session.py). They share
# one lock, because the stores keep lists in memory
class HouseholdPlans:
    def __init__(self, service, pantry_manager, meal_swapper):
        self.lock = threading.RLock()
        self._parts = (service, pantry_manager, meal_swapper)
        self._states = {}

    def mine(self) -> PlanState:
        household = session.household_id()
        with self.lock:
            if household not in self._states:
                self._states[household] = PlanState(*self._parts, lock=self.lock)
            return self._states[household]

    # after a price that may change a shared price (Prices/shared_prices.py): every
    # household's open plans, not just the one whose person entered it
    def reprice_everyone(self):
        me = session.who()
        with self.lock:
            for household, plans in list(self._states.items()):
                with session.acting_as(session.Who(me.user_id, household, ())):
                    plans.reprice()

    def __getattr__(self, name):
        return getattr(self.mine(), name)

    def __setattr__(self, name, value):
        if name in ("lock", "_parts", "_states"):
            object.__setattr__(self, name, value)
        else:
            setattr(self.mine(), name, value)
