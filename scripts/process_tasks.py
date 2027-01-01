"""Scheduled CLI task: auto-mark absent students after closing time & retry SMS queue.

Run via OS cron / Windows Task Scheduler / PythonAnywhere Scheduled Tasks every 5-15 minutes:
    python scripts/process_tasks.py
"""
import os
import sys
from datetime import datetime
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import Config
from db import db_cursor, get_settings_dict
from services.sms_service import process_sms_queue


def main():
    settings = get_settings_dict()
    try:
        now = datetime.now(ZoneInfo(Config.APP_TIMEZONE))
    except Exception:
        now = datetime.now()

    closing_str = settings.get("closing_time", "10:30")
    ch, cm = map(int, closing_str.split(":")[:2])
    if (now.hour, now.minute) >= (ch, cm):
        today = now.date().isoformat()
        with db_cursor(commit=True) as cur:
            cur.execute("CALL sp_mark_absent_students(%s, %s, @p_count)", (today, None))
            cur.execute("SELECT @p_count AS cnt")
            out = cur.fetchone()
        print(f"[{now:%Y-%m-%d %H:%M}] Auto-absent marked: {out['cnt'] or 0}")
    else:
        print(f"[{now:%Y-%m-%d %H:%M}] Before closing time ({closing_str}); skipping auto-absent.")

    res = process_sms_queue(limit=100, include_failed=True)
    print(f"[{now:%Y-%m-%d %H:%M}] SMS Queue -> processed={res['processed']} sent={res['sent']} failed={res['failed']}")


if __name__ == "__main__":
    main()
