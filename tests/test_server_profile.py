import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from Kitchen.appliance import Appliance
from Kitchen.appliance_lookup import ApplianceLookup
from tests.test_server import ServerTestCase


class KitchenAndDietTests(ServerTestCase):
    def test_appliances_cookware_skill_and_others(self):
        kitchen = self.client.put("/api/kitchen/cooking", json={
            "appliances": ["stovetop", "rice_cooker"], "cookware": ["wok"],
            "max_difficulty": 2}).json()
        self.assertEqual([a["key"] for a in kitchen["appliances"] if a["on"]],
                         ["stovetop", "rice_cooker"])
        self.assertEqual([c["key"] for c in kitchen["cookware"] if c["on"]], ["wok"])
        self.assertEqual(kitchen["skill"], 2)
        self.assertEqual(self.client.put("/api/kitchen/cooking", json={
            "appliances": ["toaster"]}).status_code, 400)

        kitchen = self.client.post("/api/kitchen/others", json={
            "kind": "other_appliance", "name": "bread maker"}).json()
        self.assertEqual([o["name"] for o in kitchen["others"]["other_appliance"]],
                         ["Bread maker"])
        self.assertEqual(kitchen["models"], [])
        repeat = self.client.post("/api/kitchen/others", json={
            "kind": "other_appliance", "name": "Bread Maker"})
        self.assertEqual(repeat.status_code, 400)
        item_id = kitchen["others"]["other_appliance"][0]["id"]
        kitchen = self.client.delete(f"/api/kitchen/appliances/{item_id}").json()
        self.assertEqual(kitchen["others"]["other_appliance"], [])

        # the kitchen now decides which recipes plans use
        summary = self.client.get("/api/summary").json()
        self.assertIn("Stovetop", summary["profile"]["appliance_text"])

    def test_look_up_and_add_an_exact_model(self):
        calls = []

        def ask_ai(prompt):
            calls.append(prompt)
            return ('{"matches": [{"kind": "air_fryer", "brand": "Philips", "model": "HD9252",'
                    ' "best_for": ["air_fry"], "can_do": ["bake"], "found": true}]}')

        self.context.appliance_lookup = ApplianceLookup(self.context.appliance_store, ask_ai)
        self.use_ai(self.ai)
        body = {"kind": "air_fryer", "brand": "Philips", "model": "HD9252"}
        first = self.client.post("/api/kitchen/lookup", json=body).json()
        self.assertTrue(first["used_ai"])
        self.assertEqual(first["matches"][0]["best_for"], ["Air-fry"])
        again = self.client.post("/api/kitchen/lookup", json=body).json()
        self.assertFalse(again["used_ai"])                    # saved: no second AI call
        self.assertTrue(again["can_search_online"])
        self.assertEqual(len(calls), 1)
        kitchen = self.client.post("/api/kitchen/models", json={"index": 0}).json()
        self.assertEqual([m["kind"] for m in kitchen["models"]], ["air_fryer"])
        self.assertEqual(self.client.post("/api/kitchen/models", json={"index": 0})
                         .status_code, 404)

    def test_diet_allergies_restrictions_and_spice(self):
        diet = self.client.get("/api/diet").json()
        self.assertFalse(diet["saved"])
        diet = self.client.put("/api/diet/dietary",
                               json={"dietary_requirements": ["halal", "vegetarian"]}).json()
        self.assertEqual(diet["dietary_requirements"], ["vegetarian", "halal"])
        bad = self.client.put("/api/diet/dietary",
                              json={"dietary_requirements": ["vegan", "vegetarian"]})
        self.assertEqual(bad.status_code, 400)

        diet = self.client.post("/api/diet/allergies", json={"allergy": "prawns"}).json()
        self.assertEqual([a["key"] for a in diet["allergies"]], ["crustaceans"])
        self.assertTrue(diet["allergies"][0]["entries"][0]["examples"])
        search = self.client.get("/api/diet/allergen-search?q=pean").json()
        self.assertEqual(search["matches"][0]["key"], "peanuts")
        diet = self.client.delete("/api/diet/allergies/crustaceans").json()
        self.assertEqual(diet["allergies"], [])

        diet = self.client.post("/api/diet/restrictions", json={
            "name": "No beef", "kind": "diet", "avoid": "beef, beef stock"}).json()
        self.assertEqual(diet["restrictions"][0]["avoid"], ["beef", "beef stock"])
        self.assertEqual(self.client.post("/api/diet/restrictions", json={
            "name": "Empty", "avoid": ""}).status_code, 400)
        diet = self.client.delete("/api/diet/restrictions/no beef").json()
        self.assertEqual(diet["restrictions"], [])

        diet = self.client.put("/api/diet/spice", json={"spice_tolerance": 1}).json()
        self.assertEqual(diet["spice"], 1)
        kitchen = self.client.get("/api/kitchen").json()        # spice kept apart
        self.assertEqual(kitchen["skill"], 3)


if __name__ == "__main__":
    unittest.main()
