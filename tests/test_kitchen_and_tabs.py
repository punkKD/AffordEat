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

        # the household's own recipes stay in My Recipes, newest first
        self.assertEqual(names(), ["Mum's Soup", "Egg Rice"])
        self.assertIn("(2)", page.mine_tab.text())
        page.all_tab.click()
        self.assertEqual(names(), ["Egg Rice", "Mum's Soup", "Tofu Stew"])
        page.search_input.setText("tofu")
        self.assertEqual(names(), ["Tofu Stew"])

    def test_archived_tab_and_notes(self):
        from unittest import mock
        from GUI.pages.my_recipes_page import MyRecipesPage
        from PySide6.QtWidgets import QLabel, QMessageBox
        store = RecipeStore(self.db)
        store.save_own(Meal.from_dict(recipe("Mum's Soup")), notes="Add more ginger")
        page = MyRecipesPage(store)
        self.assertFalse(page.archived_tab.isVisibleTo(page))   # nothing archived yet
        page.open_editor(store.list()[0])
        self.assertEqual(page.editor.notes_input.toPlainText(), "Add more ginger")
        page.open_recipe(store.list()[0])
        texts = [label.text() for label in page.recipe_view.findChildren(QLabel)]
        self.assertIn("Add more ginger", texts)
        with mock.patch.object(QMessageBox, "question",
                               return_value=QMessageBox.StandardButton.Yes):
            page._delete_own(store.list()[0])
        self.assertTrue(page.archived_tab.isVisibleTo(page))
        self.assertIn("(1)", page.archived_tab.text())
        page.archived_tab.click()
        self.assertTrue(page._show_archived)
        page._restore(Meal.from_dict(recipe("Mum's Soup")))
        self.assertEqual([r.name for r in store.list()], ["Mum's Soup"])
        self.assertFalse(page._show_archived)                 # archive empty again

    def test_my_recipes_filters_and_sorting(self):
        from GUI.pages.my_recipes_page import MyRecipesPage

        class Pantry:
            def get_ingredient_names(self):
                return ["tofu"]

        store = RecipeStore(self.db)
        store.record([
            Meal.from_dict(recipe("Quick Tofu", ("tofu",), total_minutes=10)),
            Meal.from_dict(recipe("Slow Curry", ("chicken", "coconut milk"), total_minutes=90,
                                  spice_level=2, advance_prep_minutes=120)),
            Meal.from_dict(recipe("Egg Rice", ("eggs", "rice", "spring onion"),
                                  total_minutes=25))])
        page = MyRecipesPage(store, check=lambda meal: ["too spicy"] if meal.spice_level else [],
                             pantry_manager=Pantry())
        page.all_tab.click()

        def names():
            return [page._list.itemAt(i).widget().findChildren(type(page.count_label))[0]
                    .text() for i in range(page._list.count())
                    if page._list.itemAt(i).widget() is not None]

        self.assertEqual(page._facts["quick tofu"]["pantry"], 1)
        self.assertEqual(page._facts["quick tofu"]["cost"], 0)       # tofu is at home
        self.assertEqual(page._facts["egg rice"]["cost"], 9.0)
        page.time_filter.setCurrentIndex(2)                           # 30 min or less
        self.assertEqual(names(), ["Egg Rice", "Quick Tofu"])
        self.assertEqual(page.filter_status.text(), "Showing 2 of 3")
        page.sort_menu.setCurrentIndex(1)                             # cheapest first
        self.assertEqual(names(), ["Quick Tofu", "Egg Rice"])
        page.clear_filters()
        page.prep_chip.setChecked(True)
        self.assertNotIn("Slow Curry", names())
        page.clear_filters()
        page.fits_chip.setChecked(True)
        self.assertEqual(len(names()), 2)
        page.clear_filters()
        page.pantry_chip.setChecked(True)
        self.assertEqual(names(), ["Quick Tofu"])
        page.clear_filters()
        self.assertEqual(len(names()), 3)
        self.assertFalse(page.clear_filters_button.isVisibleTo(page))


if __name__ == "__main__":
    unittest.main()
