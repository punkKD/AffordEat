import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from AI.ai_provider_error import AIProviderError
from AI.vision_provider import ask_vision
from Prices.receipts import (ChosenLine, ReceiptReader, apply_receipt, food_name,
                             match_item, match_store, parse_receipt)
from tests.test_recipe_import import FakeVision, picture
from tests.test_server import ServerTestCase


def reply(items, store="NTUC FAIRPRICE CO-OPERATIVE", total=None):
    return json.dumps({"store": store, "total": total, "items": items})


class ReadingTests(unittest.TestCase):
    def test_lines_are_cleaned(self):
        receipt = parse_receipt("```json\n" + reply([
            {"text": "SONGHE JASMINE RICE 5KG", "name": "Jasmine Rice!", "quantity": 1,
             "price": "$13.95"},
            {"text": "PASAR EGGS 10S", "name": "eggs", "quantity": 2, "price": 6.4},
            {"text": "PLASTIC BAG", "name": "", "quantity": 1, "price": 0.05},
            {"text": "DISCOUNT", "name": "", "price": -1.0},            # on its own: left out
            {"text": "", "name": "milk", "price": 3},                   # named instead
            {"text": "MYSTERY", "name": "x", "quantity": "lots", "price": 2},
        ], total=20.4) + "\n```")
        self.assertEqual(receipt.store, "FairPrice")
        self.assertEqual(receipt.total, 20.4)
        self.assertEqual([(l.name, l.quantity, l.price) for l in receipt.lines],
                         [("jasmine rice", 1, 13.95), ("eggs", 2, 6.4), ("", 1, 0.05),
                          ("milk", 1, 3.0), ("x", 1, 2.0)])
        self.assertEqual(receipt.lines[1].unit_price, 3.2)
        self.assertFalse(receipt.lines[2].food)
        self.assertEqual(receipt.lines_total, 25.4)

    def test_what_isnt_a_receipt(self):
        with self.assertRaises(ValueError):
            parse_receipt('{"error": "not a receipt"}')
        with self.assertRaises(ValueError):
            parse_receipt(reply([]))
        with self.assertRaises(AIProviderError):
            parse_receipt("sorry, I can't")
        # JSON with words round it is still read
        self.assertEqual(len(parse_receipt("Here it is: " + reply(
            [{"text": "TOFU", "name": "tofu", "price": 1.2}]) + " Hope that helps").lines), 1)

    def test_stores_and_names(self):
        self.assertEqual(match_store("SHENG SIONG SUPERMARKET"), "Sheng Siong")
        self.assertEqual(match_store("Don Don Donki Orchard"), "Don Don Donki")
        self.assertEqual(match_store("MUSTAFA CENTRE"), "Mustafa Centre")
        self.assertEqual(match_store(None), "")
        self.assertEqual(food_name("", "PASAR FRESH EGGS 10S"), "egg")
        self.assertEqual(food_name("Chicken thigh (boneless) 500g"), "chicken thigh boneless g")

    def test_lines_are_matched_to_the_shopping_list(self):
        items = ["egg", "chicken thigh", "chicken", "jasmine rice"]
        self.assertEqual(match_item("eggs", "PASAR EGGS", items), "egg")
        self.assertEqual(match_item("boneless chicken thigh", "CKN THIGH", items),
                         "chicken thigh")
        self.assertIsNone(match_item("milk", "MEIJI MILK", items))
        self.assertIsNone(match_item("eggs", "EGGS", []))

    def test_one_ai_call_for_all_the_photos(self):
        vision = FakeVision(reply([{"text": "TOFU", "name": "tofu", "price": 1.2}]))
        reader = ReceiptReader([vision])
        receipt = reader.read([picture(400, 900), picture(400, 900)])
        self.assertEqual(len(vision.calls), 1)
        self.assertIn("receipt", vision.calls[0][2])
        self.assertEqual(receipt.lines[0].name, "tofu")
        with self.assertRaises(ValueError):
            reader.read([picture(10, 10)] * 4)
        with self.assertRaises(ValueError):
            ReceiptReader([]).read([picture(10, 10)])

    def test_gemini_isnt_held_to_the_boxes_shape(self):
        from AI.gemini_vision_provider import GeminiVisionProvider
        gemini = GeminiVisionProvider(api_key="test-key", model_name="gemini-3.8-flash")
        settings = gemini._GeminiVisionProvider__request_config
        self.assertIsNotNone(settings(True).response_schema)       # Scan Items: boxes
        self.assertIsNone(settings(False).response_schema)         # receipts, recipes
        self.assertEqual(settings(False).response_mime_type, "application/json")

    def test_the_next_ai_is_tried_when_one_fails(self):
        broken, working = FakeVision("", fail=True), FakeVision("ok")
        self.assertEqual(ask_vision([broken, working], b"x", "image/jpeg", "p"), "ok")
        with self.assertRaises(AIProviderError):
            ask_vision([broken], b"x", "image/jpeg", "p")


