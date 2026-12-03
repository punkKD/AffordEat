import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app_context import build_logic_manager
from meal_plan_service import MealPlanService
from Meals.meal import Meal
from Profile.cooking_preferences import CookingPreferences
from Profile.profile_store import ProfileStore
from Profile.user_profile import UserProfile
from Recipes.recipe_store import RecipeStore
from tests.test_recipes import recipe


class OwnRecipeStoreTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db_name = str(Path(folder.name) / "affordeat")
        self.store = RecipeStore(self.db_name)

    def test_a_new_recipe_is_mine_and_a_favourite(self):
        self.store.save_own(Meal.from_dict(recipe("  Mum's   Fried Rice ")))
        self.assertTrue(self.store.is_own("mum's fried rice"))
        self.assertTrue(self.store.is_saved("Mum's Fried Rice"))
        self.assertEqual(self.store.library_count(), 1)

    def test_editing_a_copy_leaves_the_ai_recipe_alone(self):
        self.store.record([Meal.from_dict(recipe("Egg Rice", spice_level=0))])
        copy = Meal.from_dict(recipe("Egg Rice (my version)", spice_level=2))
        self.store.save_own(copy, based_on="Egg Rice")
        library = {r.name: r for r in self.store.library()}
        self.assertEqual(library["Egg Rice"].spice_level, 0)
        self.assertEqual(library["Egg Rice (my version)"].spice_level, 2)
        self.assertFalse(self.store.is_own("Egg Rice"))
        self.assertTrue(self.store.is_own("Egg Rice (my version)"))

    def test_editing_my_own_recipe_changes_it_and_can_rename_it(self):
        self.store.save_own(Meal.from_dict(recipe("Tofu Stew")))
        self.store.save_own(Meal.from_dict(recipe("Tofu Stew", spice_level=3)),
                            replacing="Tofu Stew")
        self.assertEqual(self.store.library_count(), 1)
        self.store.save_own(Meal.from_dict(recipe("Spicy Tofu Stew", spice_level=3)),
                            replacing="Tofu Stew")
        self.assertEqual([r.name for r in self.store.library()], ["Spicy Tofu Stew"])
        self.assertEqual(self.store.count(), 1)          # still a favourite

    def test_names_must_be_unique(self):
        self.store.record([Meal.from_dict(recipe("Egg Rice"))])
        with self.assertRaisesRegex(ValueError, "already have a recipe"):
            self.store.save_own(Meal.from_dict(recipe("Egg Rice")))
        with self.assertRaises(ValueError):
            self.store.save_own(Meal.from_dict(recipe("   ")))

    def test_the_ai_never_overwrites_my_recipe(self):
        self.store.save_own(Meal.from_dict(recipe("Chicken Rice", spice_level=1)))
        self.store.record([Meal.from_dict(recipe("Chicken Rice", spice_level=3))])
        self.assertEqual(self.store.library()[0].spice_level, 1)
        self.assertTrue(self.store.is_own("Chicken Rice"))

    def test_deleting_my_recipe_archives_it(self):
        self.store.record([Meal.from_dict(recipe("Egg Rice"))])
        self.store.save_own(Meal.from_dict(recipe("Tofu Stew")), notes="  less salt  ")
        self.store.set_rating("Tofu Stew", 1)
        self.assertFalse(self.store.archive_own("Egg Rice"))     # only my own
        self.assertTrue(self.store.archive_own("Tofu Stew"))
        self.assertEqual([r.name for r in self.store.library()], ["Egg Rice"])
        self.assertEqual((self.store.count(), self.store.list()), (0, []))
        self.assertFalse(self.store.is_own("Tofu Stew"))
        self.assertEqual(self.store.ratings(), {})                # plans and the AI skip it
        self.assertEqual([m.name for m, _when in self.store.archived()], ["Tofu Stew"])
        with self.assertRaisesRegex(ValueError, "Archived"):
            self.store.save_own(Meal.from_dict(recipe("Tofu Stew")))
        # restored: favourite, notes and rating as they were
        self.assertTrue(self.store.restore("Tofu Stew"))
        self.assertEqual(self.store.count(), 1)
        self.assertEqual(self.store.notes_for("Tofu Stew"), "less salt")
        self.assertEqual(self.store.rating_for("Tofu Stew"), 1)
        # deleting for good only works from the archive
        self.assertFalse(self.store.delete_forever("Tofu Stew"))
        self.store.archive_own("Tofu Stew")
        self.assertTrue(self.store.delete_forever("Tofu Stew"))
        self.assertEqual((self.store.archived(), self.store.archived_count()), ([], 0))

    def test_notes_only_on_my_recipes(self):
        self.store.record([Meal.from_dict(recipe("Egg Rice"))])
        self.assertEqual(self.store.notes_for("Egg Rice"), "")
        self.store.save_own(Meal.from_dict(recipe("Egg Rice (my version)")),
                            based_on="Egg Rice", notes="Mum's way")
        self.assertEqual(self.store.notes_for("Egg Rice (my version)"), "Mum's way")
        # an edit without notes keeps them; "" clears them
        self.store.save_own(Meal.from_dict(recipe("Egg Rice (my version)")),
                            replacing="Egg Rice (my version)")
        self.assertEqual(self.store.notes_for("Egg Rice (my version)"), "Mum's way")
        self.store.save_own(Meal.from_dict(recipe("Egg Rice (my version)")),
                            replacing="Egg Rice (my version)", notes="")
        self.assertEqual(self.store.notes_for("Egg Rice (my version)"), "")
        with self.assertRaises(ValueError):
            self.store.save_own(Meal.from_dict(recipe("Long")), notes="x" * 1001)


