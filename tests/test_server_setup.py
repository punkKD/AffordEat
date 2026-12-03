import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tests.test_server import ServerTestCase


class GettingStartedTests(ServerTestCase):
    def steps(self):
        setup = self.client.get("/api/setup").json()
        return setup["needed"], {step["id"]: step["has_data"] for step in setup["steps"]}

    def test_first_run_until_finished(self):
        self.assertTrue(self.client.get("/api/summary").json()["setup_needed"])
        needed, done = self.steps()
        self.assertTrue(needed)
        self.assertEqual(done, {"profile": False, "kitchen": False, "my_pantry": False})
        setup = self.client.get("/api/setup").json()
        self.assertEqual([s["link"] for s in setup["steps"]], ["#/diet", "#/kitchen", "#/pantry"])

        # steps count as done once they hold something
        self.client.post("/api/pantry", json={"name": "rice", "quantity": 1})
        self.client.put("/api/kitchen/cooking", json={"appliances": ["stovetop"]})
        _needed, done = self.steps()
        self.assertEqual(done, {"profile": False, "kitchen": True, "my_pantry": True})

        self.assertEqual(self.client.post("/api/setup/finish").json(), {"needed": False})
        self.assertFalse(self.client.get("/api/summary").json()["setup_needed"])
        self.assertFalse(self.steps()[0])
        # finishing again keeps what was set up
        self.client.post("/api/setup/finish")
        self.assertIn("Stovetop", self.client.get("/api/summary").json()["profile"]["appliance_text"])


if __name__ == "__main__":
    unittest.main()
