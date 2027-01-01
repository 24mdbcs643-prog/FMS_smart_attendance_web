"""Pre-flight setup helper invoked by start_app.bat.

1. Ensures .env exists.
2. Tests MySQL connection using .env settings.
3. If DB password fails, prompts once in console and updates .env.
4. If the 'users' table does not exist yet, initializes schema.sql + seed.sql.
"""
import os
import re
import sys
import getpass
import pymysql

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENV_PATH = os.path.join(ROOT, ".env")
ENV_EXAMPLE = os.path.join(ROOT, ".env.example")

sys.path.insert(0, ROOT)


def ensure_env():
    if not os.path.exists(ENV_PATH) and os.path.exists(ENV_EXAMPLE):
        with open(ENV_EXAMPLE, "r", encoding="utf-8") as src, open(ENV_PATH, "w", encoding="utf-8") as dst:
            dst.write(src.read())
        print("[INFO] Created .env from .env.example.")


def read_env_value(key, default=""):
    if not os.path.exists(ENV_PATH):
        return default
    with open(ENV_PATH, "r", encoding="utf-8") as f:
        for line in f:
            if line.strip().startswith(f"{key}="):
                return line.split("=", 1)[1].strip()
    return default


def set_env_value(key, value):
    lines = []
    found = False
    if os.path.exists(ENV_PATH):
        with open(ENV_PATH, "r", encoding="utf-8") as f:
            lines = f.readlines()
    new_lines = []
    for line in lines:
        if re.match(rf"^\s*{re.escape(key)}\s*=", line):
            new_lines.append(f"{key}={value}\n")
            found = True
        else:
            new_lines.append(line)
    if not found:
        new_lines.append(f"{key}={value}\n")
    with open(ENV_PATH, "w", encoding="utf-8") as f:
        f.writelines(new_lines)


def try_connect(host, port, user, password, db_name=None):
    kwargs = dict(host=host, port=port, user=user, password=password, connect_timeout=5, charset="utf8mb4")
    if db_name:
        kwargs["database"] = db_name
    return pymysql.connect(**kwargs)


def main():
    ensure_env()
    host = read_env_value("DB_HOST", "127.0.0.1")
    port = int(read_env_value("DB_PORT", "3306") or "3306")
    user = read_env_value("DB_USER", "root")
    password = read_env_value("DB_PASSWORD", "")
    db_name = read_env_value("DB_NAME", "smart_attendance")

    # 1. Test MySQL credentials (prompt up to 3 times if wrong / placeholder)
    conn = None
    for attempt in range(3):
        try:
            conn = try_connect(host, port, user, password)
            break
        except pymysql.err.OperationalError as exc:
            code = exc.args[0] if exc.args else 0
            if code == 1045:
                print("\n[ACTION NEEDED] MySQL rejected the password in .env for user " + repr(user))
                entered = getpass.getpass("Enter your MySQL root password (hidden, press Enter if blank): ")
                password = entered
                set_env_value("DB_PASSWORD", password)
            elif code == 2003:
                print(f"\n[ERROR] Cannot reach MySQL at {host}:{port}. Make sure MySQL service is running.")
                sys.exit(1)
            else:
                print(f"\n[ERROR] MySQL connection error: {exc}")
                sys.exit(1)

    if conn is None:
        print("\n[ERROR] Could not authenticate to MySQL after 3 attempts.")
        print(f"Please check DB_PASSWORD in {ENV_PATH} and try again.")
        sys.exit(1)

    print(f"[OK] Connected to MySQL ({host}:{port} as {user}).")

    # 2. Check if database & 'users' table already exist
    needs_init = False
    try:
        with conn.cursor() as cur:
            cur.execute(f"SHOW DATABASES LIKE %s", (db_name,))
            if not cur.fetchone():
                needs_init = True
            else:
                cur.execute(f"USE `{db_name}`")
                cur.execute("SHOW TABLES LIKE 'users'")
                if not cur.fetchone():
                    needs_init = True
    finally:
        conn.close()

    if needs_init:
        print(f"[INFO] Database '{db_name}' is not initialized yet. Creating tables, triggers, procedures, and sample data...")
        # Reload config with updated .env password before calling init_db
        os.environ["DB_PASSWORD"] = password
        import scripts.init_db as init_db
        from config import Config
        Config.DB_PASSWORD = password
        Config.DB_HOST = host
        Config.DB_PORT = port
        Config.DB_USER = user
        Config.DB_NAME = db_name
        # Execute schema + seed
        root_conn = init_db.get_connection(include_db=False)
        try:
            with root_conn.cursor() as cur:
                cur.execute(
                    f"CREATE DATABASE IF NOT EXISTS `{db_name}` "
                    "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
                )
                cur.execute(f"USE `{db_name}`")
            root_conn.commit()
            init_db.execute_sql_file(root_conn, os.path.join(ROOT, "sql", "schema.sql"))
            init_db.execute_sql_file(root_conn, os.path.join(ROOT, "sql", "seed.sql"))
            print("[OK] Database initialized successfully!")
        finally:
            root_conn.close()
    else:
        print(f"[OK] Database '{db_name}' is ready.")


if __name__ == "__main__":
    main()
