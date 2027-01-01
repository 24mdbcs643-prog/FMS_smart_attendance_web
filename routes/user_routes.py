"""User management, role changes, password resets, and activity logs.

Permissions:
- Admin: full CRUD on all users (admins, principals, teachers), role changes, password reset.
  Cannot delete or demote the last active admin (enforced in Python AND MySQL triggers).
- Principal: can view and manage ONLY teachers (add/edit/delete/reset teacher password).
  Cannot create, edit, delete, or change role of admins or principals.
- Teacher: no access (403).
"""
from flask import Blueprint, render_template, request, redirect, url_for, flash, abort
from werkzeug.security import generate_password_hash
import pymysql
from db import query_all, query_one, execute
from auth import roles_required, get_current_user, log_activity

user_bp = Blueprint("users", __name__, url_prefix="/users")


def _active_admin_count(exclude_id=None):
    if exclude_id is not None:
        row = query_one(
            "SELECT COUNT(*) AS cnt FROM users WHERE role = 'admin' AND is_active = 1 AND id <> %s",
            (exclude_id,),
        )
    else:
        row = query_one("SELECT COUNT(*) AS cnt FROM users WHERE role = 'admin' AND is_active = 1")
    return row["cnt"] if row else 0


@user_bp.route("/")
@roles_required("admin", "principal")
def list_users():
    actor = get_current_user()
    if actor["role"] == "admin":
        users = query_all(
            "SELECT id, full_name, username, email, phone, role, is_active, created_at FROM users ORDER BY role, full_name"
        )
    else:
        # Principal sees teachers (and self), never admins' management controls
        users = query_all(
            "SELECT id, full_name, username, email, phone, role, is_active, created_at FROM users WHERE role = 'teacher' ORDER BY full_name"
        )
    return render_template("users/list.html", users=users, active_admin_count=_active_admin_count())


@user_bp.route("/create", methods=["POST"])
@roles_required("admin", "principal")
def create_user():
    actor = get_current_user()
    full_name = request.form.get("full_name", "").strip()
    username = request.form.get("username", "").strip().lower()
    email = request.form.get("email", "").strip() or None
    phone = request.form.get("phone", "").strip() or None
    password = request.form.get("password", "")
    role = request.form.get("role", "teacher").strip().lower()

    if role not in ("admin", "principal", "teacher"):
        flash("Invalid role selected.", "danger")
        return redirect(url_for("users.list_users"))

    # Server-side enforcement: Principal can ONLY create teachers
    if actor["role"] == "principal" and role != "teacher":
        abort(403)

    if not full_name or not username or not password:
        flash("Full name, username, and password are required.", "danger")
        return redirect(url_for("users.list_users"))
    if len(password) < 6:
        flash("Password must be at least 6 characters.", "danger")
        return redirect(url_for("users.list_users"))

    pw_hash = generate_password_hash(password)
    try:
        user_id, _ = execute(
            """
            INSERT INTO users (full_name, username, email, phone, password_hash, role, is_active)
            VALUES (%s, %s, %s, %s, %s, %s, 1)
            """,
            (full_name, username, email, phone, pw_hash, role),
        )
        log_activity("CREATE_USER", "user", user_id, f"Created {role} '{username}' ({full_name})")
        flash(f"User '{full_name}' ({role}) created successfully.", "success")
    except pymysql.IntegrityError:
        flash(f"Username '{username}' is already taken.", "danger")

    return redirect(url_for("users.list_users"))


