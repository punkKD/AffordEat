import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from Kitchen.appliance import Appliance
from Kitchen.appliance_store import ApplianceStore
from Meals.meal import Meal
from Profile.profile_store import ProfileStore
from Recipes.recipe_store import RecipeStore
from tests.test_recipes import recipe


class OtherApplianceTests(unittest.TestCase):
    def test_other_appliances_cover_no_category_but_their_features(self):
        self.assertEqual(Appliance("other_appliance", name="Bread maker").categories(), set())
        toaster = Appliance("other_appliance", name="Toaster oven", best_for=["bake"])
        self.assertEqual(toaster.categories(), {"oven"})


class GuiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = str(Path(folder.name) / "affordeat")

    def test_add_other_appliance_and_equipment_as_pills(self):
        from GUI.pages.kitchen_page import KitchenPage
        store = ApplianceStore(self.db)
        page = KitchenPage(ProfileStore(self.db), store)
        for kind, name in (("other_appliance", "bread maker"),
                           ("other", "mortar and pestle")):
            text = page._other_rows[kind][3]
            text.setText(name)
            page._add_other(kind)
        self.assertEqual({(a.kind, a.display_name) for a in store.list()},
                         {("other_appliance", "Bread maker"),
                          ("other", "Mortar and pestle")})
        pills = page._other_rows["other_appliance"][4]
        self.assertEqual([p.text() for p in pills], ["Bread maker"])
        page._other_rows["other"][3].setText("Mortar And Pestle")     # no repeats
        page._add_other("other")
        self.assertEqual(len(store.list()), 2)
        pills[0].click()                                   # untick: removed
        self.assertEqual([a.display_name for a in store.list()], ["Mortar and pestle"])
        self.assertIn("other_appliance", page.kind_buttons)   # exact model can be "other"

    def test_my_recipes_tabs(self):
        from GUI.pages.my_recipes_page import MyRecipesPage
        store = RecipeStore(self.db)
        store.record([Meal.from_dict(recipe(name)) for name in ("Egg Rice", "Tofu Stew")])
        store.save(next(r for r in store.library() if r.name == "Egg Rice"))  # favourite
        store.save_own(Meal.from_dict(recipe("Mum's Soup")))
        store.delete("Mum's Soup")                         # mine, no longer a favourite
        page = MyRecipesPage(store)

        def names():
            return [page._list.itemAt(i).widget().findChildren(type(page.count_label))[0]
                    .text() for i in range(page._list.count())
                    if page._list.itemAt(i).widget() is not None]

        self.assertEqual(names(), ["Egg Rice", "Mum's Soup"])
        self.assertIn("(2)", page.mine_tab.text())
        page.all_tab.click()
        self.assertEqual(names(), ["Egg Rice", "Mum's Soup", "Tofu Stew"])
        page.search_input.setText("tofu")
        self.assertEqual(names(), ["Tofu Stew"])


if __name__ == "__main__":
    unittest.main()
