"""SMS queue monitoring, retry failed messages, and gateway status page."""
from flask import Blueprint, render_template, request, redirect, url_for, flash
from config import Config
from db import query_all, query_one, execute, get_settings_dict
from auth import roles_required, log_activity
from services.sms_service import send_sms_record, process_sms_queue

sms_bp = Blueprint("sms", __name__, url_prefix="/sms")


@sms_bp.route("/")
@roles_required("admin", "principal")
def queue():
    status_filter = request.args.get("status", "").strip().lower()
    where = []
    params = []
    if status_filter in ("pending", "sent", "failed"):
        where.append("q.status = %s")
        params.append(status_filter)

    where_sql = f"WHERE {' AND '.join(where)}" if where else ""
    messages = query_all(
        f"""
        SELECT q.*, s.full_name AS student_name, s.roll_number
        FROM sms_queue q
        LEFT JOIN students s ON s.id = q.student_id
        {where_sql}
        ORDER BY q.created_at DESC
        LIMIT 200
        """,
        tuple(params),
    )
    summary = query_one("SELECT * FROM vw_sms_queue_summary")
    settings = get_settings_dict()

    return render_template(
        "sms/queue.html",
        messages=messages,
        summary=summary,
        status_filter=status_filter,
        settings=settings,
        gateway_configured=bool(Config.SMS_GATEWAY_URL),
    )


@sms_bp.route("/process", methods=["POST"])
@roles_required("admin")
def process_queue_now():
    result = process_sms_queue(limit=100, include_failed=True)
    log_activity(
        "PROCESS_SMS_QUEUE",
        "sms_queue",
        None,
        f"Processed {result['processed']} SMS: {result['sent']} sent, {result['failed']} failed",
    )
    flash(
        f"Processed {result['processed']} message(s): {result['sent']} sent, {result['failed']} failed.",
        "success" if result["failed"] == 0 else "warning",
    )
    return redirect(url_for("sms.queue"))


@sms_bp.route("/<int:sms_id>/retry", methods=["POST"])
@roles_required("admin")
def retry_one(sms_id):
    ok, err = send_sms_record(sms_id)
    if ok:
        flash(f"SMS #{sms_id} sent successfully.", "success")
    else:
        flash(f"SMS #{sms_id} failed: {err}", "danger")
    return redirect(url_for("sms.queue"))


@sms_bp.route("/test", methods=["POST"])
@roles_required("admin")
def test_sms():
    phone = request.form.get("phone", "").strip()
    message = request.form.get("message", "").strip()
    settings = get_settings_dict()
    if not phone or not message:
        flash("Recipient phone and message are required.", "danger")
        return redirect(url_for("sms.queue"))

    sms_id, _ = execute(
        """
        INSERT INTO sms_queue (recipient_phone, sender_number, message_text, status)
        VALUES (%s, %s, %s, 'pending')
        """,
        (phone, settings.get("sms_sender_number", "03422505699"), message),
    )
    ok, err = send_sms_record(sms_id)
    log_activity("TEST_SMS", "sms_queue", sms_id, f"Test SMS to {phone}: {'sent' if ok else 'failed'}")
    if ok:
        flash("Test SMS sent successfully!", "success")
    else:
        flash(f"Test SMS queued (ID #{sms_id}) but send failed: {err}", "warning")
    return redirect(url_for("sms.queue"))
