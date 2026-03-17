"""
Migration script: Add impact_radius_km column to disaster_zones and field_reports tables.
"""
import sqlite3
import os

DB_PATH = os.path.join(os.path.dirname(__file__), "disaster.db")
DB_MODULAR_PATH = os.path.join(os.path.dirname(__file__), "disaster_modular.db")


def add_column_if_not_exists(cursor, table, column, col_type, default=None):
    """Add a column to a table if it doesn't already exist."""
    cursor.execute(f"PRAGMA table_info({table})")
    columns = [row[1] for row in cursor.fetchall()]
    if column not in columns:
        default_clause = f" DEFAULT {default}" if default is not None else ""
        cursor.execute(f"ALTER TABLE {table} ADD COLUMN {column} {col_type}{default_clause}")
        print(f"  [OK] Added column '{column}' to '{table}'")
    else:
        print(f"  [SKIP] Column '{column}' already exists in '{table}'")


def migrate(db_path):
    if not os.path.exists(db_path):
        print(f"[WARN] Database not found: {db_path}, skipping.")
        return

    print(f"\nMigrating: {db_path}")
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    # Add impact_radius_km to disaster_zones (default 5.0 km)
    add_column_if_not_exists(cursor, "disaster_zones", "impact_radius_km", "REAL", 5.0)

    # Add impact_radius_km to field_reports (no default)
    add_column_if_not_exists(cursor, "field_reports", "impact_radius_km", "REAL", "NULL")

    conn.commit()
    conn.close()
    print(f"[DONE] Migration complete for: {db_path}")


if __name__ == "__main__":
    migrate(DB_PATH)
    migrate(DB_MODULAR_PATH)
    print("\n[ALL DONE] All migrations complete!")
