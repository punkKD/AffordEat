import json
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from server.app import WEB_DIR
from tests.test_server import ServerTestCase


class InstallAsAppTests(ServerTestCase):
    def test_the_manifest_and_its_icons(self):
        response = self.client.get("/manifest.webmanifest")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["content-type"], "application/manifest+json")
        manifest = response.json()
        self.assertEqual(manifest["display"], "standalone")
        purposes = {icon["purpose"] for icon in manifest["icons"]}
        self.assertEqual(purposes, {"any", "maskable"})
        for icon in manifest["icons"]:
            image = self.client.get(icon["src"])
            self.assertEqual((image.status_code, image.headers["content-type"]),
                             (200, "image/png"), icon["src"])

    def test_every_screen_the_service_worker_keeps_exists(self):
        # one missing file makes the whole install step fail, so the app never works offline
        worker = (WEB_DIR / "sw.js").read_text(encoding="utf-8")
        screens = json.loads(re.search(r"const SCREENS = (\[.*?\]);", worker, re.S)
                             .group(1).replace("\n", " "))
        for path in screens:
            self.assertEqual(self.client.get(path).status_code, 200, path)
        # and every script the page loads is kept
        page = (WEB_DIR / "index.html").read_text(encoding="utf-8")
        for script in re.findall(r'<script src="([^"]+)"', page):
            self.assertIn(script, screens)

    def test_the_login_page_works_without_the_token(self):
        self.assertEqual(self.client.get("/sw.js").status_code, 200)
        wrong = self.client.get("/login?token=nope", headers={"x-affordeat-token": ""},
                                follow_redirects=False)
        self.assertEqual(wrong.status_code, 401)
        self.assertIn("Try again", wrong.text)


if __name__ == "__main__":
    unittest.main()