class WarningsTests(unittest.TestCase):
    def test_warnings_name_what_plans_would_skip(self):
        with tempfile.TemporaryDirectory() as folder:
            profiles = ProfileStore(str(Path(folder) / "affordeat"))
            profiles.save(UserProfile([], ["peanuts"], [], CookingPreferences([], 1, 3)))
            service = MealPlanService(None, build_logic_manager(), None, profiles)
            fine = Meal.from_dict(recipe("Egg Rice", ("eggs", "rice")))
            self.assertEqual(service.warnings_for(fine), [])
            satay = Meal.from_dict(recipe("Satay", ("chicken", "satay sauce"), spice_level=3))
            warnings = service.warnings_for(satay)
            self.assertTrue(any("allergic" in w for w in warnings), warnings)
            self.assertTrue(any("spicier" in w for w in warnings), warnings)
            self.assertFalse(any(w[0].isdigit() for w in warnings))


class RecipeEditorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        from GUI.components.recipe_editor import RecipeEditor
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.store = RecipeStore(str(Path(folder.name) / "affordeat"))
        self.editor = RecipeEditor(self.store)
        self.names = []
        self.editor.saved.connect(self.names.append)

    def _rows(self, layout):
        return [layout.itemAt(i).widget() for i in range(layout.count())]

    def test_a_blank_recipe_is_not_saved(self):
        self.editor.edit()
        self.editor._save()
        self.assertEqual(self.names, [])
        self.assertIn("a name", self.editor.error_label.text())

    def test_writing_a_new_recipe(self):
        self.editor.edit()
        self.editor.name_input.setText("Kopi Toast")
        row = self._rows(self.editor._ingredients)[0]
        row.name.setText("Bread")
        row.amount.setText("1 1/2")
        row.unit.setCurrentText("slices")
        row.price.setText("$2.10")
        self._rows(self.editor._steps)[0].text.setPlainText("Toast the bread.")
        self.editor._save()
        self.assertEqual(self.names, ["Kopi Toast"])
        meal = self.store.library()[0]
        self.assertEqual(meal.ingredients[0].quantity, 1.5)
        self.assertEqual(meal.ingredients[0].estimated_price_sgd, 2.1)
        self.assertEqual(meal.steps, ["Toast the bread."])

    def test_a_bad_amount_is_outlined(self):
        self.editor.edit()
        self.editor.name_input.setText("Toast")
        row = self._rows(self.editor._ingredients)[0]
        row.name.setText("Bread")
        row.amount.setText("lots")
        row.price.setText("2")
        self._rows(self.editor._steps)[0].text.setPlainText("Toast it.")
        self.editor._save()
        self.assertEqual(self.names, [])
        self.assertTrue(row.amount.property("invalid"))

    def test_equipment_pills_keep_the_recipes_own_words(self):
        picker = self.editor.equipment_picker
        picker.set_equipment(["wok", "rice cooker", "knife"])
        buttons = {key: button for (_group, key), button in picker._buttons.items()}
        self.assertTrue(buttons["stovetop"].isChecked())
        self.assertTrue(buttons["wok"].isChecked())          # cookware
        self.assertTrue(buttons["rice_cooker"].isChecked())
        self.assertFalse(buttons["oven"].isChecked())
        self.assertEqual(picker.equipment(), ["wok", "rice cooker", "Knife"])
        buttons["wok"].setChecked(False)             # no wok after all
        buttons["stovetop"].setChecked(False)
        buttons["oven"].setChecked(True)
        self.assertEqual(picker.equipment(), ["rice cooker", "oven", "Knife"])
        buttons["baking_tray"].click()               # a tray ticks the oven it goes in
        self.assertTrue(buttons["oven"].isChecked())
        self.assertEqual(picker.equipment(), ["rice cooker", "baking tray", "Knife"])
        picker.other_input.setText("frying pan")     # a known word ticks its pills
        picker._add_other()
        self.assertTrue(buttons["stovetop"].isChecked())
        self.assertTrue(buttons["frying_pan"].isChecked())
        self.assertIn("frying pan", picker.equipment())
        picker.other_input.setText("mortar and pestle")
        picker._add_other()
        self.assertEqual(picker.equipment()[-1], "Mortar and pestle")

    def test_editing_an_ai_recipe_saves_a_copy(self):
        self.store.record([Meal.from_dict(recipe("Egg Rice"))])
        self.editor.edit(self.store.library()[0])
        self.assertEqual(self.editor.name_input.text(), "Egg Rice (my version)")
        steps = self._rows(self.editor._steps)
        steps[1].move_requested.emit(steps[1], -1)          # move the 2nd step up
        self.editor._save()
        library = {r.name: r for r in self.store.library()}
        self.assertEqual(library["Egg Rice (my version)"].steps,
                         ["Stir-fry chicken.", "Cook rice."])
        self.assertEqual(library["Egg Rice"].steps, ["Cook rice.", "Stir-fry chicken."])


if __name__ == "__main__":
    unittest.main()
