"""MySQL connection and query helpers using PyMySQL."""
import os
from contextlib import contextmanager
import pymysql
from pymysql.cursors import DictCursor
from config import Config


def get_connection(include_db=True):
    """Create a new MySQL connection."""
    kwargs = {
        "host": Config.DB_HOST,
        "port": Config.DB_PORT,
        "user": Config.DB_USER,
        "password": Config.DB_PASSWORD,
        "charset": "utf8mb4",
        "cursorclass": DictCursor,
        "autocommit": False,
        "connect_timeout": 10,
    }
    if include_db:
        kwargs["database"] = Config.DB_NAME
    if Config.DB_SSL_CA:
        kwargs["ssl"] = {"ca": Config.DB_SSL_CA}
    elif Config.DB_HOST not in ("127.0.0.1", "localhost") and (
        Config.DB_PORT == 4000 or "tidbcloud.com" in Config.DB_HOST
    ):
        # TiDB Cloud Serverless requires TLS; use system CA bundle if available
        system_ca = "/etc/ssl/certs/ca-certificates.crt"
        kwargs["ssl"] = {"ca": system_ca} if os.path.exists(system_ca) else {"ssl": True}
    return pymysql.connect(**kwargs)


@contextmanager
def db_cursor(commit=False):
    """Context manager yielding a DictCursor and ensuring clean close/rollback."""
    conn = get_connection()
    cur = conn.cursor()
    try:
        yield cur
        if commit:
            conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


def query_all(sql, params=None):
    """Execute a SELECT and return all rows as dicts."""
    with db_cursor() as cur:
        cur.execute(sql, params or ())
        return cur.fetchall()


def query_one(sql, params=None):
    """Execute a SELECT and return a single row dict or None."""
    with db_cursor() as cur:
        cur.execute(sql, params or ())
        return cur.fetchone()


def execute(sql, params=None):
    """Execute INSERT/UPDATE/DELETE and return (lastrowid, rowcount)."""
    with db_cursor(commit=True) as cur:
        cur.execute(sql, params or ())
        return cur.lastrowid, cur.rowcount


def get_settings_dict():
    """Fetch all rows from the settings table as a Python dict."""
    rows = query_all("SELECT setting_key, setting_value FROM settings")
    defaults = {
        "school_name": "FMS Group of Colleges",
        "school_start_time": "08:00",
        "closing_time": "10:30",
        "sms_sender_number": "03422505699",
        "sms_enabled": "1",
    }
    for row in rows:
        defaults[row["setting_key"]] = row["setting_value"]
    return defaults
