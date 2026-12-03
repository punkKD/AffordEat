import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from Meals.grocery_item import GroceryItem
from Meals.spending import Spending, track_record
from tests.test_server import ServerTestCase

ITEMS = [GroceryItem("eggs", "eggs pack", 3.0), GroceryItem("rice", "rice pack", 7.0),
         GroceryItem("tofu", "tofu pack", 2.0)]


class SpendingTests(unittest.TestCase):
    def test_checked_when_typed(self):
        spending = Spending.clean({"eggs": "3.456", "rice": "", "tofu": None}, "12",
                                  names=["eggs", "rice", "tofu"])
        self.assertEqual((spending.paid, spending.receipt_total), ({"eggs": 3.46}, 12.0))
        for paid, total in (({"eggs": 0}, None), ({"eggs": "abc"}, None), ({}, -1),
                            ({}, float("inf")), ({"bread": 2}, None)):
            with self.assertRaises(ValueError):
                Spending.clean(paid, total, names=["eggs"])
        self.assertTrue(Spending.clean({}, "").empty)
        self.assertEqual(Spending.from_json({"paid": {"eggs": -3}}), Spending())   # damaged

    def test_items_are_compared_with_their_own_estimates(self):
        compared = Spending({"eggs": 3.6, "rice": 7.0}).compare(ITEMS)
        self.assertEqual((compared["basis"], compared["estimate"], compared["actual"],
                          compared["difference"], compared["percent"]),
                         ("items", 10.0, 10.6, 0.6, 6))
        self.assertEqual(compared["text"],
                         "You paid $10.60 for 2 of 3 items: $0.60 more than estimated (+6%).")
        self.assertIsNone(Spending().compare(ITEMS))

    def test_a_receipt_is_compared_with_the_whole_plan(self):
        compared = Spending({"eggs": 3.6}, 11.0).compare(
            [item.to_dict() for item in ITEMS])                 # as saved with a plan
        self.assertEqual((compared["basis"], compared["estimate"], compared["actual"]),
                         ("receipt", 12.0, 11.0))
        self.assertIn("$1.00 less than estimated (-8%)", compared["text"])
        self.assertIn("exactly the estimate", Spending(receipt_total=12).compare(ITEMS)["text"])

    def test_track_record(self):
        record = track_record([None, {"estimate": 40, "actual": 44},
                               {"estimate": 60, "actual": 62}])
        self.assertEqual((record["plans"], record["percent"]), (2, 6))
        self.assertEqual(record["text"],
                         "Across 2 plans with what you paid, you spent 6% more than estimated.")
        self.assertIsNone(track_record([None]))


class ServerSpendingTests(ServerTestCase):
    def test_what_was_paid_for_the_current_plan(self):
        self.make_plan()
        draft = self.client.post("/api/plan/current/spending", json={"receipt_total": 10})
        self.assertEqual(draft.status_code, 404)                   # no current plan yet
        plan = self.client.post("/api/plan/draft/save").json()
        self.assertIsNone(plan["spending"])
        first = plan["shopping_list"][0]
        estimate = first["estimated_price_sgd"]
        paid = self.client.post("/api/plan/current/spending", json={
            "paid": {first["name"]: estimate + 1, plan["shopping_list"][1]["name"]: None}}).json()
        self.assertEqual(paid["spending"]["basis"], "items")
        self.assertAlmostEqual(paid["spending"]["difference"], 1.0)
        self.assertEqual(paid["paid"], {first["name"]: round(estimate + 1, 2)})

        # a corrected price doesn't move the estimate it's compared with
        corrected = self.client.post("/api/prices", json={
            "ingredient": first["name"], "price": 99, "store": "FairPrice"})
        self.assertEqual(corrected.status_code, 200)
        again = self.client.get("/api/plan").json()["current"]
        self.assertAlmostEqual(again["spending"]["difference"], 1.0)

        bad = self.client.post("/api/plan/current/spending", json={"paid": {"caviar": 5}})
        self.assertEqual(bad.status_code, 400)
        receipt = self.client.post("/api/plan/current/spending", json={
            "paid": {}, "receipt_total": plan["total"] + 2}).json()
        self.assertEqual(receipt["spending"]["basis"], "receipt")
        history = self.client.get("/api/history").json()
        self.assertEqual(history["plans"][0]["spending"]["basis"], "receipt")
        self.assertEqual(history["track_record"]["plans"], 1)
        self.assertEqual(self.client.get(f"/api/history/{plan['id']}").json()["receipt_total"],
                         round(plan["total"] + 2, 2))
        cleared = self.client.post("/api/plan/current/spending",
                                   json={"paid": {}, "receipt_total": None}).json()
        self.assertIsNone(cleared["spending"])
        self.assertIsNone(self.client.get("/api/history").json()["track_record"])


class DesktopSpendingTests(ServerTestCase):
    def test_the_dialog_saves_it(self):
        from PySide6.QtWidgets import QApplication
        from GUI.dialogs.spending_dialog import SpendingDialog
        app = QApplication.instance() or QApplication([])
        self.make_plan()
        plan = self.client.post("/api/plan/draft/save").json()
        service = self.context.meal_plan_service
        held = service.current_plan()
        dialog = SpendingDialog(service, plan["id"], held[1].shopping_list)
        dialog.total_input.setText("$25.50")
        dialog._save({name: box.text() or None for name, box in dialog.item_inputs.items()},
                     dialog.total_input.text().lstrip("$"))
        self.assertEqual(dialog.compared["actual"], 25.5)
        self.assertEqual(service.spending(plan["id"])[0].receipt_total, 25.5)
        self.assertIsNotNone(app)


if __name__ == "__main__":
    unittest.main()
