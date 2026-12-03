import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient

from app_context import PROJECT_DIR, AppPaths, build_app_context
from meal_plan_service import MealPlanService
from Meals.meal import Meal
from server.app import TOKEN_HEADER, create_app
from tests.test_recipes import recipe

TOKEN = "test-token"


# answers like the AI would, without calling one (and without spending credits)
class FakeAI:
    def __init__(self, meals=None, error=None):
        self.meals = meals if meals is not None else [
            recipe("Egg Rice", ("eggs", "rice")), recipe("Tofu Stew", ("tofu", "carrot")),
            recipe("Fish Soup", ("fish", "ginger")), recipe("Bean Curry", ("beans", "onion"))]
        self.error = error
        self.calls = 0

    def generate_meal_plan(self, _information, on_switch=None):
        self.calls += 1
        if self.error:
            raise RuntimeError(self.error)
        if on_switch:
            on_switch("First AI", "Second AI")
        return {"meals": self.meals}

    def close(self):
        pass


# a server on an empty database in a temporary folder, with a fake AI
class ServerTestCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        data = Path(folder.name)
        paths = AppPaths(data, data / "scans", PROJECT_DIR / "ai_providers.toml")
        self.context = build_app_context(paths, env={})
        self.ai = FakeAI()
        self.use_ai(self.ai)

    def use_ai(self, ai):
        c = self.context
        c.meal_plan_service = MealPlanService(ai, c.logic_manager, c.data_manager,
                                              c.profile_store, c.recipe_store,
                                              c.appliance_store, c.price_store)
        # the job runs straight away in tests instead of in a thread
        self.client = TestClient(create_app(c, token=TOKEN, run_job=lambda work: work()),
                                 headers={TOKEN_HEADER: TOKEN})

    def make_plan(self, **body):
        response = self.client.post("/api/plan/jobs", json={
            "budget": 40, "number_of_meals": 2, **body})
        self.assertEqual(response.status_code, 202, response.text)
        job = self.client.get(f"/api/plan/jobs/{response.json()['id']}").json()
        return job