class FakePrices:
    def __init__(self):
        self.reports = []

    def report(self, *args):
        self.reports.append(args)


class FakePantry:
    def __init__(self):
        self.items = []

    def add_item(self, item):
        self.items.append(item)


class ApplyTests(unittest.TestCase):
    def test_ticked_lines_become_prices_pantry_and_paid(self):
        lines = [ChosenLine.clean(line, ["egg", "rice"]) for line in (
            {"text": "PASAR EGGS 10S", "name": "eggs", "quantity": 2, "price": 6.4,
             "item": "egg", "use_price": True, "pantry": True},
            {"text": "MEIJI MILK", "name": "milk", "price": 3.1, "use_price": True,
             "pantry": True},
            {"text": "BAG", "name": "", "price": 0.05},
            {"text": "SONGHE RICE", "name": "rice", "price": 13.95, "item": "rice",
             "use_price": False, "pantry": True},
        )]
        prices, pantry, ticked = FakePrices(), FakePantry(), []
        done = apply_receipt(lines, "FairPrice", prices=prices, pantry=pantry,
                             tick=ticked.append, bought={"rice"})
        self.assertEqual(prices.reports, [
            ("egg", "Pasar Eggs 10S", 3.2, "FairPrice", "in_store"),
            ("milk", "Meiji Milk", 3.1, "FairPrice", "in_store")])
        self.assertEqual(ticked, ["egg"])                 # rice was already ticked
        self.assertEqual([(i.name, i.quantity) for i in pantry.items],
                         [("egg", 1), ("milk", 1), ("rice", 1)])
        self.assertEqual(done["paid"], {"egg": 6.4, "rice": 13.95})

    def test_lines_are_checked(self):
        with self.assertRaises(ValueError):
            ChosenLine.clean({"text": "X", "price": 1, "item": "caviar"}, ["egg"])
        with self.assertRaises(ValueError):
            ChosenLine.clean({"text": "X", "price": 0})
        with self.assertRaises(ValueError):          # ticked, but no food name
            ChosenLine.clean({"text": "X", "name": "", "price": 1, "pantry": True})
        line = ChosenLine.clean({"text": "X", "name": "tofu", "price": 1, "use_price": True})
        with self.assertRaises(ValueError):          # a price needs the shop
            apply_receipt([line], " ", prices=FakePrices(), pantry=FakePantry())


