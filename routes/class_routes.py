"""Classes & sections CRUD, teacher assignments, and class in-charge assignments.

Permissions:
- Admin: add, edit, delete classes; assign class in-charge; assign teachers.
- Principal: view all classes; assign/remove class in-charges and teachers.
- Teacher: no access to class management (403).
"""
from flask import Blueprint, render_template, request, redirect, url_for, flash
import pymysql
from db import query_all, query_one, execute
from auth import roles_required, get_current_user, log_activity

class_bp = Blueprint("classes", __name__, url_prefix="/classes")


@class_bp.route("/")
@roles_required("admin", "principal")
def list_classes():
    classes = query_all(
        """
        SELECT
            c.*,
            u.full_name AS incharge_name,
            (SELECT COUNT(*) FROM students s WHERE s.class_id = c.id AND s.is_active = 1) AS student_count
        FROM classes c
        LEFT JOIN users u ON u.id = c.incharge_teacher_id
        WHERE c.is_active = 1
        ORDER BY c.class_name, c.section
        """
    )
    teachers = query_all(
        "SELECT id, full_name, username FROM users WHERE role = 'teacher' AND is_active = 1 ORDER BY full_name"
    )
    assignments = query_all(
        """
        SELECT tc.class_id, u.id AS teacher_id, u.full_name, u.username
        FROM teacher_classes tc
        INNER JOIN users u ON u.id = tc.teacher_id
        ORDER BY u.full_name
        """
    )
    assigned_map = {}
    for row in assignments:
        assigned_map.setdefault(row["class_id"], []).append(row)

    return render_template(
        "classes/list.html",
        classes=classes,
        teachers=teachers,
        assigned_map=assigned_map,
    )


@class_bp.route("/create", methods=["POST"])
@roles_required("admin")
def create_class():
    class_name = request.form.get("class_name", "").strip()
    section = request.form.get("section", "A").strip().upper()
    incharge_id = request.form.get("incharge_teacher_id", type=int) or None

    if not class_name or not section:
        flash("Class name and section are required.", "danger")
        return redirect(url_for("classes.list_classes"))

    try:
        cid, _ = execute(
            "INSERT INTO classes (class_name, section, incharge_teacher_id) VALUES (%s, %s, %s)",
            (class_name, section, incharge_id),
        )
        log_activity("CREATE_CLASS", "class", cid, f"Created class {class_name} - {section}")
        flash(f"Class '{class_name} ({section})' created.", "success")
    except pymysql.IntegrityError:
        flash(f"Class '{class_name} ({section})' already exists.", "danger")

    return redirect(url_for("classes.list_classes"))


@class_bp.route("/<int:class_id>/edit", methods=["POST"])
@roles_required("admin")
def edit_class(class_id):
    class_name = request.form.get("class_name", "").strip()
    section = request.form.get("section", "A").strip().upper()
    incharge_id = request.form.get("incharge_teacher_id", type=int) or None

    if not class_name or not section:
        flash("Class name and section are required.", "danger")
        return redirect(url_for("classes.list_classes"))

    try:
        execute(
            "UPDATE classes SET class_name = %s, section = %s, incharge_teacher_id = %s WHERE id = %s",
            (class_name, section, incharge_id, class_id),
        )
        log_activity("UPDATE_CLASS", "class", class_id, f"Updated class to {class_name} - {section}")
        flash("Class updated successfully.", "success")
    except pymysql.IntegrityError:
        flash(f"Another class '{class_name} ({section})' already exists.", "danger")

    return redirect(url_for("classes.list_classes"))


@class_bp.route("/<int:class_id>/incharge", methods=["POST"])
@roles_required("admin", "principal")
def set_incharge(class_id):
    incharge_id = request.form.get("incharge_teacher_id", type=int) or None
    cls = query_one("SELECT * FROM classes WHERE id = %s", (class_id,))
    if not cls:
        flash("Class not found.", "danger")
        return redirect(url_for("classes.list_classes"))

    execute("UPDATE classes SET incharge_teacher_id = %s WHERE id = %s", (incharge_id, class_id))
    teacher_name = "None"
    if incharge_id:
        t = query_one("SELECT full_name FROM users WHERE id = %s", (incharge_id,))
        teacher_name = t["full_name"] if t else str(incharge_id)
    log_activity(
        "SET_CLASS_INCHARGE",
        "class",
        class_id,
        f"Set in-charge of {cls['class_name']}-{cls['section']} to {teacher_name}",
    )
    flash(f"Class in-charge updated for {cls['class_name']} ({cls['section']}).", "success")
    return redirect(url_for("classes.list_classes"))


@class_bp.route("/<int:class_id>/assign-teacher", methods=["POST"])
@roles_required("admin", "principal")
def assign_teacher(class_id):
    actor = get_current_user()
    teacher_id = request.form.get("teacher_id", type=int)
    if not teacher_id:
        flash("Please choose a teacher.", "danger")
        return redirect(url_for("classes.list_classes"))

    try:
        execute(
            "INSERT INTO teacher_classes (teacher_id, class_id, assigned_by) VALUES (%s, %s, %s)",
            (teacher_id, class_id, actor["id"]),
        )
        log_activity("ASSIGN_TEACHER", "class", class_id, f"Assigned teacher_id={teacher_id} to class_id={class_id}")
        flash("Teacher assigned to class.", "success")
    except pymysql.IntegrityError:
        flash("Teacher is already assigned to this class.", "info")

    return redirect(url_for("classes.list_classes"))


@class_bp.route("/<int:class_id>/remove-teacher/<int:teacher_id>", methods=["POST"])
@roles_required("admin", "principal")
def remove_teacher(class_id, teacher_id):
    execute(
        "DELETE FROM teacher_classes WHERE class_id = %s AND teacher_id = %s",
        (class_id, teacher_id),
    )
    log_activity("REMOVE_TEACHER", "class", class_id, f"Removed teacher_id={teacher_id} from class_id={class_id}")
    flash("Teacher removed from class.", "info")
    return redirect(url_for("classes.list_classes"))


@class_bp.route("/<int:class_id>/delete", methods=["POST"])
@roles_required("admin")
def delete_class(class_id):
    cls = query_one("SELECT * FROM classes WHERE id = %s", (class_id,))
    if not cls:
        flash("Class not found.", "danger")
        return redirect(url_for("classes.list_classes"))
    try:
        execute("DELETE FROM classes WHERE id = %s", (class_id,))
        log_activity("DELETE_CLASS", "class", class_id, f"Deleted class {cls['class_name']}-{cls['section']}")
        flash(f"Class '{cls['class_name']} ({cls['section']})' deleted.", "success")
    except pymysql.IntegrityError:
        flash("Cannot delete a class that still has students. Delete or move students first.", "danger")
    return redirect(url_for("classes.list_classes"))
