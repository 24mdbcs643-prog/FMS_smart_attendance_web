"""Server-side authentication, role-based access control, and activity logging."""
from functools import wraps
from flask import session, redirect, url_for, flash, request, abort, g, jsonify
from db import query_one, query_all, execute


def get_current_user():
    """Return the currently logged-in active user dict, or None."""
    if hasattr(g, "current_user"):
        return g.current_user
    user_id = session.get("user_id")
    if not user_id:
        g.current_user = None
        return None
    user = query_one(
        """
        SELECT id, full_name, username, email, phone, role, is_active
        FROM users
        WHERE id = %s AND is_active = 1
        """,
        (user_id,),
    )
    if not user:
        session.clear()
    g.current_user = user
    return user


def _is_api_request():
    """Check if the incoming request expects a JSON response."""
    return (
        request.path.startswith("/api/")
        or request.headers.get("X-Requested-With") == "XMLHttpRequest"
        or "application/json" in (request.headers.get("Accept") or "")
    )


def login_required(view):
    """Require an authenticated user for a route."""
    @wraps(view)
    def wrapped(*args, **kwargs):
        user = get_current_user()
        if not user:
            if _is_api_request():
                return jsonify({"ok": False, "error": "Authentication required."}), 401
            flash("Please log in to continue.", "warning")
            return redirect(url_for("public.login", next=request.path))
        return view(*args, **kwargs)
    return wrapped


def roles_required(*allowed_roles):
    """Require the authenticated user to hold one of the specified roles."""
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            user = get_current_user()
            if not user:
                if _is_api_request():
                    return jsonify({"ok": False, "error": "Authentication required."}), 401
                flash("Please log in to continue.", "warning")
                return redirect(url_for("public.login", next=request.path))
            if user["role"] not in allowed_roles:
                if _is_api_request():
                    return jsonify({"ok": False, "error": "Permission denied."}), 403
                abort(403)
            return view(*args, **kwargs)
        return wrapped
    return decorator


def get_teacher_assigned_class_ids(user_id):
    """Return set of class IDs assigned to the teacher (either via teacher_classes or as in-charge)."""
    rows = query_all(
        """
        SELECT class_id FROM teacher_classes WHERE teacher_id = %s
        UNION
        SELECT id AS class_id FROM classes WHERE incharge_teacher_id = %s AND is_active = 1
        """,
        (user_id, user_id),
    )
    return {r["class_id"] for r in rows}


def get_teacher_incharge_class_ids(user_id):
    """Return set of class IDs where the user is the assigned class in-charge."""
    rows = query_all(
        "SELECT id FROM classes WHERE incharge_teacher_id = %s AND is_active = 1",
        (user_id,),
    )
    return {r["id"] for r in rows}


def can_access_class(user, class_id):
    """Admin/principal can access any class; teacher can access assigned or in-charge classes."""
    if not user:
        return False
    if user["role"] in ("admin", "principal"):
        return True
    return int(class_id) in get_teacher_assigned_class_ids(user["id"])


def can_manage_class_students(user, class_id):
    """Admin can manage any class students; in-charge teacher can manage their in-charge class."""
    if not user:
        return False
    if user["role"] == "admin":
        return True
    if user["role"] == "teacher":
        return int(class_id) in get_teacher_incharge_class_ids(user["id"])
    return False


def get_accessible_classes(user):
    """Return list of active classes the given user is allowed to access."""
    if user["role"] in ("admin", "principal"):
        return query_all(
            """
            SELECT c.*, u.full_name AS incharge_name
            FROM classes c
            LEFT JOIN users u ON u.id = c.incharge_teacher_id
            WHERE c.is_active = 1
            ORDER BY c.class_name, c.section
            """
        )
    return query_all(
        """
        SELECT DISTINCT c.*, u.full_name AS incharge_name
        FROM classes c
        LEFT JOIN users u ON u.id = c.incharge_teacher_id
        LEFT JOIN teacher_classes tc ON tc.class_id = c.id AND tc.teacher_id = %s
        WHERE c.is_active = 1
          AND (tc.teacher_id = %s OR c.incharge_teacher_id = %s)
        ORDER BY c.class_name, c.section
        """,
        (user["id"], user["id"], user["id"]),
    )


def log_activity(action, entity_type=None, entity_id=None, details=None, user=None):
    """Record an audit log entry showing who changed what and when."""
    actor = user or get_current_user()
    ip_addr = request.headers.get("X-Forwarded-For", request.remote_addr or "")
    if "," in ip_addr:
        ip_addr = ip_addr.split(",")[0].strip()
    try:
        execute(
            """
            INSERT INTO activity_logs (user_id, username, action, entity_type, entity_id, details, ip_address)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            (
                actor["id"] if actor else None,
                actor["username"] if actor else "system",
                action,
                entity_type,
                entity_id,
                details,
                ip_addr[:45],
            ),
        )
    except Exception:
        # Never block primary action if audit logging encounters an error
        pass
