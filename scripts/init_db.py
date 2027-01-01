"""Helper script to initialize the MySQL database schema (and optional seed).

Usage:
    python scripts/init_db.py
    python scripts/init_db.py --with-seed
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from db import get_connection
from config import Config


def execute_sql_file(conn, path):
    """Execute a SQL file that may contain DELIMITER $$ blocks (triggers/procedures)."""
    with open(path, "r", encoding="utf-8") as f:
        sql_text = f.read()

    delimiter = ";"
    buffer = []
    cur = conn.cursor()

    for line in sql_text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("--"):
            continue
        if stripped.upper().startswith("DELIMITER "):
            delimiter = stripped.split(None, 1)[1].strip()
            continue
        # Rewrite hardcoded DB name if user configured a different DB_NAME
        if stripped.upper().startswith("USE ") and Config.DB_NAME != "smart_attendance":
            line = f"USE `{Config.DB_NAME}`;"
        if stripped.upper().startswith("CREATE DATABASE") and Config.DB_NAME != "smart_attendance":
            continue

        buffer.append(line)
        joined = "\n".join(buffer)
        if joined.rstrip().endswith(delimiter):
            statement = joined.rstrip()[:-len(delimiter)].strip()
            if statement:
                cur.execute(statement)
            buffer = []

    conn.commit()
    cur.close()


def main():
    parser = argparse.ArgumentParser(description="Initialize Smart Attendance MySQL database.")
    parser.add_argument("--with-seed", action="store_true", help="Also load sample seed data.")
    parser.add_argument(
        "--if-empty",
        action="store_true",
        help="Only initialize if the 'users' table does not exist yet.",
    )
    args = parser.parse_args()

    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    schema_path = os.path.join(root, "sql", "schema.sql")
    seed_path = os.path.join(root, "sql", "seed.sql")

    conn = get_connection(include_db=False)
    try:
        with conn.cursor() as cur:
            cur.execute(
                f"CREATE DATABASE IF NOT EXISTS `{Config.DB_NAME}` "
                "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
            )
            cur.execute(f"USE `{Config.DB_NAME}`")
            if args.if_empty:
                cur.execute("SHOW TABLES LIKE 'users'")
                if cur.fetchone():
                    print("Database already initialized ('users' table exists). Skipping.")
                    return
        conn.commit()

        print(f"Applying schema: {schema_path} -> DB '{Config.DB_NAME}' ...")
        execute_sql_file(conn, schema_path)
        print("Schema applied successfully!")

        if args.with_seed:
            print(f"Applying seed: {seed_path} ...")
            execute_sql_file(conn, seed_path)
            print("Sample seed applied successfully!")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
