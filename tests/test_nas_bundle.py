import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent


class NasBundleTests(unittest.TestCase):
    def test_the_folder_has_what_the_server_needs(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "nas"
            done = subprocess.run(
                [sys.executable, str(PROJECT / "tools" / "make_nas_bundle.py"),
                 "--out", str(out), "--no-data"],
                capture_output=True, text=True, env={**os.environ, "PYTHONIOENCODING": "utf-8"})
            self.assertEqual(done.returncode, 0, done.stderr)
            for name in ("docker-compose.yml", "Dockerfile.server", "requirements-server.txt",
                         "ai_providers.toml", "server/app.py", "web/sw.js", ".env",
                         "NAS-SETUP.txt", "docker/tailscale-serve.json", "Data/DataManager.py"):
                self.assertTrue((out / name).exists(), name)
            self.assertFalse((out / "GUI").exists())
            # the database folder must not clash with the Data code folder on Windows
            compose = (out / "docker-compose.yml").read_text(encoding="utf-8")
            self.assertIn("./nas-data:/data", compose)
            self.assertTrue((out / "nas-data").is_dir())
            self.assertEqual(list((out / "nas-data").iterdir()), [])
            env = (out / ".env").read_text(encoding="utf-8")
            self.assertIn("AFFORDEAT_PUBLIC_URL=", env)
            self.assertIn("TS_AUTHKEY=", env)


if __name__ == "__main__":
    unittest.main()
