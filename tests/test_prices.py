import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from Prices.price_store import PriceStore


def ai_meals():
    return [{"name": "Egg Fried Rice", "ingredients": [
        {"name": "rice", "product": "Songhe Jasmine Rice", "estimated_price_sgd": 12.0},
        {"name": "eggs", "product": "Pasar Eggs", "estimated_price_sgd": 3.4}]}]


class PriceStoreTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.store = PriceStore(str(Path(folder.name) / "affordeat"))

    def test_my_price_replaces_the_ai_estimate_in_every_reply(self):
        self.store.report("rice", "Royal Umbrella Rice", 9.5, "FairPrice", "in_store",
                          pack_size="5 kg")
        meals = ai_meals()
        self.assertEqual(self.store.apply_to_meals(meals), 1)
        rice, eggs = meals[0]["ingredients"]
        self.assertEqual((rice["product"], rice["estimated_price_sgd"]),
                         ("Royal Umbrella Rice", 9.5))
        self.assertEqual(eggs["estimated_price_sgd"], 3.4)          # not corrected

    def test_spelling_variants_match_and_the_latest_price_wins(self):
        self.store.report("Egg", "", 3.0, "Sheng Siong", "in_store")
        self.store.report("eggs", "", 2.8, "Giant", "online", on_promotion=True)
        mine = self.store.my_price("EGGS")
        self.assertEqual((mine.price, mine.store, mine.channel, mine.on_promotion),
                         (2.8, "Giant", "online", True))
        self.assertEqual(mine.where, "Giant, online")
        meals = ai_meals()
        self.store.apply_to_meals(meals)
        self.assertEqual(meals[0]["ingredients"][1]["product"], "Pasar Eggs")   # kept
        self.assertEqual(meals[0]["ingredients"][1]["estimated_price_sgd"], 2.8)

    def test_reset_goes_back_to_the_estimate_but_keeps_the_report(self):
        self.store.report("rice", "", 9.5, "FairPrice", "in_store")
        self.assertTrue(self.store.reset("rice"))
        self.assertIsNone(self.store.my_price("rice"))
        self.assertEqual(self.store.apply_to_meals(ai_meals()), 0)
        self.assertFalse(self.store.reset("rice"))

    def test_typed_stores_are_remembered(self):
        self.assertEqual(self.store.stores()[:3], ["FairPrice", "Sheng Siong", "Giant"])
        self.store.report("rice", "", 9.5, "  Mustafa  Centre ", "in_store")
        self.assertIn("Mustafa Centre", self.store.stores())
        self.store.report("eggs", "", 3.0, "fairprice", "online")       # same chain
        self.assertEqual(self.store.stores().count("FairPrice"), 1)

    def test_bad_reports_are_refused(self):
        for price, store, channel in [(0, "FairPrice", "in_store"), (-2, "FairPrice", "online"),
                                      (9999, "FairPrice", "online"), (True, "FairPrice", "online"),
                                      (2.5, "", "online"), (2.5, "FairPrice", "shop")]:
            with self.assertRaises(ValueError):
                self.store.report("rice", "", price, store, channel)
        with self.assertRaises(ValueError):
            self.store.report("  ", "", 2.5, "FairPrice", "online")
        self.assertIsNone(self.store.my_price("rice"))


if __name__ == "__main__":
    unittest.main()
