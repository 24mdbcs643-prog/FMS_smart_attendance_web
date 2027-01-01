"""Attendance scanning (QR camera & manual roll number), daily log, and auto-absent trigger.

Calls MySQL stored procedures:
- sp_mark_attendance (present/late based on settings.school_start_time; once per day)
- sp_mark_absent_students (marks all unmarked active students absent; trigger queues SMS)
"""
from datetime import datetime
from zoneinfo import ZoneInfo
from flask import Blueprint, render_template, request, jsonify, redirect, url_for, flash, abort
from config import Config
from db import db_cursor, query_all, query_one, get_settings_dict
from auth import (
    login_required, roles_required, get_current_user,
    get_accessible_classes, can_access_class, log_activity
)
from services.sms_service import try_send_latest_for_attendance, process_sms_queue

attendance_bp = Blueprint("attendance", __name__, url_prefix="/attendance")


def _now_local():
    try:
        return datetime.now(ZoneInfo(Config.APP_TIMEZONE))
    except Exception:
        return datetime.now()


@attendance_bp.route("/scan")
@login_required
def scan_page():
    user = get_current_user()
    settings = get_settings_dict()
    accessible_classes = get_accessible_classes(user)
    today = _now_local().date()
    class_ids = [c["id"] for c in accessible_classes]

    recent_scans = []
    if class_ids:
        placeholders = ",".join(["%s"] * len(class_ids))
        recent_scans = query_all(
            f"""
            SELECT * FROM vw_attendance_details
            WHERE attendance_date = %s AND class_id IN ({placeholders})
            ORDER BY created_at DESC
            LIMIT 20
            """,
            (today, *class_ids),
        )

    return render_template(
        "attendance/scan.html",
        settings=settings,
        today=today,
        recent_scans=recent_scans,
    )


@attendance_bp.route("/api/mark", methods=["POST"])
@login_required
def api_mark_attendance():
    """Mark attendance via QR code token OR manual roll number."""
    user = get_current_user()
    data = request.get_json(silent=True) or request.form
    code = (data.get("code") or "").strip()
    method = (data.get("method") or "qr").strip().lower()
    if method not in ("qr", "manual"):
        method = "manual"

    if not code:
        return jsonify({"ok": False, "status": "error", "message": "Please scan a QR code or enter a roll number."}), 400

    # Match by QR token or Roll Number (case-insensitive)
    student = query_one(
        """
        SELECT s.*, c.class_name, c.section
        FROM students s
        INNER JOIN classes c ON c.id = s.class_id
        WHERE s.is_active = 1
          AND (UPPER(s.qr_code) = UPPER(%s) OR UPPER(s.roll_number) = UPPER(%s))
        LIMIT 1
        """,
        (code, code),
    )
    if not student:
        return jsonify({"ok": False, "status": "not_found", "message": f"No active student found for '{code}'."}), 404

    # Server-side class access check for normal teachers
    if not can_access_class(user, student["class_id"]):
        return jsonify({
            "ok": False,
            "status": "forbidden",
            "message": f"You are not assigned to {student['class_name']} ({student['section']}).",
        }), 403

    now = _now_local()
    today_date = now.date()
    now_time = now.time().replace(microsecond=0)

    # Call MySQL stored procedure sp_mark_attendance
    with db_cursor(commit=True) as cur:
        cur.execute(
            "CALL sp_mark_attendance(%s, %s, %s, %s, %s, @p_status, @p_message)",
            (student["id"], user["id"], today_date, now_time, method),
        )
        cur.execute("SELECT @p_status AS status, @p_message AS message")
        out = cur.fetchone()

    status = out["status"]
    message = out["message"]

    sms_status = None
    if status in ("present", "late"):
        log_activity(
            "MARK_ATTENDANCE",
            "attendance",
            student["id"],
            f"Marked {student['full_name']} ({student['roll_number']}) {status} via {method}",
        )
        # Best-effort immediate send; if gateway is offline it stays 'pending' in sms_queue
        sent_ok, reason = try_send_latest_for_attendance(student["id"], today_date)
        sms_status = "sent" if sent_ok else ("pending" if reason == "queued" else "queued_retry")

    return jsonify({
        "ok": status in ("present", "late"),
        "status": status,
        "message": message,
        "student": {
            "id": student["id"],
            "full_name": student["full_name"],
            "roll_number": student["roll_number"],
            "class_name": student["class_name"],
            "section": student["section"],
            "father_name": student["father_name"],
            "parent_phone": student["parent_phone"],
        },
        "time": now_time.strftime("%I:%M %p"),
        "sms_status": sms_status,
    })


