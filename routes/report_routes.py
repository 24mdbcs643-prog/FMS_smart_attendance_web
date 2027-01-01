"""Attendance reports (using MySQL views) and CSV exports."""
import csv
import io
from datetime import datetime
from zoneinfo import ZoneInfo
from flask import Blueprint, render_template, request, Response, abort
from config import Config
from db import query_all
from auth import login_required, get_current_user, get_accessible_classes, can_access_class

report_bp = Blueprint("reports", __name__, url_prefix="/reports")


def _today_local():
    try:
        return datetime.now(ZoneInfo(Config.APP_TIMEZONE)).date()
    except Exception:
        return datetime.now().date()


@report_bp.route("/daily")
@login_required
def daily_report():
    user = get_current_user()
    classes = get_accessible_classes(user)
    class_ids = [c["id"] for c in classes]
    selected_date = request.args.get("date") or _today_local().isoformat()
    selected_class_id = request.args.get("class_id", type=int)

    summaries = []
    details = []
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

        summaries = query_all(
            f"""
            SELECT * FROM vw_daily_attendance_summary
            WHERE {' AND '.join(where)}
            ORDER BY class_name, section
            """,
            tuple(params),
        )
        details = query_all(
            f"""
            SELECT * FROM vw_attendance_details
            WHERE {' AND '.join(where)}
            ORDER BY class_name, section, roll_number
            """,
            tuple(params),
        )

    if request.args.get("export") == "csv":
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(["Date", "Class", "Section", "Roll Number", "Student Name", "Father Name", "Status", "Scan Time", "Method"])
        for r in details:
            writer.writerow([
                r["attendance_date"],
                r["class_name"],
                r["section"],
                r["roll_number"],
                r["student_name"],
                r["father_name"],
                r["status"],
                r["scan_time"] or "",
                r["method"],
            ])
        return Response(
            output.getvalue(),
            mimetype="text/csv",
            headers={"Content-Disposition": f"attachment; filename=daily_attendance_{selected_date}.csv"},
        )

    return render_template(
        "reports/daily.html",
        classes=classes,
        selected_date=selected_date,
        selected_class_id=selected_class_id,
        summaries=summaries,
        details=details,
    )


@report_bp.route("/monthly")
@login_required
def monthly_report():
    user = get_current_user()
    classes = get_accessible_classes(user)
    class_ids = [c["id"] for c in classes]
    today = _today_local()

    selected_year = request.args.get("year", type=int) or today.year
    selected_month = request.args.get("month", type=int) or today.month
    selected_class_id = request.args.get("class_id", type=int)

    rows = []
    if class_ids:
        where = ["att_year = %s", "att_month = %s"]
        params = [selected_year, selected_month]
        if selected_class_id:
            if not can_access_class(user, selected_class_id):
                abort(403)
            where.append("class_id = %s")
            params.append(selected_class_id)
        else:
            placeholders = ",".join(["%s"] * len(class_ids))
            where.append(f"class_id IN ({placeholders})")
            params.extend(class_ids)

        rows = query_all(
            f"""
            SELECT * FROM vw_student_monthly_attendance
            WHERE {' AND '.join(where)}
            ORDER BY class_name, section, roll_number
            """,
            tuple(params),
        )

    if request.args.get("export") == "csv":
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(["Year", "Month", "Class", "Section", "Roll Number", "Student Name", "Father Name", "Total Days", "Present", "Late", "Absent", "Percentage (%)"])
        for r in rows:
            writer.writerow([
                r["att_year"],
                r["att_month"],
                r["class_name"],
                r["section"],
                r["roll_number"],
                r["student_name"],
                r["father_name"],
                r["total_days"],
                r["present_days"],
                r["late_days"],
                r["absent_days"],
                r["attendance_percentage"],
            ])
        return Response(
            output.getvalue(),
            mimetype="text/csv",
            headers={"Content-Disposition": f"attachment; filename=monthly_attendance_{selected_year}_{selected_month:02d}.csv"},
        )

    return render_template(
        "reports/monthly.html",
        classes=classes,
        selected_year=selected_year,
        selected_month=selected_month,
        selected_class_id=selected_class_id,
        rows=rows,
    )
