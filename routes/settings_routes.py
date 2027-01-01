"""Admin settings page (school name, start time, closing time, SMS sender number)."""
from flask import Blueprint, render_template, request, redirect, url_for, flash
from config import Config
from db import execute, get_settings_dict
from auth import roles_required, get_current_user, log_activity

settings_bp = Blueprint("settings", __name__, url_prefix="/settings")


@settings_bp.route("/", methods=["GET", "POST"])
@roles_required("admin")
def index():
    user = get_current_user()
    if request.method == "POST":
        fields = {
            "school_name": request.form.get("school_name", "FMS Group of Colleges").strip(),
            "school_start_time": request.form.get("school_start_time", "08:00").strip(),
            "closing_time": request.form.get("closing_time", "10:30").strip(),
            "sms_sender_number": request.form.get("sms_sender_number", "03422505699").strip(),
            "sms_enabled": "1" if request.form.get("sms_enabled") == "1" else "0",
        }
        for key, value in fields.items():
            execute(
                """
                INSERT INTO settings (setting_key, setting_value, updated_by)
                VALUES (%s, %s, %s)
                ON DUPLICATE KEY UPDATE setting_value = VALUES(setting_value), updated_by = VALUES(updated_by)
                """,
                (key, value, user["id"]),
            )
        log_activity(
            "UPDATE_SETTINGS",
            "settings",
            None,
            f"Updated settings: start={fields['school_start_time']}, closing={fields['closing_time']}, sender={fields['sms_sender_number']}",
        )
        flash("School settings saved successfully.", "success")
        return redirect(url_for("settings.index"))

    settings = get_settings_dict()
    return render_template(
        "settings/index.html",
        settings=settings,
        gateway_configured=bool(Config.SMS_GATEWAY_URL),
    )
