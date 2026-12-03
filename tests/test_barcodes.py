import io
import json
import os
import sys
import unittest
import urllib.error
from datetime import timedelta
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from Pantry import barcode_reader, barcodes
from Pantry.barcodes import BarcodeStore, Product, clean_code, pantry_name
from tests.test_households import StoreTestCase
from tests.test_server import ServerTestCase

RICE = "8888196173409"          # made-up numbers with the right check digit
UNKNOWN = "4006381333931"
OPEN_FOOD_FACTS = {RICE: {"product_name": "Songhe Thai Hom Mali Jasmine Rice",
                          "brands": "Songhe", "quantity": "5 kg"}}


# Open Food Facts stand-in: remembers how often it was asked
class FakeOpenFoodFacts:
    def __init__(self, products=None, down=False):
        self.products, self.down, self.asked = products or OPEN_FOOD_FACTS, down, []

    def __call__(self, code):
        self.asked.append(code)
        if self.down:
            raise OSError("Couldn't reach Open Food Facts.")
        return self.products.get(code)


class BarcodeRulesTests(unittest.TestCase):
    def test_only_real_barcodes(self):
        self.assertEqual(clean_code(" 8888196-173409 "), RICE)
        self.assertEqual(clean_code("96385074"), "96385074")            # EAN-8
        self.assertEqual(clean_code("036000291452"), "036000291452")    # UPC-A
        for bad in ("", "12345", "abcdefghijklm", "8888196173402"):
            with self.assertRaises(ValueError):
                clean_code(bad)

    def test_a_general_name_for_the_pantry(self):
        self.assertEqual(pantry_name("Songhe Thai Hom Mali Jasmine Rice 5kg", "", "Songhe"),
                         "jasmine rice")
        self.assertEqual(pantry_name("Lee Kum Kee Premium Oyster Sauce", "", "Lee Kum Kee"),
                         "oyster sauce")
        self.assertEqual(pantry_name("Zorbix Crunch 200g", "", "Zorbix"), "crunch")

    def test_reading_open_food_facts(self):
        def answer(body, status=200):
            response = io.BytesIO(json.dumps(body).encode())
            response.__enter__ = lambda self=response: self
            response.__exit__ = lambda *args: None
            return response
        with mock.patch("urllib.request.urlopen", return_value=answer(
                {"status": 1, "product": {"product_name": "Eggs"}})) as opened:
            self.assertEqual(barcodes.fetch_open_food_facts(RICE), {"product_name": "Eggs"})
        request = opened.call_args[0][0]
        self.assertIn(RICE, request.full_url)
        self.assertTrue(request.get_header("User-agent").startswith("AffordEat/"))
        with mock.patch("urllib.request.urlopen", return_value=answer(
                {"status": 0, "status_verbose": "product not found"})):
            self.assertIsNone(barcodes.fetch_open_food_facts(RICE))
        with mock.patch("urllib.request.urlopen", side_effect=urllib.error.HTTPError(
                "x", 404, "not found", {}, None)):
            self.assertIsNone(barcodes.fetch_open_food_facts(RICE))
        with mock.patch("urllib.request.urlopen", side_effect=urllib.error.URLError("down")):
            with self.assertRaises(OSError):
                barcodes.fetch_open_food_facts(RICE)

    @unittest.skipIf(barcode_reader.available(), "zxing-cpp is installed")
    def test_photos_need_the_reader(self):
        with self.assertRaises(RuntimeError):
            barcode_reader.read_barcodes(b"not a photo")


