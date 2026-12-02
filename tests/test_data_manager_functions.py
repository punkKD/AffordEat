import os
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from Data.DBStorage import DBStorage


class DBStorageTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_name = str(Path(self.temp_dir.name) / "storage")
        connection = sqlite3.connect(f"{self.db_name}.db")
        try:
            connection.execute(
                "CREATE TABLE pantry_items (id INTEGER PRIMARY KEY, name TEXT NOT NULL)"
            )
            connection.commit()
        finally:
            connection.close()
        self.storage = DBStorage("sqlite", self.db_name, "pantry_items")

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_create_read_update_and_delete(self):
        self.storage.save_data(self.db_name, "pantry_items", ["name"], ["rice"])
        row = self.storage.load_all_data(self.db_name, "pantry_items")[0]
        self.assertEqual(row["name"], "rice")

        self.storage.update_data(self.db_name, "pantry_items", "name", "brown rice", row["id"])
        row = self.storage.load_all_data(self.db_name, "pantry_items")[0]
        self.assertEqual(row["name"], "brown rice")

        self.storage.delete_data(self.db_name, "pantry_items", row["id"])
        self.assertEqual(self.storage.load_all_data(self.db_name, "pantry_items"), [])


if __name__ == "__main__":
    unittest.main()
