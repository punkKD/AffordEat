import sqlite3
from contextlib import closing


# creates the pantry table if it doesn't exist yet (Kah Ding)
# call once at start-up, before creating the PantryManager,
# e.g. create_pantry_table("affordeat")
def create_pantry_table(db_name: str) -> None:
    # closing(): "with connect()" alone commits but leaves the file open
    with closing(sqlite3.connect(f"{db_name}.db")) as connection:
        cursor = connection.cursor()
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS pantry_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                quantity REAL NOT NULL,
                unit TEXT,
                purchase_date TEXT NOT NULL,
                expiry_date TEXT,
                expiry_notified INTEGER NOT NULL DEFAULT 0,
                household_id INTEGER NOT NULL DEFAULT 1
            );
        """)

        # a pantry table made before expiry_notified existed won't have the column,
        # and CREATE TABLE IF NOT EXISTS doesn't change an existing table, so add it here
        cursor.execute("PRAGMA table_info(pantry_items)")
        columns = [row[1] for row in cursor.fetchall()]
        if "expiry_notified" not in columns:
            cursor.execute(
                "ALTER TABLE pantry_items ADD COLUMN expiry_notified INTEGER NOT NULL DEFAULT 0")
        # each household has its own pantry; the items from before households are
        # household 1's (Accounts/account_store.py)
        if "household_id" not in columns:
            cursor.execute(
                "ALTER TABLE pantry_items ADD COLUMN household_id INTEGER NOT NULL DEFAULT 1")

        connection.commit()
