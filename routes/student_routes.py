"""Student CRUD, CSV bulk import, QR image endpoint, and printable class QR cards.

Permissions:
- Admin: full CRUD, CSV import, print QR cards for any class.
- Principal: view students and print QR cards for any class (cannot delete/edit unless admin).
- In-charge teacher: view, add, edit, delete students & print QR cards for their in-charge class(es).
- Normal teacher: view students in their assigned class(es).
"""
import csv
import io
from flask import (
    Blueprint, render_template, request, redirect, url_for,
    flash, abort, Response
)
import pymysql
from db import query_all, query_one, execute, get_settings_dict
from auth import (
    login_required, roles_required, get_current_user,
    get_accessible_classes, get_teacher_incharge_class_ids,
    can_manage_class_students, can_access_class, log_activity
)
from services.qr_service import generate_qr_token, generate_qr_png_bytes, generate_qr_data_uri

student_bp = Blueprint("students", __name__, url_prefix="/students")


@student_bp.route("/")
@login_required
def list_students():
    user = get_current_user()
    accessible_classes = get_accessible_classes(user)
    incharge_ids = (
        get_teacher_incharge_class_ids(user["id"]) if user["role"] == "teacher" else set()
    )
    selected_class_id = request.args.get("class_id", type=int)
    search = request.args.get("q", "").strip()

    class_ids = [c["id"] for c in accessible_classes]
    students = []
    if class_ids:
        where = ["s.is_active = 1"]
        params = []
        if selected_class_id:
            if not can_access_class(user, selected_class_id):
                abort(403)
            where.append("s.class_id = %s")
            params.append(selected_class_id)
        else:
            placeholders = ",".join(["%s"] * len(class_ids))
            where.append(f"s.class_id IN ({placeholders})")
            params.extend(class_ids)

        if search:
            like = f"%{search}%"
            where.append("(s.full_name LIKE %s OR s.roll_number LIKE %s OR s.father_name LIKE %s)")
            params.extend([like, like, like])

        students = query_all(
            f"""
            SELECT s.*, c.class_name, c.section
            FROM students s
            INNER JOIN classes c ON c.id = s.class_id
            WHERE {' AND '.join(where)}
            ORDER BY c.class_name, c.section, s.roll_number
            """,
            tuple(params),
        )

    manageable_classes = [
        c for c in accessible_classes
        if user["role"] == "admin" or c["id"] in incharge_ids
    ]

    return render_template(
        "students/list.html",
        students=students,
        classes=accessible_classes,
        manageable_classes=manageable_classes,
        incharge_ids=incharge_ids,
        selected_class_id=selected_class_id,
        search=search,
    )


