import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from Meals.meal import Meal
from Recipes.recipe_edit import build_meal, join_equipment, split_equipment
from tests.test_recipes import recipe
from tests.test_server import ServerTestCase


def typed(editor, **changes):
    body = {"original": editor["original"], **editor["recipe"],
            **{key: editor["equipment"][key] for key in ("ticked", "others", "words")}}
    body.update(changes)
    return body


class RecipeEditTests(unittest.TestCase):
    def test_equipment_keeps_the_recipes_own_words(self):
        words, ticked, others = split_equipment(["wok", "rice cooker", "knife", "Knife"])
        self.assertIn(("cookware", "wok"), ticked)
        self.assertEqual(others, ["Knife"])
        self.assertEqual(join_equipment(words, ticked, others), ["wok", "rice cooker", "Knife"])
        # unticking the wok pill drops "wok"; a newly ticked pill gets its usual name
        ticked.discard(("cookware", "wok"))
        ticked.add(("cookware", "pot"))
        self.assertEqual(join_equipment(words, ticked, []), ["rice cooker", "pot"])

    def test_every_problem_is_named(self):
        with self.assertRaises(ValueError) as caught:
            build_meal({"name": " ", "ingredients": [
                {"name": "rice", "amount": "2", "price": ""},
                {"name": "", "amount": "", "price": ""}], "steps": [" "]}, [])
        self.assertEqual(str(caught.exception),
                         "Please add a name, ingredient 1's price, at least one step.")
        meal = build_meal({"name": "Rice", "servings": 40, "ingredients": [
            {"name": " Jasmine  Rice", "amount": "1 1/2", "unit": "cup", "price": "$3.2"}],
            "steps": ["Cook it."]}, ["pot"])
        self.assertEqual((meal.servings, meal.ingredients[0].name,
                          meal.ingredients[0].quantity, meal.ingredients[0].estimated_price_sgd),
                         (12, "jasmine rice", 1.5, 3.2))


