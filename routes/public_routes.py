"""Public routes: home, login, Google Sign-In (SSO), logout, first-time setup, and public academic calendar."""
from flask import Blueprint, render_template, request, redirect, url_for, flash, session, Response
from werkzeug.security import generate_password_hash, check_password_hash
from config import Config
from db import query_one, query_all, execute
from auth import get_current_user, log_activity

public_bp = Blueprint("public", __name__)


def _user_count():
    row = query_one("SELECT COUNT(*) AS cnt FROM users")
    return row["cnt"] if row else 0


def _google_enabled():
    return bool(Config.GOOGLE_CLIENT_ID and Config.GOOGLE_CLIENT_SECRET)


@public_bp.route("/")
def home():
    user = get_current_user()
    if user:
        return redirect(url_for("dashboard.index"))
    if _user_count() == 0:
        return redirect(url_for("public.setup"))
    return redirect(url_for("public.public_calendar"))


@public_bp.route("/setup", methods=["GET", "POST"])
def setup():
    """First-run wizard to create the initial Admin account. Disabled once any user exists."""
    if _user_count() > 0:
        flash("Setup has already been completed. Please log in.", "info")
        return redirect(url_for("public.login"))

    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        username = request.form.get("username", "").strip().lower()
        email = request.form.get("email", "").strip()
        phone = request.form.get("phone", "").strip()
        password = request.form.get("password", "")
        confirm = request.form.get("confirm_password", "")
        school_name = request.form.get("school_name", "").strip()

        if not full_name or not username or not password:
            flash("Full name, username, and password are required.", "danger")
            return render_template("setup.html")
        if len(password) < 6:
            flash("Password must be at least 6 characters.", "danger")
            return render_template("setup.html")
        if password != confirm:
            flash("Passwords do not match.", "danger")
            return render_template("setup.html")

        pw_hash = generate_password_hash(password)
        user_id, _ = execute(
            """
            INSERT INTO users (full_name, username, email, phone, password_hash, role, is_active)
            VALUES (%s, %s, %s, %s, %s, 'admin', 1)
            """,
            (full_name, username, email or None, phone or None, pw_hash),
        )
        if school_name:
            execute(
                """
                INSERT INTO settings (setting_key, setting_value, updated_by)
                VALUES ('school_name', %s, %s)
                ON DUPLICATE KEY UPDATE setting_value = VALUES(setting_value), updated_by = VALUES(updated_by)
                """,
                (school_name, user_id),
            )
        log_activity(
            "INITIAL_SETUP_ADMIN",
            "user",
            user_id,
            f"Created first admin account '{username}'",
            user={"id": user_id, "username": username},
        )
        flash("First Admin account created successfully! Please log in.", "success")
        return redirect(url_for("public.login"))

    return render_template("setup.html")


@public_bp.route("/login", methods=["GET", "POST"])
def login():
    if get_current_user():
        return redirect(url_for("dashboard.index"))
    if _user_count() == 0:
        return redirect(url_for("public.setup"))

    if request.method == "POST":
        username = request.form.get("username", "").strip().lower()
        password = request.form.get("password", "")
        next_url = request.args.get("next") or url_for("dashboard.index")

        user = query_one("SELECT * FROM users WHERE username = %s", (username,))
        if not user or not check_password_hash(user["password_hash"], password):
            flash("Invalid username or password.", "danger")
            return render_template("login.html", google_enabled=_google_enabled())
        if not user["is_active"]:
            flash("Your account is deactivated. Contact the administrator.", "danger")
            return render_template("login.html", google_enabled=_google_enabled())

        session.clear()
        session["user_id"] = user["id"]
        log_activity("LOGIN", "user", user["id"], f"User '{username}' logged in", user=user)
        flash(f"Welcome back, {user['full_name']}!", "success")
        # Prevent open redirect: allow only relative paths
        if next_url.startswith("/"):
            return redirect(next_url)
        return redirect(url_for("dashboard.index"))

    return render_template("login.html", google_enabled=_google_enabled())


@public_bp.route("/login/google")
def login_google():
    """Redirect staff user to Google Sign-In (OAuth 2.0)."""
    if not _google_enabled():
        flash(
            "Google Sign-In is not configured yet. Add GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in .env.",
            "warning",
        )
        return redirect(url_for("public.login"))
    from app import oauth
    redirect_uri = url_for("public.google_callback", _external=True)
    return oauth.google.authorize_redirect(redirect_uri)