class BarcodeStoreTests(StoreTestCase):
    def setUp(self):
        super().setUp()
        self.fake = FakeOpenFoodFacts()
        self.store = BarcodeStore(self.context.paths.db_name, fetch=self.fake)
        self.me = self.accounts.person(1)
        self.friend = self.accounts.add_person("Friend")         # another household

    def test_found_and_kept(self):
        with self.acting(self.me):
            product = self.store.find(RICE)
            self.assertEqual((product.name, product.brand, product.pack_size, product.source),
                             ("jasmine rice", "Songhe", "5 kg", "openfoodfacts"))
            self.assertEqual(self.store.find(RICE).name, "jasmine rice")
        self.assertEqual(self.fake.asked, [RICE])                  # asked once

    def test_unknown_then_named_for_the_household(self):
        with self.acting(self.me):
            self.assertFalse(self.store.find(UNKNOWN).found)
            self.store.find(UNKNOWN)
            self.assertEqual(self.fake.asked, [UNKNOWN])           # not asked again yet
            self.store.remember(UNKNOWN, "  Kaya ")
            self.assertEqual(self.store.find(UNKNOWN).to_json()["source"], "yours")
            self.assertEqual(self.store.find(UNKNOWN).name, "kaya")
            self.store.remember(RICE, "thai rice")                 # a better name
            self.assertEqual(self.store.find(RICE).name, "thai rice")
            with self.assertRaises(ValueError):
                self.store.remember(RICE, " ")
        with self.acting(self.friend):
            self.assertFalse(self.store.find(UNKNOWN).found)       # theirs is separate
            self.assertEqual(self.store.find(RICE).name, "jasmine rice")
        with self.acting(self.me):
            self.assertTrue(self.store.forget(RICE))
            self.assertEqual(self.store.find(RICE).name, "jasmine rice")

    def test_asked_again_when_old_and_kept_when_offline(self):
        with self.acting(self.me):
            self.store.find(RICE)
            later = barcodes._now() + barcodes.KEEP_FOUND + timedelta(days=1)
            with mock.patch.object(barcodes, "_now", return_value=later):
                self.store.find(RICE)                              # old: asked again
                self.store.find(RICE)                              # fresh again: not
            even_later = later + barcodes.KEEP_FOUND + timedelta(days=1)
            with mock.patch.object(barcodes, "_now", return_value=even_later):
                self.fake.down = True
                self.assertEqual(self.store.find(RICE).name, "jasmine rice")   # old copy
            self.assertEqual(self.fake.asked, [RICE, RICE, RICE])
            with self.assertRaises(OSError):
                self.store.find(UNKNOWN)                           # nothing to fall back on


class ServerBarcodeTests(ServerTestCase):
    def setUp(self):
        super().setUp()
        self.context.barcode_store = BarcodeStore(self.context.paths.db_name,
                                                  fetch=FakeOpenFoodFacts())
        self.use_ai(self.ai)                                       # routes see the fake

    def test_look_up_and_add(self):
        self.assertEqual(self.client.get(f"/api/barcode/{RICE}").json()["name"], "jasmine rice")
        self.assertEqual(self.client.get("/api/barcode/12345").status_code, 400)
        added = self.client.post("/api/pantry/barcode", json={
            "code": RICE, "name": "Jasmine Rice", "count": 2, "suggested": "jasmine rice"})
        self.assertEqual(added.status_code, 200, added.text)
        item = next(i for i in added.json()["items"] if i["name"] == "jasmine rice")
        self.assertEqual((item["quantity"], item["unit"]), (2, "pack"))
        self.assertEqual(self.client.get(f"/api/barcode/{RICE}").json()["source"],
                         "openfoodfacts")                          # same name: not "yours"
        self.client.post("/api/pantry/barcode", json={"code": UNKNOWN, "name": "kaya",
                                                      "suggested": ""})
        self.assertEqual(self.client.get(f"/api/barcode/{UNKNOWN}").json()["name"], "kaya")

    def test_offline_and_photos(self):
        self.context.barcode_store = BarcodeStore(self.context.paths.db_name,
                                                  fetch=FakeOpenFoodFacts(down=True))
        self.use_ai(self.ai)
        offline = self.client.get(f"/api/barcode/{UNKNOWN}")
        self.assertEqual(offline.status_code, 400)
        self.assertIn("Open Food Facts", offline.json()["detail"])
        info = self.client.get("/api/scan").json()
        self.assertEqual(info["barcode_photos"], barcode_reader.available())
        if not barcode_reader.available():
            photo = self.client.post("/api/barcode/photo", content=b"x",
                                     headers={"Content-Type": "image/jpeg"})
            self.assertEqual(photo.status_code, 400)
            self.assertIn("zxing-cpp", photo.json()["detail"])


class DesktopBarcodeTests(StoreTestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def test_name_it_and_add_it(self):
        from GUI.components.barcode_card import BarcodeCard
        store = BarcodeStore(self.context.paths.db_name, fetch=FakeOpenFoodFacts())
        card = BarcodeCard(store, self.context.pantry_manager)
        card.show_product(Product(UNKNOWN))
        self.assertIn("doesn't know", card.product_label.text())
        card.name_input.setText("Kaya")
        card.count_input.setValue(3)
        card.add_to_pantry()
        self.assertIn("added", card.status.text())
        self.assertEqual(store.find(UNKNOWN).name, "kaya")
        kaya = [i for i in self.context.pantry_manager.items if i.name == "kaya"]
        self.assertEqual((kaya[0].quantity, kaya[0].unit), (3, "pack"))


if __name__ == "__main__":
    unittest.main()
