
import sqlite3
import os

DB_PATH = "app.db"  # Assuming default SQLite path from common practices in this project

def verify_and_add_column():
    if not os.path.exists(DB_PATH):
        print(f"Database file {DB_PATH} not found. Checking absolute path...")
        # Try to find it in the current directory or parent
        files = [f for f in os.listdir('.') if f.endswith('.db')]
        if "disaster_modular.db" in files:
            db_path = "disaster_modular.db"
        elif files:
            print(f"Found database files: {files}")
            # Use the first one found or specifically 'sql_app.db' if generic
            db_path = files[0]
        else:
            print("No database file found to migrate.")
            return

    conn = sqlite3.connect(db_path if 'db_path' in locals() else DB_PATH)
    cursor = conn.cursor()
    
    print(f"Connected to {DB_PATH}")

    # Check if column exists
    cursor.execute("PRAGMA table_info(disaster_zones)")
    columns = [info[1] for info in cursor.fetchall()]
    
    if "river_id" in columns:
        print("Column 'river_id' already exists in 'disaster_zones'.")
    else:
        print("Column 'river_id' missing. Adding it...")
        try:
            cursor.execute("ALTER TABLE disaster_zones ADD COLUMN river_id INTEGER REFERENCES rivers(id) ON DELETE SET NULL")
            conn.commit()
            print("Successfully added 'river_id' column.")
        except Exception as e:
            print(f"Error adding column: {e}")

    conn.close()

if __name__ == "__main__":
    verify_and_add_column()
