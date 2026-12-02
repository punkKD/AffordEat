import json
import os
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from AI.vision_provider import VisionProvider
from Data.DBStorage import DBStorage
from Data.DataManager import DataManager, create_history_table
from ImageScanner.detected_ingredient import DetectedIngredient
from ImageScanner.image_annotator import ImageAnnotator
from ImageScanner.ingredient_image_scanner import IngredientImageScanner


# a stand-in for GeminiVisionProvider, so the scanner can be tested without a live API.
# It is a real VisionProvider subclass, so the scanner can't tell the difference (LSP)
class FakeVisionProvider(VisionProvider):
    def __init__(self, answer=None, error=None, box_format="yxyx_1000"):
        super().__init__("fake-vision", box_format)
        self.__answer = answer
        self.__error = error

    def analyse_image(self, image_bytes, mime_type, prompt):
        if self.__error is not None:
            raise self.__error
        return self.__answer


class CorruptSavedPlanTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_name = str(Path(self.temp_dir.name) / "smart_grocer")
        create_history_table(self.db_name, "meal_plans")
        self.data = DataManager(DBStorage("sqlite", self.db_name, "meal_plans"))

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_damaged_row_raises_runtime_error_instead_of_crashing(self):
        conn = sqlite3.connect(f"{self.db_name}.db")
        conn.execute("INSERT INTO meal_plans (date_created, budget, number_of_meals, meals) "
                     "VALUES ('2026-11-15', 20, 2, 'not json at all')")
        conn.commit()
        conn.close()
        with self.assertRaises(RuntimeError):
            self.data.get_past_data()


class ImageScannerTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.photo = str(Path(self.temp_dir.name) / "fridge.jpg")
        Image.new("RGB", (1000, 500), "white").save(self.photo)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_boxes_are_converted_to_pixels_and_repeats_merged(self):
        answer = json.dumps([
            {"label": "Eggs", "box_2d": [0, 0, 500, 500]},
            {"label": "egg", "box_2d": [500, 500, 1000, 1000]},
            {"label": "garlic"},                     # no box: kept, just not drawn
        ])
        detections = IngredientImageScanner([FakeVisionProvider(answer)]).scan(self.photo)

        names = [detection.name for detection in detections]
        self.assertEqual(names, ["eggs", "garlic"])
        self.assertEqual(detections[0].boxes, [(0, 0, 500, 250), (500, 250, 1000, 500)])
        self.assertEqual(detections[1].boxes, [])

    def test_malformed_vision_answer_raises_runtime_error(self):
        scanner = IngredientImageScanner([FakeVisionProvider("not json")])
        with self.assertRaises(RuntimeError):
            scanner.scan(self.photo)

    def test_provider_timeout_raises_runtime_error(self):
        scanner = IngredientImageScanner([FakeVisionProvider(error=TimeoutError("no answer in 5 s"))])
        with self.assertRaises(RuntimeError) as caught:
            scanner.scan(self.photo)
        self.assertIn("no answer in 5 s", str(caught.exception))

    def test_missing_or_unsupported_files_are_rejected(self):
        scanner = IngredientImageScanner([FakeVisionProvider("[]")])
        with self.assertRaises(FileNotFoundError):
            scanner.scan(str(Path(self.temp_dir.name) / "missing.jpg"))
        text_file = Path(self.temp_dir.name) / "notes.txt"
        text_file.write_text("eggs")
        with self.assertRaises(ValueError):
            scanner.scan(str(text_file))

    # Qwen-style models give [x1, y1, x2, y2] boxes, on 0-1000 or in pixels
    def test_other_box_formats_are_converted_to_pixels(self):
        answer = json.dumps([{"label": "eggs", "bbox_2d": [0, 0, 500, 1000]}])
        provider = FakeVisionProvider(answer, box_format="xyxy_1000")
        detections = IngredientImageScanner([provider]).scan(self.photo)
        self.assertEqual(detections[0].boxes, [(0, 0, 500, 500)])

        answer = json.dumps([{"label": "eggs", "bbox_2d": [100, 50, 300, 250]}])
        provider = FakeVisionProvider(answer, box_format="xyxy_pixels")
        detections = IngredientImageScanner([provider]).scan(self.photo)
        self.assertEqual(detections[0].boxes, [(100, 50, 300, 250)])

    def test_prompt_matches_each_box_format(self):
        self.assertIn('"box_2d"', IngredientImageScanner.prompt_for("yxyx_1000", 10, 10))
        self.assertIn('"bbox_2d"', IngredientImageScanner.prompt_for("xyxy_1000", 10, 10))
        self.assertIn("1000x500 image", IngredientImageScanner.prompt_for("xyxy_pixels", 1000, 500))

    # the GUI shows annotate()'s picture and saves it with save(); the terminal uses draw()
    def test_annotator_draws_and_saves_to_detected_folder(self):
        annotator = ImageAnnotator(str(Path(self.temp_dir.name) / "scans" / "detected"))
        image = Image.open(self.photo).convert("RGB")
        detections = [DetectedIngredient("eggs", [(10, 10, 200, 200)]), DetectedIngredient("garlic")]
        annotated = annotator.annotate(image, detections)
        self.assertEqual(annotated.size, image.size)
        self.assertNotEqual(annotated.getpixel((10, 100)), image.getpixel((10, 100)))   # box edge drawn
        saved = annotator.save(annotated, self.photo)
        self.assertTrue(saved.endswith("fridge_detected.jpg"))
        self.assertTrue(Path(saved).is_file())
        self.assertEqual(ImageAnnotator.colour_for(1), ImageAnnotator.colour_for(11))

if __name__ == "__main__":
    unittest.main()
