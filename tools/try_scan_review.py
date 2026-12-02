"""Try the questions that come after a photo scan, without calling Gemini (Kah Ding).

It feeds a hard-coded (or saved) AI answer into the real scanner and pantry code, so you can
test removing items by number, "Did you mean ...?", stacking and invalid answers as often as
you like, offline and in seconds.

Run from the project folder:
    python tools/try_scan_review.py                          # built-in sample answer, no photo
    python tools/try_scan_review.py scans/basket.jpg         # same answer, boxes drawn on your photo
    python tools/try_scan_review.py scans/basket.jpg answer.json   # your own saved AI answer

By default it uses a throwaway database, so your real pantry is not changed.
Add --real-db at the end to use smart_grocer.db instead.
"""
import json
import os
import sys
import tempfile
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from AI.vision_provider import VisionProvider
from Data.DBStorage import DBStorage
from Data.pantry_table import create_pantry_table
from ImageScanner.detected_ingredient import DetectedIngredient
from ImageScanner.image_annotator import ImageAnnotator
from ImageScanner.ingredient_image_scanner import IngredientImageScanner
from Pantry.pantry_io import PantryIO
from Pantry.pantry_item import PantryItem
from Pantry.pantry_manager import PantryManager
from Pantry.shelf_life import estimate_expiry

# what Gemini might send back: labels with boxes [ymin, xmin, ymax, xmax] on a 0-1000 scale.
# Edit freely: add typos ("brocoli"), plurals ("eggs") or a label with no box ("garlic")
SAMPLE_ANSWER = [
    {"label": "eggs", "box_2d": [100, 100, 300, 300]},
    {"label": "eggs", "box_2d": [100, 320, 300, 520]},
    {"label": "brocoli", "box_2d": [400, 100, 700, 400]},
    {"label": "tomatoes", "box_2d": [400, 450, 650, 700]},
    {"label": "garlic"},
]


# pretends to be Gemini: returns the saved answer instead of calling the API
class ReplayVisionProvider(VisionProvider):
    def __init__(self, answer_text):
        super().__init__("replay (no API call)")
        self.__answer_text = answer_text

    def analyse_image(self, image_bytes, mime_type, prompt):
        return self.__answer_text


def main():
    args = [arg for arg in sys.argv[1:] if arg != "--real-db"]
    use_real_db = "--real-db" in sys.argv
    image_path = args[0] if args else None
    answer = Path(args[1]).read_text(encoding="utf-8") if len(args) > 1 else json.dumps(SAMPLE_ANSWER)

    project = Path(__file__).resolve().parents[1]
    if use_real_db:
        db_name = str(project / "smart_grocer")
    else:
        db_name = str(Path(tempfile.mkdtemp()) / "try_scan")
    create_pantry_table(db_name)
    pantry = PantryManager(DBStorage("sqlite", db_name, "pantry_items"), db_name)
    if not use_real_db:
        # a few items already "at home", bought today, so you can see stacking (same food, unit
        # and expiry date) and "Did you mean ...?"
        for name, quantity, unit in (("egg", 6, "pcs"), ("broccoli", 1, "")):
            pantry.add_item(PantryItem(name, quantity, unit, date.today(), estimate_expiry(name)))

    annotated_path = None
    if image_path:
        # the real scanner code: checks the file, shrinks the photo, parses the answer
        scanner = IngredientImageScanner([ReplayVisionProvider(answer)])
        detections = scanner.scan(image_path)
        annotated_path = ImageAnnotator(str(project / "scans" / "detected")).draw(
            scanner.last_image, detections, image_path)
    else:
        # no photo: build the detections straight from the answer (boxes are not drawn)
        detections = {}
        for item in json.loads(answer):
            name = item["label"].strip().lower()
            detections.setdefault(name, DetectedIngredient(name))
            if item.get("box_2d"):
                detections[name].add_box(tuple(item["box_2d"]))
        detections = list(detections.values())

    pantry_io = PantryIO()
    print("Pantry before the scan:")
    pantry_io.display_pantry(pantry)
    pantry_io.add_scanned_items(pantry, detections, annotated_path)
    print("\nPantry after the scan:")
    pantry_io.display_pantry(pantry)
    if not use_real_db:
        print(f"\n(Throwaway database: {db_name}.db; your real pantry was not changed.)")


if __name__ == "__main__":
    main()
