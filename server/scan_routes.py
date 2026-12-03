import base64
import io
import os
import tempfile
from datetime import date

from fastapi import FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from ImageScanner.image_annotator import ImageAnnotator
from Pantry.pantry_item import PantryItem
from Pantry.shelf_life import estimate_expiry

# Scan Items for the phone: the phone sends a photo, the vision AI names the groceries
# in it (one AI call), and the user picks which go into the pantry. The photo is only
# kept while it is being scanned; nothing is saved on the server

MAX_UPLOAD_MB = 20
EXTENSIONS = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}


class ScannedItem(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    quantity: float = Field(1, ge=0.01, le=10000)


class ScannedItems(BaseModel):
    items: list[ScannedItem] = Field(min_length=1, max_length=40)


def add_scan_routes(app: FastAPI, context, locked, pantry_json):
    scanner = context.scanner
    annotator = context.annotator
    pantry = context.pantry_manager

    def scan_file(data, extension):
        handle, path = tempfile.mkstemp(suffix=extension)
        try:
            with os.fdopen(handle, "wb") as file:
                file.write(data)
            detections = scanner.scan(path)
            image = scanner.last_image
        finally:
            os.remove(path)
        picture = None
        if image is not None and detections:
            buffer = io.BytesIO()
            annotator.annotate(image, detections).save(buffer, "JPEG", quality=80)
            picture = "data:image/jpeg;base64," + base64.b64encode(buffer.getvalue()).decode()
        return detections, picture

    @app.get("/api/scan")
    def scan_available():
        return {"available": scanner is not None, "max_mb": MAX_UPLOAD_MB}

    # the photo is the request body (Content-Type image/jpeg, image/png or image/webp).
    # Not under the lock: the AI takes a while and other screens must keep working
    @app.post("/api/scan")
    async def scan(request: Request):
        if scanner is None:
            raise ValueError("Scanning photos needs a vision AI key, e.g. GEMINI_API_KEY in "
                             ".env (see ai_providers.toml).")
        kind = request.headers.get("content-type", "").split(";")[0].strip().lower()
        if kind not in EXTENSIONS:
            raise ValueError("Send a JPEG, PNG or WebP photo.")
        data = await request.body()
        if not data:
            raise ValueError("The photo is empty. Please take it again.")
        if len(data) > MAX_UPLOAD_MB * 1024 * 1024:
            raise ValueError(f"The photo is over {MAX_UPLOAD_MB} MB. Please use a smaller one.")
        detections, picture = await run_in_threadpool(scan_file, data, EXTENSIONS[kind])
        return {
            "items": [{"number": number, "name": detection.name,
                       "count": max(1, len(detection.boxes)), "boxed": bool(detection.boxes),
                       "colour": ImageAnnotator.colour_for(number)}
                      for number, detection in enumerate(detections, start=1)],
            "picture": picture,
        }

    # the items the user kept, each with an estimated expiry date
    @app.post("/api/pantry/scanned")
    @locked
    def add_scanned(body: ScannedItems):
        today = date.today()
        added = []
        for item in body.items:
            name = " ".join(item.name.split()).lower()
            pantry.add_item(PantryItem(name, item.quantity, "", today,
                                       estimate_expiry(name, today)))
            added.append(name)
        return {"added": added, **pantry_json()}
