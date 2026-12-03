import io
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PIL import Image

from ImageScanner.ingredient_image_scanner import IngredientImageScanner
from tests.test_server import ServerTestCase


# answers like a vision AI would, without calling one
class FakeVision:
    model_name = "fake-vision"
    box_format = "yxyx_1000"

    def __init__(self, reply):
        self.reply = reply
        self.calls = 0

    def analyse_image(self, _image_bytes, _mime_type, _prompt):
        self.calls += 1
        return self.reply


def photo(kind="JPEG"):
    buffer = io.BytesIO()
    Image.new("RGB", (400, 300), "white").save(buffer, kind)
    return buffer.getvalue()


class ScanTests(ServerTestCase):
    def use_scanner(self, reply):
        self.vision = FakeVision(reply)
        self.context.scanner = IngredientImageScanner([self.vision])
        self.use_ai(self.ai)

    def test_scan_then_add_the_chosen_items(self):
        self.use_scanner('[{"label": "eggs", "box_2d": [100, 100, 300, 300]},'
                         ' {"label": "egg", "box_2d": [400, 400, 600, 600]},'
                         ' {"label": "spinach"}]')
        response = self.client.post("/api/scan", content=photo(),
                                    headers={"Content-Type": "image/jpeg"})
        self.assertEqual(response.status_code, 200, response.text)
        found = response.json()
        self.assertEqual([(i["name"], i["count"], i["boxed"]) for i in found["items"]],
                         [("eggs", 2, True), ("spinach", 1, False)])
        self.assertTrue(found["picture"].startswith("data:image/jpeg;base64,"))
        self.assertEqual(self.vision.calls, 1)

        pantry = self.client.post("/api/pantry/scanned", json={"items": [
            {"name": "Eggs", "quantity": 2}]}).json()
        self.assertEqual(pantry["added"], ["eggs"])
        self.assertEqual([(i["name"], i["quantity"]) for i in pantry["items"]], [("eggs", 2)])
        self.assertIsNotNone(pantry["items"][0]["expiry_date"])      # estimated

    def test_bad_uploads_say_why(self):
        self.use_scanner("[]")
        self.assertEqual(self.client.post("/api/scan", content=b"hello",
                                          headers={"Content-Type": "text/plain"}).status_code, 400)
        broken = self.client.post("/api/scan", content=b"not an image",
                                  headers={"Content-Type": "image/png"})
        self.assertEqual(broken.status_code, 400)
        self.assertIn("could not be opened", broken.json()["detail"])
        empty = self.client.post("/api/scan", content=photo("PNG"),
                                 headers={"Content-Type": "image/png"}).json()
        self.assertEqual((empty["items"], empty["picture"]), ([], None))
        self.assertEqual(self.client.post("/api/pantry/scanned", json={"items": []})
                         .status_code, 422)

    def test_no_vision_key(self):
        self.context.scanner = None
        self.use_ai(self.ai)
        self.assertFalse(self.client.get("/api/scan").json()["available"])
        response = self.client.post("/api/scan", content=photo(),
                                    headers={"Content-Type": "image/jpeg"})
        self.assertEqual(response.status_code, 400)
        self.assertIn("vision AI key", response.json()["detail"])


if __name__ == "__main__":
    unittest.main()
