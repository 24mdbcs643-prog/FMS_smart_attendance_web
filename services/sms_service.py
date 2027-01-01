"""School SIM SMS Gateway service (uses an Android phone SMS gateway app).

Reads SMS_GATEWAY_URL and SMS_GATEWAY_API_KEY from .env (via Config).
Never uses any paid third-party SMS API.
"""
from datetime import datetime
import requests
from config import Config
from db import query_all, query_one, execute


def normalize_phone(phone):
    """Strip spaces/dashes from phone numbers while keeping leading + or digits."""
    if not phone:
        return ""
    cleaned = "".join(ch for ch in str(phone).strip() if ch.isdigit() or ch == "+")
    return cleaned


def send_via_gateway(recipient_phone, message_text, sender_number=None):
    """Send a single SMS via the Android SMS Gateway HTTP endpoint.

    Returns (success: bool, error_message: str | None).
    Supports:
      - generic_json (default): POST {"to": ..., "message": ..., "from": ...}
        with Authorization: Bearer <key> and X-API-Key: <key> headers.
      - traccar: POST {"to": ..., "message": ...} with Authorization: <key>.
    """
    url = Config.SMS_GATEWAY_URL
    if not url:
        return False, "SMS_GATEWAY_URL is not configured in .env."

    phone = normalize_phone(recipient_phone)
    if not phone:
        return False, "Recipient phone number is empty or invalid."

    headers = {"Content-Type": "application/json"}
    if Config.SMS_GATEWAY_API_KEY:
        if Config.SMS_GATEWAY_MODE == "traccar":
            headers["Authorization"] = Config.SMS_GATEWAY_API_KEY
        else:
            headers["Authorization"] = f"Bearer {Config.SMS_GATEWAY_API_KEY}"
            headers["X-API-Key"] = Config.SMS_GATEWAY_API_KEY

    payload = {
        "to": phone,
        "message": message_text,
    }
    if sender_number and Config.SMS_GATEWAY_MODE != "traccar":
        payload["from"] = sender_number

    try:
        resp = requests.post(
            url,
            json=payload,
            headers=headers,
            timeout=Config.SMS_GATEWAY_TIMEOUT,
        )
        if 200 <= resp.status_code < 300:
            return True, None
        return False, f"Gateway HTTP {resp.status_code}: {resp.text[:250]}"
    except requests.RequestException as exc:
        return False, f"Gateway request failed: {exc}"


def send_sms_record(sms_id):
    """Attempt to send a single sms_queue record by ID and update its status."""
    row = query_one("SELECT * FROM sms_queue WHERE id = %s", (sms_id,))
    if not row:
        return False, "SMS record not found."

    ok, err = send_via_gateway(
        row["recipient_phone"],
        row["message_text"],
        sender_number=row.get("sender_number"),
    )
    if ok:
        execute(
            """
            UPDATE sms_queue
            SET status = 'sent', sent_at = %s, last_error = NULL
            WHERE id = %s
            """,
            (datetime.now(), sms_id),
        )
        return True, None

    execute(
        """
        UPDATE sms_queue
        SET status = 'failed', retry_count = retry_count + 1, last_error = %s
        WHERE id = %s
        """,
        ((err or "Unknown error")[:500], sms_id),
    )
    return False, err


def process_sms_queue(limit=50, include_failed=True):
    """Process pending (and optionally retryable failed) SMS messages in queue."""
    if include_failed:
        rows = query_all(
            """
            SELECT id FROM sms_queue
            WHERE status = 'pending'
               OR (status = 'failed' AND retry_count < %s)
            ORDER BY created_at ASC
            LIMIT %s
            """,
            (Config.SMS_MAX_RETRIES, limit),
        )
    else:
        rows = query_all(
            """
            SELECT id FROM sms_queue
            WHERE status = 'pending'
            ORDER BY created_at ASC
            LIMIT %s
            """,
            (limit,),
        )

    sent = 0
    failed = 0
    for row in rows:
        ok, _ = send_sms_record(row["id"])
        if ok:
            sent += 1
        else:
            failed += 1
    return {"processed": len(rows), "sent": sent, "failed": failed}


def try_send_latest_for_attendance(student_id, attendance_date):
    """Best-effort immediate send for the SMS queued by the MySQL trigger."""
    if not Config.SMS_GATEWAY_URL:
        # Leave in queue as 'pending' until gateway is configured
        return False, "queued"
    row = query_one(
        """
        SELECT q.id
        FROM sms_queue q
        INNER JOIN attendance a ON a.id = q.attendance_id
        WHERE a.student_id = %s AND a.attendance_date = %s AND q.status = 'pending'
        ORDER BY q.id DESC
        LIMIT 1
        """,
        (student_id, attendance_date),
    )
    if not row:
        return False, "none"
    return send_sms_record(row["id"])