class ServerReceiptTests(ServerTestCase):
    def use_receipt_ai(self, text):
        self.vision = FakeVision(text)
        self.context.receipt_reader = ReceiptReader([self.vision],
                                                    stores=self.context.price_store.stores)
        self.use_ai(self.ai)

    def test_a_receipt_for_the_current_plan(self):
        self.make_plan()
        plan = self.client.post("/api/plan/draft/save").json()
        first, second = plan["shopping_list"][0]["name"], plan["shopping_list"][1]["name"]
        self.use_receipt_ai(reply([
            {"text": f"FRESH {first.upper()}S", "name": f"{first}s", "quantity": 2, "price": 5},
            {"text": "MEIJI MILK 2L", "name": "milk", "quantity": 1, "price": 3.1},
        ], total=8.1))
        self.assertTrue(self.client.get("/api/receipt").json()["available"])
        read = self.client.post("/api/receipt/read", content=picture(300, 600),
                                headers={"Content-Type": "image/jpeg"}).json()
        self.assertEqual(len(self.vision.calls), 1)
        self.assertEqual(read["store"], "FairPrice")
        self.assertEqual([line["item"] for line in read["lines"]], [first, None])
        self.assertTrue({first, second} <= set(read["plan"]["items"]))

        lines = read["lines"] + [{"text": "BAG", "name": "", "price": 0.05}]
        used = self.client.post("/api/receipt/apply", json={
            "store": read["store"], "total": read["total"], "for_plan": True, "lines": lines})
        self.assertEqual(used.status_code, 200, used.text)
        used = used.json()
        self.assertEqual(used["ticked"], [first])
        self.assertEqual(sorted(used["prices"]), sorted([first, "milk"]))
        current = used["current"]
        self.assertIn(first, [i["name"] for i in current["shopping_list"] if i["bought"]])
        self.assertEqual(current["receipt_total"], 8.1)
        self.assertEqual(current["paid"], {first: 5.0})
        self.assertEqual(self.context.price_store.my_price(first).price, 2.5)
        pantry = {i["name"]: i["quantity"] for i in self.client.get("/api/pantry").json()["items"]}
        self.assertEqual((pantry[first], pantry["milk"]), (2, 1))

        # a second receipt adds to the total; the same one again replaces it
        again = {"store": "FairPrice", "total": 4, "for_plan": True,
                 "lines": [{"text": "TOFU", "name": "tofu", "price": 4}]}
        added = self.client.post("/api/receipt/apply", json=again).json()
        self.assertEqual(added["current"]["receipt_total"], 12.1)
        replaced = self.client.post("/api/receipt/apply",
                                    json={**again, "mode": "replace"}).json()
        self.assertEqual(replaced["current"]["receipt_total"], 4)
        bad = self.client.post("/api/receipt/apply", json={**again, "mode": "maybe"})
        self.assertEqual(bad.status_code, 400)

    def test_without_a_plan_or_an_ai(self):
        self.use_receipt_ai(reply([{"text": "TOFU", "name": "tofu", "price": 1.2}]))
        read = self.client.post("/api/receipt/read", content=picture(300, 600),
                                headers={"Content-Type": "image/jpeg"}).json()
        self.assertIsNone(read["plan"])
        used = self.client.post("/api/receipt/apply", json={
            "store": "Giant", "total": 1.2, "for_plan": True, "lines": read["lines"]}).json()
        self.assertEqual((used["prices"], used["counted"]), (["tofu"], False))
        self.assertEqual(self.client.post("/api/receipt/read", content=b"x",
                                          headers={"Content-Type": "text/plain"}).status_code, 400)
        self.use_receipt_ai('{"error": "not a receipt"}')
        refused = self.client.post("/api/receipt/read", content=picture(300, 600),
                                   headers={"Content-Type": "image/jpeg"})
        self.assertEqual(refused.status_code, 400)
        self.assertIn("doesn't look like a receipt", refused.json()["detail"])
        self.context.receipt_reader = ReceiptReader([])
        self.use_ai(self.ai)
        self.assertFalse(self.client.get("/api/receipt").json()["available"])


class DesktopReceiptTests(ServerTestCase):
    def test_the_dialog_uses_what_was_ticked(self):
        from PySide6.QtWidgets import QApplication
        from GUI.dialogs.receipt_dialog import ReceiptDialog
        app = QApplication.instance() or QApplication([])
        self.make_plan()
        plan = self.client.post("/api/plan/draft/save").json()
        first = plan["shopping_list"][0]["name"]
        names = [item["name"] for item in plan["shopping_list"]]
        receipt = parse_receipt(reply([
            {"text": f"{first.upper()} PACK", "name": first, "quantity": 1, "price": 4.5},
            {"text": "MEIJI MILK", "name": "milk", "quantity": 1, "price": 3.1}], total=7.6))
        ticked, saved = [], []
        dialog = ReceiptDialog(
            ReceiptReader([FakeVision("")]), self.context.price_store,
            self.context.pantry_manager, items=names, tick=ticked.append,
            add_spending=lambda *args: saved.append(args), paid_before=10.0)
        dialog.show_receipt(receipt)
        self.assertEqual(dialog.store_box.currentText(), "FairPrice")
        self.assertEqual(dialog._rows[0][2].currentData(), first)
        self.assertEqual(dialog._rows[0][4].text(), "Tick as bought")
        dialog._rows[1][4].setChecked(False)                  # the milk stays out of the pantry
        dialog.mode_box.setCurrentIndex(1)                    # the same receipt again
        dialog._use()
        self.assertEqual(ticked, [first])
        self.assertEqual(saved, [({first: 4.5}, 7.6, "replace")])
        self.assertEqual(self.context.price_store.my_price("milk").price, 3.1)
        self.assertIn("2 prices saved", ReceiptDialog.describe(dialog.outcome))
        self.assertIsNotNone(app)

    def test_a_bad_total_is_caught(self):
        from PySide6.QtWidgets import QApplication
        from GUI.dialogs.receipt_dialog import ReceiptDialog
        app = QApplication.instance() or QApplication([])
        dialog = ReceiptDialog(ReceiptReader([]), self.context.price_store,
                               self.context.pantry_manager)
        dialog.show_receipt(parse_receipt(reply([{"text": "TOFU", "name": "tofu",
                                                  "price": 1.2}])))
        self.assertFalse(dialog.for_plan.isEnabled())          # no plan
        dialog.total_input.setText("abc")
        dialog._use()
        self.assertIsNone(dialog.outcome)
        self.assertIn("dollars", dialog.error_label.text())
        self.assertIsNotNone(app)


if __name__ == "__main__":
    unittest.main()