@public_bp.route("/login/google/callback")
def google_callback():
    """Handle Google OAuth callback and match email to an existing active staff account."""
    if not _google_enabled():
        return redirect(url_for("public.login"))
    if _user_count() == 0:
        flash("Please complete first-time setup first.", "info")
        return redirect(url_for("public.setup"))

    from app import oauth
    try:
        token = oauth.google.authorize_access_token()
        userinfo = token.get("userinfo") or oauth.google.parse_id_token(token)
    except Exception:
        flash("Google Sign-In failed or was cancelled. Please try again.", "danger")
        return redirect(url_for("public.login"))

    email = (userinfo or {}).get("email", "").strip().lower()
    if not email:
        flash("Google account did not return an email address.", "danger")
        return redirect(url_for("public.login"))

    user = query_one("SELECT * FROM users WHERE LOWER(email) = %s", (email,))
    if not user:
        flash(
            f"No staff account found with email '{email}'. Ask the Admin to add this email to your account.",
            "danger",
        )
        return redirect(url_for("public.login"))
    if not user["is_active"]:
        flash("Your account is deactivated. Contact the administrator.", "danger")
        return redirect(url_for("public.login"))

    session.clear()
    session["user_id"] = user["id"]
    log_activity(
        "LOGIN_GOOGLE",
        "user",
        user["id"],
        f"User '{user['username']}' logged in via Google ({email})",
        user=user,
    )
    flash(f"Welcome back, {user['full_name']}!", "success")
    return redirect(url_for("dashboard.index"))


@public_bp.route("/logout", methods=["POST", "GET"])
def logout():
    user = get_current_user()
    if user:
        log_activity("LOGOUT", "user", user["id"], f"User '{user['username']}' logged out", user=user)
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("public.login"))


@public_bp.route("/calendar")
def public_calendar():
    """Simple public academic calendar page for parents and students by class."""
    classes = query_all(
        "SELECT id, class_name, section FROM classes WHERE is_active = 1 ORDER BY class_name, section"
    )
    selected_class_id = request.args.get("class_id", type=int)
    selected_type = request.args.get("entry_type", "").strip().lower()

    params = []
    where = ["c.is_active = 1"]
    if selected_class_id:
        where.append("ac.class_id = %s")
        params.append(selected_class_id)
    if selected_type in ("viva", "assignment", "test", "paper"):
        where.append("ac.entry_type = %s")
        params.append(selected_type)

    entries = query_all(
        f"""
        SELECT ac.*, c.class_name, c.section
        FROM academic_calendar ac
        INNER JOIN classes c ON c.id = ac.class_id
        WHERE {' AND '.join(where)}
        ORDER BY ac.event_date ASC, ac.event_time ASC
        """,
        tuple(params),
    )

    return render_template(
        "public_calendar.html",
        classes=classes,
        entries=entries,
        selected_class_id=selected_class_id,
        selected_type=selected_type,
    )


@public_bp.route("/robots.txt")
def robots_txt():
    """Serve robots.txt so search engines know which public pages to index."""
    base_url = request.url_root.rstrip("/")
    lines = [
        "User-agent: *",
        "Allow: /",
        "Allow: /calendar",
        "Allow: /login",
        "Disallow: /setup",
        "Disallow: /dashboard",
        "Disallow: /attendance",
        "Disallow: /students",
        "Disallow: /classes",
        "Disallow: /users",
        "Disallow: /reports",
        "Disallow: /sms",
        "Disallow: /settings",
        "Disallow: /logs",
        f"Sitemap: {base_url}/sitemap.xml",
    ]
    return Response("\n".join(lines) + "\n", mimetype="text/plain")


@public_bp.route("/sitemap.xml")
def sitemap_xml():
    """Serve a dynamic XML sitemap for Google Search Console."""
    base_url = request.url_root.rstrip("/")
    pages = [
        (f"{base_url}/", "daily", "1.0"),
        (f"{base_url}/calendar", "daily", "0.9"),
        (f"{base_url}/login", "monthly", "0.7"),
    ]
    urls_xml = "\n".join(
        f"  <url>\n    <loc>{loc}</loc>\n    <changefreq>{freq}</changefreq>\n    <priority>{prio}</priority>\n  </url>"
        for loc, freq, prio in pages
    )
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f"{urls_xml}\n"
        "</urlset>\n"
    )
    return Response(xml, mimetype="application/xml")