@attendance_bp.route("/")
@login_required
def list_attendance():
    user = get_current_user()
    accessible_classes = get_accessible_classes(user)
    class_ids = [c["id"] for c in accessible_classes]

    selected_date = request.args.get("date") or _now_local().date().isoformat()
    selected_class_id = request.args.get("class_id", type=int)
    selected_status = request.args.get("status", "").strip().lower()

    records = []
    if class_ids:
        where = ["attendance_date = %s"]
        params = [selected_date]
        if selected_class_id:
            if not can_access_class(user, selected_class_id):
                abort(403)
            where.append("class_id = %s")
            params.append(selected_class_id)
        else:
            placeholders = ",".join(["%s"] * len(class_ids))
            where.append(f"class_id IN ({placeholders})")
            params.extend(class_ids)

        if selected_status in ("present", "late", "absent"):
            where.append("status = %s")
            params.append(selected_status)

        records = query_all(
            f"""
            SELECT * FROM vw_attendance_details
            WHERE {' AND '.join(where)}
            ORDER BY class_name, section, roll_number
            """,
            tuple(params),
        )

    settings = get_settings_dict()
    return render_template(
        "attendance/list.html",
        records=records,
        classes=accessible_classes,
        selected_date=selected_date,
        selected_class_id=selected_class_id,
        selected_status=selected_status,
        settings=settings,
    )


@attendance_bp.route("/mark-absent-now", methods=["POST"])
@roles_required("admin", "principal")
def mark_absent_now():
    """Manually trigger sp_mark_absent_students for a chosen date (defaults to today)."""
    user = get_current_user()
    target_date = request.form.get("date") or _now_local().date().isoformat()

    with db_cursor(commit=True) as cur:
        cur.execute("CALL sp_mark_absent_students(%s, %s, @p_count)", (target_date, user["id"]))
        cur.execute("SELECT @p_count AS cnt")
        out = cur.fetchone()
    absent_count = int(out["cnt"] or 0)

    log_activity(
        "AUTO_MARK_ABSENT",
        "attendance",
        None,
        f"Marked {absent_count} unmarked student(s) absent for {target_date}",
    )

    sms_result = {"sent": 0, "failed": 0, "processed": 0}
    if absent_count > 0 and Config.SMS_GATEWAY_URL:
        sms_result = process_sms_queue(limit=200, include_failed=False)

    flash(
        f"Marked {absent_count} unmarked student(s) as ABSENT for {target_date}. "
        f"SMS queued automatically"
        + (f" ({sms_result['sent']} sent, {sms_result['failed']} pending/failed)." if sms_result["processed"] else "."),
        "success" if absent_count > 0 else "info",
    )
    return redirect(url_for("attendance.list_attendance", date=target_date))


@attendance_bp.route("/cron/mark-absent", methods=["POST", "GET"])
def cron_mark_absent():
    """Protected webhook for external cron services (e.g. cron-job.org / PythonAnywhere scheduled task).

    Usage: POST /attendance/cron/mark-absent?token=<CRON_SECRET_TOKEN>
    """
    if not Config.CRON_SECRET_TOKEN:
        return jsonify({"ok": False, "error": "CRON_SECRET_TOKEN is not configured."}), 503
    token = request.args.get("token") or request.headers.get("X-Cron-Token")
    if token != Config.CRON_SECRET_TOKEN:
        return jsonify({"ok": False, "error": "Invalid cron token."}), 403

    settings = get_settings_dict()
    now = _now_local()
    today_date = now.date().isoformat()
    force = request.args.get("force") == "1"

    closing_str = settings.get("closing_time", "10:30")
    try:
        ch, cm = map(int, closing_str.split(":")[:2])
        closing_passed = (now.hour, now.minute) >= (ch, cm)
    except Exception:
        closing_passed = True

    if not closing_passed and not force:
        return jsonify({
            "ok": True,
            "skipped": True,
            "message": f"Current time {now.strftime('%H:%M')} is before closing time {closing_str}.",
        })

    with db_cursor(commit=True) as cur:
        cur.execute("CALL sp_mark_absent_students(%s, %s, @p_count)", (today_date, None))
        cur.execute("SELECT @p_count AS cnt")
        out = cur.fetchone()
    absent_count = int(out["cnt"] or 0)

    sms_result = process_sms_queue(limit=200, include_failed=True)
    log_activity(
        "CRON_AUTO_ABSENT",
        "attendance",
        None,
        f"Cron marked {absent_count} absent for {today_date}; SMS sent={sms_result['sent']} failed={sms_result['failed']}",
        user={"id": None, "username": "cron"},
    )
    return jsonify({
        "ok": True,
        "date": today_date,
        "marked_absent": absent_count,
        "sms": sms_result,
    })