class ServerTests(ServerTestCase):
    def test_token_is_needed(self):
        anonymous = TestClient(self.client.app)
        self.assertEqual(anonymous.get("/api/summary").status_code, 401)
        self.assertEqual(anonymous.get("/login?token=wrong", follow_redirects=False)
                         .status_code, 401)
        response = anonymous.get(f"/login?token={TOKEN}", follow_redirects=False)
        self.assertEqual(response.status_code, 303)
        self.assertEqual(anonymous.get("/api/summary").status_code, 200)   # cookie kept

    def test_ai_plan_swap_tick_save_and_finish(self):
        job = self.make_plan(budget_mode="best_value")
        self.assertEqual(job["status"], "done")
        draft = job["draft"]
        self.assertEqual(len(draft["meals"]), 2)
        self.assertFalse(draft["saved"])
        self.assertEqual(draft["spending_limit"], 44.0)
        self.assertEqual(draft["spare_count"], 2)

        first = draft["meals"][0]["name"]
        swapped = self.client.post("/api/plan/draft/swap", json={"meal_index": 0}).json()
        self.assertNotEqual(swapped["meals"][0]["name"], first)

        item = swapped["shopping_list"][0]["name"]
        ticked = self.client.post("/api/plan/draft/bought",
                                  json={"name": item, "bought": True}).json()
        self.assertEqual(ticked["bought_count"], 1)
        pantry = self.client.get("/api/pantry").json()["items"]
        self.assertEqual([(i["name"], i["unit"]) for i in pantry], [(item, "pack")])

        saved = self.client.post("/api/plan/draft/save").json()
        self.assertTrue(saved["saved"])
        plans = self.client.get("/api/plan").json()
        self.assertIsNone(plans["draft"])
        self.assertEqual(plans["current"]["bought_count"], 1)

        # a restarted server finds the same plan and ticks in the database
        self.use_ai(self.ai)
        current = self.client.get("/api/plan").json()["current"]
        self.assertEqual(current["id"], saved["id"])
        self.assertEqual(current["bought_count"], 1)
        untick = self.client.post("/api/plan/current/bought",
                                  json={"name": item, "bought": False}).json()
        self.assertEqual(untick["bought_count"], 0)
        self.assertEqual(self.client.get("/api/pantry").json()["items"], [])

        summary = self.client.get("/api/summary").json()
        self.assertEqual(summary["current"]["meal_count"], 2)
        self.assertEqual(summary["recipe_count"], 4)          # all kept in My Recipes

        self.assertEqual(self.client.post("/api/plan/current/finish").status_code, 204)
        self.assertIsNone(self.client.get("/api/plan").json()["current"])
        self.assertEqual(self.client.post("/api/plan/current/finish").status_code, 404)

    def test_correcting_a_price_updates_the_open_plans(self):
        self.make_plan()
        draft = self.client.get("/api/plan").json()["draft"]
        item = draft["shopping_list"][0]
        self.assertIsNone(item["my_price"])
        total_before = draft["total"]
        info = self.client.get(f"/api/prices/{item['name']}").json()
        self.assertIsNone(info["mine"])
        self.assertIn("FairPrice", info["stores"])

        saved = self.client.post("/api/prices", json={
            "ingredient": item["name"], "price": 1.0, "store": "Sheng Siong",
            "channel": "in_store", "product": "Cheap pack"}).json()
        self.assertEqual(saved["mine"]["where"], "Sheng Siong, in store")
        draft = self.client.get("/api/plan").json()["draft"]
        first = draft["shopping_list"][0]
        self.assertEqual((first["estimated_price_sgd"], first["product"]), (1.0, "Cheap pack"))
        self.assertEqual(first["my_price"]["price"], 1.0)
        self.assertAlmostEqual(draft["total"], total_before - 2.0)   # was 3.00, now 1.00

        self.client.post("/api/plan/draft/save")
        self.client.post("/api/prices", json={"ingredient": item["name"], "price": 2.5,
                                              "store": "Giant", "channel": "online"})
        self.use_ai(self.ai)                                    # a restart keeps the price
        current = self.client.get("/api/plan").json()["current"]
        self.assertEqual(current["shopping_list"][0]["estimated_price_sgd"], 2.5)

        self.assertEqual(self.client.post("/api/prices", json={
            "ingredient": item["name"], "price": 0, "store": "Giant"}).status_code, 400)
        self.assertEqual(self.client.delete(f"/api/prices/{item['name']}").status_code, 204)
        self.assertEqual(self.client.delete(f"/api/prices/{item['name']}").status_code, 404)

    def test_past_plans_can_be_used_again(self):
        self.make_plan()
        first = self.client.post("/api/plan/draft/save").json()
        self.client.post("/api/plan/current/finish")
        history = self.client.get("/api/history").json()["plans"]
        self.assertEqual([(p["id"], p["status"]) for p in history], [(first["id"], "completed")])
        seen = self.client.get(f"/api/history/{first['id']}").json()
        self.assertEqual((seen["status"], len(seen["meals"])), ("completed", 2))
        self.assertIsNone(self.client.get("/api/plan").json()["current"])

        again = self.client.post(f"/api/history/{first['id']}/reuse").json()
        self.assertNotEqual(again["id"], first["id"])
        self.assertEqual(again["bought_count"], 0)
        self.assertEqual(self.client.get("/api/plan").json()["current"]["id"], again["id"])
        self.assertEqual(self.client.get("/api/history/999").status_code, 404)
        self.assertEqual(self.client.post("/api/history/999/reuse").status_code, 404)

    def test_failed_ai_is_reported(self):
        self.use_ai(FakeAI(error="No AI provider is configured."))
        job = self.make_plan()
        self.assertEqual(job["status"], "failed")
        self.assertIn("No AI provider", job["error"])
        self.assertIsNone(job["draft"])

    def test_bad_requests_say_why(self):
        response = self.client.post("/api/plan/jobs", json={"budget": 2, "number_of_meals": 2})
        self.assertEqual(response.status_code, 400)
        self.assertIn("at least $5", response.json()["detail"])
        response = self.client.post("/api/plan/jobs", json={
            "budget": 20, "number_of_meals": 2, "budget_mode": "lavish"})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.ai.calls, 0)
        self.assertEqual(self.client.post("/api/plan/draft/swap",
                                          json={"meal_index": 0}).status_code, 404)

    def test_pantry_items_go_to_the_ai_with_their_expiry(self):
        self.client.post("/api/pantry", json={"name": "Tofu", "quantity": 2, "unit": "pcs",
                                              "expiry_date": "2030-01-05"})
        seen = {}
        original = self.context.meal_plan_service.generate_plan

        def spy(request, **kwargs):
            seen["ingredients"] = request.ingredients_at_home
            seen["expiry"] = request.pantry_expiry_dates
            return original(request, **kwargs)

        self.context.meal_plan_service.generate_plan = spy
        self.make_plan(ingredients=["rice", "tofu "], pantry_items=["tofu"])
        self.assertEqual(seen["ingredients"], ["rice", "tofu"])
        self.assertEqual(str(seen["expiry"]["tofu"]), "2030-01-05")

    def test_recipes_and_plan_without_ai(self):
        self.context.recipe_store.record([Meal.from_dict(recipe(name)) for name in
                                          ("Egg Rice", "Tofu Stew", "Hot Curry")])
        self.client.post("/api/pantry", json={"name": "rice", "quantity": 1, "unit": "kg"})
        listed = self.client.get("/api/recipes").json()["recipes"]
        self.assertEqual([r["name"] for r in listed], ["Egg Rice", "Hot Curry", "Tofu Stew"])
        self.assertEqual(listed[0]["facts"]["pantry"], 1)
        self.assertEqual(listed[0]["facts"]["cost"], 3.0)       # rice is at home

        self.assertEqual(self.client.put("/api/recipes/egg rice/favourite").status_code, 204)
        detail = self.client.get("/api/recipes/Egg Rice").json()
        self.assertTrue(detail["favourite"])
        self.assertEqual(detail["difficulty_label"], "Easy")
        self.assertEqual(self.client.get("/api/recipes/Nope").status_code, 404)

        plan = self.client.post("/api/plan/from-recipes",
                                json={"budget": 30, "number_of_meals": 2}).json()
        self.assertEqual(len(plan["meals"]), 2)
        self.assertEqual(plan["meals_asked"], 2)
        self.assertEqual(self.ai.calls, 0)

    def test_pantry_edit_and_remove(self):
        items = self.client.post("/api/pantry", json={"name": "eggs", "quantity": 1,
                                                      "unit": "l"}).json()["items"]
        item_id = items[0]["id"]
        self.assertIsNotNone(items[0]["expiry_date"])           # estimated shelf life
        items = self.client.patch(f"/api/pantry/{item_id}",
                                  json={"quantity": 500, "unit": "ml",
                                        "clear_expiry": True}).json()["items"]
        self.assertEqual((items[0]["quantity"], items[0]["unit"], items[0]["expiry_date"]),
                         (500, "ml", None))
        self.assertEqual(self.client.post("/api/pantry", json={"name": "x", "quantity": 0})
                         .status_code, 422)
        self.assertEqual(self.client.delete(f"/api/pantry/{item_id}").json()["items"], [])
        self.assertEqual(self.client.delete(f"/api/pantry/{item_id}").status_code, 404)


if __name__ == "__main__":
    unittest.main()
