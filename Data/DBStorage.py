from contextlib import closing
from Data.DataStorage import DataStorage
import sqlite3

class DBStorage(DataStorage):
    def __init__(self, storage_type: str, db_name: str, table_name: str) -> None:
        super().__init__(storage_type)
        self.db_name = db_name
        self.table_name = table_name

    # C of CRUD
    # returns the new row's id, so other tables can refer to it (e.g. meal_plan_recipes)
    def save_data(self, db_name:str, table_name:str, cols:list[str], rows:list[list[str]]) -> int:
        conn = sqlite3.connect(f'{db_name}.db')
        cursor = conn.cursor()
        
        # Use executemany to batch insert the list
        # The '?' place holders map to the items inside each tuple
        # insert into table_name (col1, col2, col3, ...) values (?, ?, ?, ...)
        query = f"INSERT INTO {table_name} ({', '.join(cols)}) VALUES ({', '.join(['?' for _ in cols])})"
        # cursor.executemany(query, rows)   # if inserting list of lists/tuples [[], []] or [(), ()]
        cursor.execute(query, rows)         # if inserting a single row [] or ()
        row_id = cursor.lastrowid

        conn.commit()
        conn.close()
        print('saved to SQLite')
        return row_id

    # R of CRUD
    def load_data(self, db_name: str, table_name: str) -> dict:
        conn = sqlite3.connect(f'{db_name}.db')
        
        # custom row factory to return dictionary of column names and values
        conn.row_factory = lambda cursor, row: {
            col[0]: row[i] for i, col in enumerate(cursor.description)
            }
        cursor = conn.cursor()
        
        try:
            # Fetch all rows from the table
            cursor.execute(f"SELECT * FROM {table_name}")
            
            # gives a list of dictionaries [dict1, dict2, ...]
            results = cursor.fetchall()
            
            # gives the last dictionary in the list
            item = results[-1]
            
            # remove the first column (id) from the output
            # UPDATED: NEED THE ID COLUMN FOR THE UPDATE FUNCTION, SO COMMENTED OUT THE LINE BELOW
            # del item['id']
            
            conn.close()
            print('loaded data')
            return results[-1]
        
        except Exception as e:
            print(f"Error loading data from {table_name}: {e}")
            conn.close()
            return []

    # R of CRUD, every row (Kah Ding)
    # load_data only returns the latest row, which suits meal plan history,
    # but the pantry and expenses need every row in the table
    def load_all_data(self, db_name: str, table_name: str) -> list[dict]:
        with closing(sqlite3.connect(f'{db_name}.db')) as conn:
            conn.row_factory = lambda cursor, row: {
                col[0]: row[i] for i, col in enumerate(cursor.description)
            }
            cursor = conn.cursor()
            cursor.execute(f"SELECT * FROM {table_name}")
            return cursor.fetchall()   # [] if the table is empty

    # U of CRUD
    def update_data(self, db_name: str, table_name: str, col: str, new_value: str|int, row_id: int) -> None:
        with closing(sqlite3.connect(f'{db_name}.db')) as conn:
            with conn:
                cursor = conn.cursor()
                # Execute the update query with the provided values and row_id
                # CHANGED (Kah Ding): ? placeholders so text values like "kg" or "2026-11-20"
                # work. Putting the value straight into the f-string breaks for any
                # string and allows SQL injection.
                cursor.execute(f"UPDATE {table_name} SET {col} = ? WHERE id = ?", (new_value, row_id))
                if cursor.rowcount == 0:
                    raise ValueError(f"No row with id {row_id} exists in {table_name}.")

    # D of CRUD
    def delete_data(self, db_name: str, table_name: str, row_id: int) -> None:
        with closing(sqlite3.connect(f'{db_name}.db')) as conn:
            with conn:
                cursor = conn.cursor()
                # Execute the delete query with the provided row_id
                # CHANGED (Kah Ding): ? placeholder, same reason as update_data
                cursor.execute(f"DELETE FROM {table_name} WHERE id = ?", (row_id,))
                if cursor.rowcount == 0:
                    raise ValueError(f"No row with id {row_id} exists in {table_name}.")

    