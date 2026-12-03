import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from Meals.grocery_item import GroceryItem
from Meals.meal import Meal
from Meals.meal_plan import MealPlan
from Meals.meal_plan_request import MealPlanRequest
from Meals.shop_sections import OTHER, group, section_of, share_text
from tests.test_recipes import recipe


def items(*names):
    return [GroceryItem(name, f"{name} pack", 2.0) for name in names]


class SectionTests(unittest.TestCase):
    def test_items_go_to_their_aisle(self):
        for name, section in (("Light Soy Sauce", "sauces"), ("kailan", "produce"),
                              ("Chicken Thighs", "meat"), ("eggs", "chilled"),
                              ("Jasmine Rice", "dry"), ("coconut milk", "cans"),
                              ("garlic powder", "sauces"), ("garlic", "produce"),
                              ("frozen peas", "frozen"), ("fish balls", "frozen"),
                              ("rice vinegar", "sauces"), ("Tau Kwa", "chilled"),
                              ("canned tuna", "cans"), ("dried shrimp", "dry"),
                              ("dragon fruit jam", "cans"), ("unobtainium", OTHER)):
            self.assertEqual(section_of(name), section, name)

    def test_grouped_in_the_order_of_the_shop(self):
        grouped = group(items("soy sauce", "chicken", "kailan", "rice", "unobtainium", "garlic"))
        self.assertEqual([(section, [i.name for i in found]) for section, found in grouped], [
            ("produce", ["kailan", "garlic"]), ("meat", ["chicken"]), ("dry", ["rice"]),
            ("sauces", ["soy sauce"]), (OTHER, ["unobtainium"])])


class ShareTextTests(unittest.TestCase):
    def test_only_whats_left_to_buy(self):
        text = share_text(items("chicken", "kailan", "rice"), bought={"rice"}, title="List")
        self.assertTrue(text.startswith("🛒 List"))
        self.assertIn("FRUIT & VEGETABLES\n☐ Kailan (kailan pack) · $2.00", text)
        self.assertNotIn("Rice", text)
        self.assertTrue(text.endswith("2 items, about $4.00 (1 already bought)"))
        self.assertLess(text.index("Kailan"), text.index("Chicken"))

    def test_everything_bought_shares_the_whole_list(self):
        text = share_text(items("rice"), bought={"rice"})
        self.assertIn("Rice", text)
        self.assertTrue(text.endswith("1 item, about $2.00"))


class OnScreenTests(unittest.TestCase):
    def test_the_phone_gets_sections_and_the_text(self):
        from server.to_json import plan_json
        plan = MealPlan([Meal.from_dict(recipe())], items("soy sauce", "chicken", "kailan"),
                        MealPlanRequest(40, 1, [], []))
        data = plan_json(plan, {"chicken": None})
        self.assertEqual([i["name"] for i in data["shopping_list"]],
                         ["kailan", "chicken", "soy sauce"])
        self.assertEqual(data["shopping_list"][0]["section_name"], "Fruit & vegetables")
        self.assertIn("Shopping list · 1 meal", data["share_text"])
        self.assertNotIn("Chicken", data["share_text"])

    def test_the_desktop_shows_sections_and_copies(self):
        from PySide6.QtWidgets import QApplication, QLabel
        from tests.test_households import StoreTestCase
        app = QApplication.instance() or QApplication([])
        case = StoreTestCase()
        case.setUp()
        try:
            from GUI.pages.meal_planner_page import MealPlannerPage
            c = case.context
            page = MealPlannerPage(c.meal_plan_service, c.pantry_manager, c.data_manager,
                                   profile_store=c.profile_store, recipe_store=c.recipe_store)
            page._show_plan(MealPlan([Meal.from_dict(recipe())],
                                     items("soy sauce", "chicken", "kailan"),
                                     MealPlanRequest(40, 1, [], [])))
            headings = [label.text() for label in
                        page.shopping_list_container.findChildren(QLabel, "shoppingSectionTitle")]
            self.assertEqual(headings, ["Fruit & vegetables", "Meat & seafood",
                                        "Sauces, oil & spices"])
            self.assertEqual([box.text() for box in page.shopping_checkboxes],
                             ["Kailan", "Chicken", "Soy Sauce"])
            page._copy_shopping_list()
            self.assertIn("☐ Soy Sauce", app.clipboard().text())
        finally:
            case.doCleanups()


if __name__ == "__main__":
    unittest.main()