class PhoneRecipeEditorTests(ServerTestCase):
    def setUp(self):
        super().setUp()
        self.context.recipe_store.record([Meal.from_dict(recipe("Egg Rice", ("eggs", "rice")))])

    def test_a_new_recipe(self):
        editor = self.client.get("/api/recipe-editor").json()
        self.assertEqual(editor["mode"], "new")
        self.assertIn({"id": "appliance:oven", "name": "Oven"}, editor["options"]["appliances"])
        wok = next(c for c in editor["options"]["cookware"] if c["id"] == "cookware:wok")
        self.assertIn("appliance:stovetop", wok["needs"])

        bad = self.client.post("/api/recipes/own", json=typed(editor))
        self.assertEqual(bad.status_code, 400)
        self.assertIn("a name", bad.json()["detail"])
        saved = self.client.post("/api/recipes/own", json=typed(
            editor, name="Toast", ingredients=[{"name": "bread", "amount": "2", "unit": "slices",
                                                "price": "2.50"}],
            steps=["Toast the bread."], others=["Toaster"])).json()
        self.assertEqual((saved["saved"], saved["name"]), (True, "Toast"))
        toast = self.client.get("/api/recipes/Toast").json()
        self.assertTrue(toast["own"] and toast["favourite"])
        self.assertEqual(toast["equipment"], ["Toaster"])
        same = self.client.post("/api/recipes/own", json=typed(
            editor, name="toast", ingredients=[{"name": "jam", "amount": "1", "price": "3"}],
            steps=["Spread."]))
        self.assertEqual(same.status_code, 400)          # the name is taken

    def test_your_version_of_an_ai_recipe_leaves_it_alone(self):
        editor = self.client.get("/api/recipe-editor", params={"name": "egg rice"}).json()
        self.assertEqual((editor["mode"], editor["recipe"]["name"]),
                         ("copy", "Egg Rice (my version)"))
        self.assertEqual(editor["recipe"]["ingredients"][0]["amount"], "150")
        self.assertIn("cookware:wok", editor["equipment"]["ticked"])

        saved = self.client.post("/api/recipes/own", json=typed(editor, servings=2)).json()
        self.assertTrue(saved["saved"])
        mine = self.client.get("/api/recipes/Egg Rice (my version)").json()
        self.assertEqual((mine["own"], mine["servings"], mine["equipment"]),
                         (True, 2, ["wok", "rice cooker"]))
        self.assertFalse(self.client.get("/api/recipes/Egg Rice").json()["own"])

        # editing your own changes it in place, even when renamed
        editor = self.client.get("/api/recipe-editor",
                                 params={"name": "Egg Rice (my version)"}).json()
        self.assertEqual(editor["mode"], "own")
        self.client.post("/api/recipes/own", json=typed(editor, name="Mum's Egg Rice",
                                                        notes="Less salt next time"))
        self.assertEqual(self.client.get("/api/recipes/Egg Rice (my version)").status_code, 404)
        self.assertEqual(self.client.get("/api/recipes/Mum's Egg Rice").json()["notes"],
                         "Less salt next time")
        again = self.client.get("/api/recipe-editor", params={"name": "Mum's Egg Rice"}).json()
        self.assertEqual(again["recipe"]["notes"], "Less salt next time")
        self.assertEqual(self.client.get("/api/recipe-editor",
                                         params={"name": "Egg Rice"}).json()["recipe"]["notes"], "")

        # deleting moves it to Archived; restore or delete it for good from there
        self.assertEqual(self.client.delete("/api/recipes/Mum's Egg Rice/own").status_code, 204)
        self.assertEqual(self.client.delete("/api/recipes/Egg Rice/own").status_code, 404)
        self.assertEqual(self.client.get("/api/recipes/Mum's Egg Rice").status_code, 404)
        self.assertEqual(self.client.get("/api/recipes").json()["archived_count"], 1)
        archived = self.client.get("/api/archived-recipes").json()["recipes"]
        self.assertEqual([r["name"] for r in archived], ["Mum's Egg Rice"])
        self.assertEqual(self.client.post(
            "/api/archived-recipes/Mum's Egg Rice/restore").status_code, 204)
        self.assertEqual(self.client.get("/api/recipes/Mum's Egg Rice").json()["notes"],
                         "Less salt next time")
        self.assertEqual(self.client.delete("/api/archived-recipes/Mum's Egg Rice").status_code,
                         404)                                    # not archived now
        self.client.delete("/api/recipes/Mum's Egg Rice/own")
        self.assertEqual(self.client.delete("/api/archived-recipes/Mum's Egg Rice").status_code,
                         204)
        self.assertEqual(self.client.get("/api/archived-recipes").json()["recipes"], [])

    def test_it_warns_when_plans_would_skip_it(self):
        self.client.put("/api/kitchen/cooking", json={"appliances": ["oven"]})
        editor = self.client.get("/api/recipe-editor", params={"name": "Egg Rice"}).json()
        first = self.client.post("/api/recipes/own", json=typed(editor)).json()
        self.assertFalse(first["saved"])
        self.assertTrue(first["warnings"])
        self.assertEqual(self.client.get("/api/recipes/Egg Rice (my version)").status_code, 404)
        anyway = self.client.post("/api/recipes/own", json=typed(editor, save_anyway=True)).json()
        self.assertTrue(anyway["saved"])

    def test_typed_equipment(self):
        claypot = self.client.post("/api/recipe-editor/equipment", json={"item": " claypot "}).json()
        self.assertEqual(claypot["word"], "claypot")
        self.assertIn("cookware:claypot", claypot["needs"])
        knife = self.client.post("/api/recipe-editor/equipment", json={"item": "knife"}).json()
        self.assertEqual(knife["needs"], [])


if __name__ == "__main__":
    unittest.main()
