"""Academic Calendar management (viva, assignment, test, paper dates per class).

Permissions:
- Admin & Principal: manage calendar entries for any class.
- Teacher (assigned or in-charge): manage calendar entries for their classes only.
"""
from flask import Blueprint, render_template, request, redirect, url_for, flash, abort
from db import query_all, query_one, execute
from auth import (
    login_required, get_current_user,
    get_accessible_classes, can_access_class, log_activity
)

calendar_bp = Blueprint("calendar", __name__, url_prefix="/calendar-manage")
VALID_TYPES = ("viva", "assignment", "test", "paper")


@calendar_bp.route("/")
@login_required
def list_entries():
    user = get_current_user()
    classes = get_accessible_classes(user)
    class_ids = [c["id"] for c in classes]
    selected_class_id = request.args.get("class_id", type=int)

    entries = []
    if class_ids:
        where = ["c.is_active = 1"]
        params = []
        if selected_class_id:
            if not can_access_class(user, selected_class_id):
                abort(403)
            where.append("ac.class_id = %s")
            params.append(selected_class_id)
        else:
            placeholders = ",".join(["%s"] * len(class_ids))
            where.append(f"ac.class_id IN ({placeholders})")
            params.extend(class_ids)

        entries = query_all(
            f"""
            SELECT ac.*, c.class_name, c.section, u.full_name AS created_by_name
            FROM academic_calendar ac
            INNER JOIN classes c ON c.id = ac.class_id
            LEFT JOIN users u ON u.id = ac.created_by
            WHERE {' AND '.join(where)}
            ORDER BY ac.event_date ASC, ac.event_time ASC
            """,
            tuple(params),
        )

    return render_template(
        "calendar/list.html",
        classes=classes,
        entries=entries,
        selected_class_id=selected_class_id,
    )


@calendar_bp.route("/create", methods=["POST"])
@login_required
def create_entry():
    user = get_current_user()
    class_id = request.form.get("class_id", type=int)
    if not class_id or not can_access_class(user, class_id):
        abort(403)

    subject = request.form.get("subject", "").strip()
    entry_type = request.form.get("entry_type", "").strip().lower()
    event_date = request.form.get("event_date", "").strip()
    event_time = request.form.get("event_time", "").strip() or None
    notes = request.form.get("notes", "").strip() or None

    if not subject or entry_type not in VALID_TYPES or not event_date:
        flash("Class, subject, valid type, and date are required.", "danger")
        return redirect(url_for("calendar.list_entries", class_id=class_id))

    eid, _ = execute(
        """
        INSERT INTO academic_calendar (class_id, subject, entry_type, event_date, event_time, notes, created_by)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        """,
        (class_id, subject, entry_type, event_date, event_time, notes, user["id"]),
    )
    log_activity("CREATE_CALENDAR", "academic_calendar", eid, f"Added {entry_type} for {subject} on {event_date}")
    flash("Calendar entry added.", "success")
    return redirect(url_for("calendar.list_entries", class_id=class_id))


@calendar_bp.route("/<int:entry_id>/edit", methods=["POST"])
@login_required
def edit_entry(entry_id):
    user = get_current_user()
    existing = query_one("SELECT * FROM academic_calendar WHERE id = %s", (entry_id,))
    if not existing:
        flash("Entry not found.", "danger")
        return redirect(url_for("calendar.list_entries"))

    new_class_id = request.form.get("class_id", type=int) or existing["class_id"]
    if not can_access_class(user, existing["class_id"]) or not can_access_class(user, new_class_id):
        abort(403)

    subject = request.form.get("subject", "").strip()
    entry_type = request.form.get("entry_type", "").strip().lower()
    event_date = request.form.get("event_date", "").strip()
    event_time = request.form.get("event_time", "").strip() or None
    notes = request.form.get("notes", "").strip() or None

    if not subject or entry_type not in VALID_TYPES or not event_date:
        flash("Subject, valid type, and date are required.", "danger")
        return redirect(url_for("calendar.list_entries", class_id=existing["class_id"]))

    execute(
        """
        UPDATE academic_calendar
        SET class_id = %s, subject = %s, entry_type = %s,
            event_date = %s, event_time = %s, notes = %s
        WHERE id = %s
        """,
        (new_class_id, subject, entry_type, event_date, event_time, notes, entry_id),
    )
    log_activity("UPDATE_CALENDAR", "academic_calendar", entry_id, f"Updated {entry_type} for {subject}")
    flash("Calendar entry updated.", "success")
    return redirect(url_for("calendar.list_entries", class_id=new_class_id))


@calendar_bp.route("/<int:entry_id>/delete", methods=["POST"])
@login_required
def delete_entry(entry_id):
    user = get_current_user()
    existing = query_one("SELECT * FROM academic_calendar WHERE id = %s", (entry_id,))
    if not existing:
        flash("Entry not found.", "danger")
        return redirect(url_for("calendar.list_entries"))
    if not can_access_class(user, existing["class_id"]):
        abort(403)

    execute("DELETE FROM academic_calendar WHERE id = %s", (entry_id,))
    log_activity("DELETE_CALENDAR", "academic_calendar", entry_id, f"Deleted {existing['entry_type']} for {existing['subject']}")
    flash("Calendar entry deleted.", "success")
    return redirect(url_for("calendar.list_entries", class_id=existing["class_id"]))
