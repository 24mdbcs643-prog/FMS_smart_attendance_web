"""Role-aware dashboard route."""
from datetime import datetime
from zoneinfo import ZoneInfo
from flask import Blueprint, render_template
from config import Config
from db import query_one, query_all, get_settings_dict
from auth import login_required, get_current_user, get_accessible_classes

dashboard_bp = Blueprint("dashboard", __name__)


def _today_local():
    try:
        return datetime.now(ZoneInfo(Config.APP_TIMEZONE)).date()
    except Exception:
        return datetime.now().date()


@dashboard_bp.route("/dashboard")
@login_required
def index():
    user = get_current_user()
    today = _today_local()
    settings = get_settings_dict()
    accessible_classes = get_accessible_classes(user)
    class_ids = [c["id"] for c in accessible_classes]

    stats = {
        "total_students": 0,
        "present_today": 0,
        "late_today": 0,
        "absent_today": 0,
        "unmarked_today": 0,
        "total_classes": len(accessible_classes),
    }

    if class_ids:
        placeholders = ",".join(["%s"] * len(class_ids))
        row_s = query_one(
            f"SELECT COUNT(*) AS cnt FROM students WHERE is_active = 1 AND class_id IN ({placeholders})",
            tuple(class_ids),
        )
        stats["total_students"] = row_s["cnt"] if row_s else 0

        row_a = query_one(
            f"""
            SELECT
                SUM(CASE WHEN a.status = 'present' THEN 1 ELSE 0 END) AS present_cnt,
                SUM(CASE WHEN a.status = 'late' THEN 1 ELSE 0 END) AS late_cnt,
                SUM(CASE WHEN a.status = 'absent' THEN 1 ELSE 0 END) AS absent_cnt
            FROM attendance a
            INNER JOIN students s ON s.id = a.student_id
            WHERE a.attendance_date = %s AND s.class_id IN ({placeholders})
            """,
            (today, *class_ids),
        )
        if row_a:
            stats["present_today"] = int(row_a["present_cnt"] or 0)
            stats["late_today"] = int(row_a["late_cnt"] or 0)
            stats["absent_today"] = int(row_a["absent_cnt"] or 0)
        marked = stats["present_today"] + stats["late_today"] + stats["absent_today"]
        stats["unmarked_today"] = max(0, stats["total_students"] - marked)

    sms_stats = None
    if user["role"] in ("admin", "principal"):
        try:
            sms_stats = query_one("SELECT * FROM vw_sms_queue_summary")
        except Exception:
            try:
                sms_stats = query_one(
                    """
                    SELECT
                        SUM(CASE WHEN status = 'pending' THEN 1 ELSE 0 END) AS pending_count,
                        SUM(CASE WHEN status = 'sent' THEN 1 ELSE 0 END) AS sent_count,
                        SUM(CASE WHEN status = 'failed' THEN 1 ELSE 0 END) AS failed_count,
                        COUNT(*) AS total_count
                    FROM sms_queue
                    """
                )
            except Exception:
                sms_stats = {"pending_count": 0, "sent_count": 0, "failed_count": 0, "total_count": 0}

    recent_logs = []
    if user["role"] == "admin":
        recent_logs = query_all(
            "SELECT * FROM activity_logs ORDER BY created_at DESC LIMIT 8"
        )

    upcoming_events = []
    if class_ids:
        placeholders = ",".join(["%s"] * len(class_ids))
        upcoming_events = query_all(
            f"""
            SELECT ac.*, c.class_name, c.section
            FROM academic_calendar ac
            INNER JOIN classes c ON c.id = ac.class_id
            WHERE ac.event_date >= %s AND ac.class_id IN ({placeholders})
            ORDER BY ac.event_date ASC, ac.event_time ASC
            LIMIT 6
            """,
            (today, *class_ids),
        )

    return render_template(
        "dashboard.html",
        today=today,
        stats=stats,
        sms_stats=sms_stats,
        settings=settings,
        accessible_classes=accessible_classes,
        upcoming_events=upcoming_events,
        recent_logs=recent_logs,
    )
