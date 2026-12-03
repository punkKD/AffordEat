from fastapi import FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from AI.ai_provider_error import AIProviderError
from Prices.receipts import MAX_LINES, MAX_PHOTOS, ChosenLine, apply_receipt

# Receipt scanning for the phone (Prices/receipts.py): the phone joins the photos of one
# receipt into a single picture, the vision AI reads it (1 AI call), the user checks the
# lines, then the ticked ones become their prices, go into the pantry and count towards
# what they paid for the current plan. The photo isn't kept

KINDS = ("image/jpeg", "image/png", "image/webp")
MAX_UPLOAD_MB = 20


class ReceiptLineBody(BaseModel):
    text: str = Field("", max_length=120)
    name: str = Field("", max_length=60)
    quantity: float = Field(1, ge=1, le=99)
    price: float
    item: str | None = None          # the shopping-list item it's for
    use_price: bool = False
    pantry: bool = False


class ReceiptBody(BaseModel):
    store: str = Field("", max_length=40)
    total: float | None = None
    for_plan: bool = False           # counts towards what was paid for the current plan
    mode: str = "add"                # "add" (another receipt) or "replace" (the same again)
    lines: list[ReceiptLineBody] = Field(min_length=1, max_length=MAX_LINES)


def add_receipt_routes(app: FastAPI, context, locked, state, held_json):
    reader = context.receipt_reader
    service = context.meal_plan_service

    # the current plan, as the review screen needs it; None without one
    def plan_info():
        with state.lock:
            held = state.current
            if held is None:
                return None
            shown = held_json(held)
            return {"items": [item.name for item in held.plan.shopping_list],
                    "bought": sorted(held.bought), "saved": held.plan_id is not None,
                    "receipt_total": shown["receipt_total"],
                    "spending": shown["spending"]}

    @app.get("/api/receipt")
    def receipt_available():
        return {"available": reader.available, "max_photos": MAX_PHOTOS,
                "stores": context.price_store.stores()}

    # the photos, joined into one JPEG by the phone: the request body. 1 AI call.
    # Not under the lock: the AI takes a while and other screens must keep working
    @app.post("/api/receipt/read")
    async def read_receipt(request: Request):
        kind = request.headers.get("content-type", "").split(";")[0].strip().lower()
        if kind not in KINDS:
            raise ValueError("Send the receipt as a JPEG, PNG or WebP photo.")
        data = await request.body()
        if not data:
            raise ValueError("The photo is empty. Please take it again.")
        if len(data) > MAX_UPLOAD_MB * 1024 * 1024:
            raise ValueError(f"The photo is over {MAX_UPLOAD_MB} MB. Please use a smaller one.")
        try:
            receipt = await run_in_threadpool(reader.read, [data], True)
        except AIProviderError as error:
            raise RuntimeError(f"The AI couldn't read the receipt: {error}") from None
        plan = plan_info()
        return {**receipt.to_json(plan["items"] if plan else ()), "plan": plan,
                "stores": context.price_store.stores()}

    # the lines the user kept
    @app.post("/api/receipt/apply")
    @locked
    def use_receipt(body: ReceiptBody):
        held = state.current
        items = [item.name for item in held.plan.shopping_list] if held else []
        lines = [ChosenLine.clean(line.model_dump(), items) for line in body.lines]
        done = apply_receipt(
            lines, body.store, prices=context.price_store, pantry=context.pantry_manager,
            tick=(lambda name: state.mark_bought("current", name, True)) if held else None,
            bought=held.bought if held else ())
        if done["prices"]:
            state.reprice()                       # the open plans use them straight away
        counted = False
        if body.for_plan and held is not None and held.plan_id is not None \
                and (done["paid"] or body.total):
            service.add_receipt(held.plan_id, done["paid"], body.total, body.mode)
            counted = True
        return {"prices": done["prices"], "pantry": done["pantry"], "ticked": done["ticked"],
                "counted": counted, "current": held_json(state.current)}