@user_bp.route("/<int:user_id>/edit", methods=["POST"])
@roles_required("admin", "principal")
def edit_user(user_id):
    actor = get_current_user()
    target = query_one("SELECT * FROM users WHERE id = %s", (user_id,))
    if not target:
        flash("User not found.", "danger")
        return redirect(url_for("users.list_users"))

    # Server-side enforcement: Principal can only edit teachers
    if actor["role"] == "principal" and target["role"] != "teacher":
        abort(403)

    full_name = request.form.get("full_name", "").strip()
    email = request.form.get("email", "").strip() or None
    phone = request.form.get("phone", "").strip() or None
    new_role = request.form.get("role", target["role"]).strip().lower()
    is_active = 1 if request.form.get("is_active") == "1" else 0

    if new_role not in ("admin", "principal", "teacher"):
        flash("Invalid role.", "danger")
        return redirect(url_for("users.list_users"))

    # Principal cannot change a teacher into admin/principal
    if actor["role"] == "principal" and new_role != "teacher":
        abort(403)

    if not full_name:
        flash("Full name is required.", "danger")
        return redirect(url_for("users.list_users"))

    # Guard last active admin (also enforced by MySQL trigger)
    if target["role"] == "admin" and target["is_active"] == 1:
        if (new_role != "admin" or is_active == 0) and _active_admin_count(exclude_id=user_id) == 0:
            flash("Cannot demote or deactivate the last active admin account.", "danger")
            return redirect(url_for("users.list_users"))

    try:
        execute(
            """
            UPDATE users
            SET full_name = %s, email = %s, phone = %s, role = %s, is_active = %s
            WHERE id = %s
            """,
            (full_name, email, phone, new_role, is_active, user_id),
        )
        changes = []
        if target["role"] != new_role:
            changes.append(f"role: {target['role']} -> {new_role}")
        if target["is_active"] != is_active:
            changes.append(f"active: {target['is_active']} -> {is_active}")
        detail = f"Updated user '{target['username']}'"
        if changes:
            detail += " (" + ", ".join(changes) + ")"
        log_activity("UPDATE_USER", "user", user_id, detail)
        flash(f"User '{full_name}' updated.", "success")
    except pymysql.err.OperationalError as exc:
        flash(str(exc.args[1]) if len(exc.args) > 1 else "Update blocked by database rule.", "danger")

    return redirect(url_for("users.list_users"))


@user_bp.route("/<int:user_id>/reset-password", methods=["POST"])
@roles_required("admin", "principal")
def reset_password(user_id):
    actor = get_current_user()
    target = query_one("SELECT * FROM users WHERE id = %s", (user_id,))
    if not target:
        flash("User not found.", "danger")
        return redirect(url_for("users.list_users"))

    # Principal can only reset passwords of teachers
    if actor["role"] == "principal" and target["role"] != "teacher":
        abort(403)

    new_password = request.form.get("new_password", "")
    if len(new_password) < 6:
        flash("New password must be at least 6 characters.", "danger")
        return redirect(url_for("users.list_users"))

    pw_hash = generate_password_hash(new_password)
    execute("UPDATE users SET password_hash = %s WHERE id = %s", (pw_hash, user_id))
    log_activity("RESET_PASSWORD", "user", user_id, f"Reset password for '{target['username']}'")
    flash(f"Password reset successfully for '{target['username']}'.", "success")
    return redirect(url_for("users.list_users"))


@user_bp.route("/<int:user_id>/delete", methods=["POST"])
@roles_required("admin", "principal")
def delete_user(user_id):
    actor = get_current_user()
    target = query_one("SELECT * FROM users WHERE id = %s", (user_id,))
    if not target:
        flash("User not found.", "danger")
        return redirect(url_for("users.list_users"))

    # Principal can NEVER delete admins or principals
    if actor["role"] == "principal" and target["role"] != "teacher":
        abort(403)

    if target["role"] == "admin" and _active_admin_count(exclude_id=user_id) == 0:
        flash("Cannot delete the last active admin account.", "danger")
        return redirect(url_for("users.list_users"))

    try:
        execute("DELETE FROM users WHERE id = %s", (user_id,))
        log_activity("DELETE_USER", "user", user_id, f"Deleted {target['role']} '{target['username']}'")
        flash(f"User '{target['username']}' deleted.", "success")
    except pymysql.err.OperationalError as exc:
        flash(str(exc.args[1]) if len(exc.args) > 1 else "Cannot delete this user.", "danger")

    return redirect(url_for("users.list_users"))


@user_bp.route("/logs")
@roles_required("admin", "principal")
def activity_logs():
    logs = query_all(
        """
        SELECT * FROM activity_logs
        ORDER BY created_at DESC
        LIMIT 300
        """
    )
    return render_template("logs/list.html", logs=logs)