@student_bp.route("/create", methods=["POST"])
@login_required
def create_student():
    user = get_current_user()
    class_id = request.form.get("class_id", type=int)
    if not class_id or not can_manage_class_students(user, class_id):
        abort(403)

    full_name = request.form.get("full_name", "").strip()
    roll_number = request.form.get("roll_number", "").strip()
    student_phone = request.form.get("student_phone", "").strip() or None
    father_name = request.form.get("father_name", "").strip()
    parent_phone = request.form.get("parent_phone", "").strip()

    if not full_name or not roll_number or not father_name or not parent_phone:
        flash("Full name, roll number, father's name, and parent contact are required.", "danger")
        return redirect(url_for("students.list_students", class_id=class_id))

    qr_code = generate_qr_token()
    try:
        sid, _ = execute(
            """
            INSERT INTO students
                (full_name, roll_number, class_id, student_phone, father_name, parent_phone, qr_code)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            (full_name, roll_number, class_id, student_phone, father_name, parent_phone, qr_code),
        )
        log_activity("CREATE_STUDENT", "student", sid, f"Added student '{full_name}' (Roll: {roll_number})")
        flash(f"Student '{full_name}' added with QR code {qr_code}.", "success")
    except pymysql.IntegrityError:
        flash(f"Roll number '{roll_number}' already exists.", "danger")

    return redirect(url_for("students.list_students", class_id=class_id))


@student_bp.route("/<int:student_id>/edit", methods=["POST"])
@login_required
def edit_student(student_id):
    user = get_current_user()
    existing = query_one("SELECT * FROM students WHERE id = %s", (student_id,))
    if not existing:
        flash("Student not found.", "danger")
        return redirect(url_for("students.list_students"))

    new_class_id = request.form.get("class_id", type=int) or existing["class_id"]
    if not can_manage_class_students(user, existing["class_id"]) or not can_manage_class_students(user, new_class_id):
        abort(403)

    full_name = request.form.get("full_name", "").strip()
    roll_number = request.form.get("roll_number", "").strip()
    student_phone = request.form.get("student_phone", "").strip() or None
    father_name = request.form.get("father_name", "").strip()
    parent_phone = request.form.get("parent_phone", "").strip()

    if not full_name or not roll_number or not father_name or not parent_phone:
        flash("All required fields must be filled.", "danger")
        return redirect(url_for("students.list_students", class_id=existing["class_id"]))

    try:
        execute(
            """
            UPDATE students
            SET full_name = %s, roll_number = %s, class_id = %s,
                student_phone = %s, father_name = %s, parent_phone = %s
            WHERE id = %s
            """,
            (full_name, roll_number, new_class_id, student_phone, father_name, parent_phone, student_id),
        )
        log_activity("UPDATE_STUDENT", "student", student_id, f"Updated student '{full_name}' (Roll: {roll_number})")
        flash(f"Student '{full_name}' updated.", "success")
    except pymysql.IntegrityError:
        flash(f"Roll number '{roll_number}' is already assigned to another student.", "danger")

    return redirect(url_for("students.list_students", class_id=new_class_id))


@student_bp.route("/<int:student_id>/delete", methods=["POST"])
@login_required
def delete_student(student_id):
    user = get_current_user()
    existing = query_one("SELECT * FROM students WHERE id = %s", (student_id,))
    if not existing:
        flash("Student not found.", "danger")
        return redirect(url_for("students.list_students"))
    if not can_manage_class_students(user, existing["class_id"]):
        abort(403)

    execute("DELETE FROM students WHERE id = %s", (student_id,))
    log_activity("DELETE_STUDENT", "student", student_id, f"Deleted student '{existing['full_name']}' (Roll: {existing['roll_number']})")
    flash(f"Student '{existing['full_name']}' deleted.", "success")
    return redirect(url_for("students.list_students", class_id=existing["class_id"]))


@student_bp.route("/import", methods=["GET", "POST"])
@roles_required("admin")
def import_csv():
    classes = query_all("SELECT id, class_name, section FROM classes WHERE is_active = 1 ORDER BY class_name, section")

    if request.method == "POST":
        default_class_id = request.form.get("default_class_id", type=int)
        file = request.files.get("csv_file")
        if not file or not file.filename.lower().endswith(".csv"):
            flash("Please upload a valid .csv file.", "danger")
            return render_template("students/import.html", classes=classes)

        content = file.read().decode("utf-8-sig", errors="replace")
        reader = csv.DictReader(io.StringIO(content))

        added = 0
        skipped = 0
        errors = []
        class_lookup = {
            f"{c['class_name'].strip().lower()}|{c['section'].strip().lower()}": c["id"]
            for c in classes
        }

        for idx, row in enumerate(reader, start=2):
            norm = {(k or "").strip().lower(): (v or "").strip() for k, v in row.items()}
            full_name = norm.get("full_name") or norm.get("name", "")
            roll_number = norm.get("roll_number") or norm.get("roll_no", "")
            father_name = norm.get("father_name") or norm.get("father", "")
            parent_phone = norm.get("parent_phone") or norm.get("parent_contact", "")
            student_phone = norm.get("student_phone") or norm.get("student_contact", "") or None

            c_name = norm.get("class_name") or norm.get("class", "")
            sec = norm.get("section") or "A"
            cid = class_lookup.get(f"{c_name.lower()}|{sec.lower()}") if c_name else default_class_id

            if not full_name or not roll_number or not father_name or not parent_phone or not cid:
                skipped += 1
                errors.append(f"Row {idx}: missing required field or unknown class.")
                continue

            qr_code = generate_qr_token()
            try:
                execute(
                    """
                    INSERT INTO students
                        (full_name, roll_number, class_id, student_phone, father_name, parent_phone, qr_code)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    """,
                    (full_name, roll_number, cid, student_phone, father_name, parent_phone, qr_code),
                )
                added += 1
            except pymysql.IntegrityError:
                skipped += 1
                errors.append(f"Row {idx}: roll number '{roll_number}' already exists.")

        log_activity("IMPORT_STUDENTS_CSV", "student", None, f"Imported {added} students, skipped {skipped}")
        flash(f"CSV Import complete: {added} added, {skipped} skipped.", "success" if added > 0 else "warning")
        return render_template("students/import.html", classes=classes, errors=errors[:30])

    return render_template("students/import.html", classes=classes, errors=[])


@student_bp.route("/sample-csv")
@roles_required("admin")
def sample_csv():
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["full_name", "roll_number", "class_name", "section", "student_phone", "father_name", "parent_phone"])
    writer.writerow(["Ali Raza", "9A-101", "Grade 9", "A", "03001234567", "Raza Ahmed", "03007654321"])
    writer.writerow(["Sara Malik", "9A-102", "Grade 9", "A", "03011234567", "Imran Malik", "03017654321"])
    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=students_sample.csv"},
    )


@student_bp.route("/<int:student_id>/qr.png")
@login_required
def student_qr_png(student_id):
    user = get_current_user()
    student = query_one("SELECT id, class_id, qr_code FROM students WHERE id = %s", (student_id,))
    if not student:
        abort(404)
    if not can_access_class(user, student["class_id"]):
        abort(403)
    png_bytes = generate_qr_png_bytes(student["qr_code"])
    return Response(png_bytes, mimetype="image/png")


@student_bp.route("/qr-cards")
@login_required
def qr_cards():
    user = get_current_user()
    class_id = request.args.get("class_id", type=int)
    classes = get_accessible_classes(user)
    if not class_id and classes:
        class_id = classes[0]["id"]
    if class_id and not can_access_class(user, class_id):
        abort(403)

    selected_class = query_one("SELECT * FROM classes WHERE id = %s", (class_id,)) if class_id else None
    students = []
    if class_id:
        rows = query_all(
            """
            SELECT s.*, c.class_name, c.section
            FROM students s
            INNER JOIN classes c ON c.id = s.class_id
            WHERE s.class_id = %s AND s.is_active = 1
            ORDER BY s.roll_number
            """,
            (class_id,),
        )
        for r in rows:
            r["qr_data_uri"] = generate_qr_data_uri(r["qr_code"], box_size=5, border=2)
            students.append(r)

    settings = get_settings_dict()
    return render_template(
        "students/qr_cards.html",
        classes=classes,
        selected_class=selected_class,
        students=students,
        school_name=settings.get("school_name", "FMS Group of Colleges"),
    )
