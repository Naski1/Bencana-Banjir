import sqlite3
import os

db_path = r'e:\ondisia\Aplikasi Bencana Banjir\backend\disaster_modular.db'

try:
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    print(f"Checking database at: {db_path}")
    
    cursor.execute("SELECT name, description, risk_level FROM disaster_zones")
    rows = cursor.fetchall()
    
    if not rows:
        print("No zones found in database.")
    else:
        print(f"Found {len(rows)} zones:")
        for row in rows:
            print(f"- Name: {row[0]}")
            print(f"  Description: {row[1]}")
            print(f"  Risk: {row[2]}")
            print("-" * 20)
            
    conn.close()

except Exception as e:
    print(f"Error: {e}")
