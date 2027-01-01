"""Smart Attendance System - Flask Application Entry Point."""
from flask import Flask, render_template
from authlib.integrations.flask_client import OAuth
from config import Config
from auth import get_current_user
from db import get_settings_dict

oauth = OAuth()

from routes.public_routes import public_bp
from routes.dashboard_routes import dashboard_bp
from routes.user_routes import user_bp
from routes.class_routes import class_bp
from routes.student_routes import student_bp
from routes.attendance_routes import attendance_bp
from routes.calendar_routes import calendar_bp
from routes.report_routes import report_bp
from routes.sms_routes import sms_bp
from routes.settings_routes import settings_bp


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)

    # Register Google OAuth 2.0 (SSO) if credentials are provided in .env
    oauth.init_app(app)
    if Config.GOOGLE_CLIENT_ID and Config.GOOGLE_CLIENT_SECRET:
        oauth.register(
            name="google",
            client_id=Config.GOOGLE_CLIENT_ID,
            client_secret=Config.GOOGLE_CLIENT_SECRET,
            server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
            client_kwargs={"scope": "openid email profile"},
        )

    # Register blueprints
    app.register_blueprint(public_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(user_bp)
    app.register_blueprint(class_bp)
    app.register_blueprint(student_bp)
    app.register_blueprint(attendance_bp)
    app.register_blueprint(calendar_bp)
    app.register_blueprint(report_bp)
    app.register_blueprint(sms_bp)
    app.register_blueprint(settings_bp)

    @app.context_processor
    def inject_globals():
        try:
            school_settings = get_settings_dict()
        except Exception:
            school_settings = {"school_name": "FMS Group of Colleges", "sms_sender_number": "03422505699"}
        try:
            current_user = get_current_user()
        except Exception:
            current_user = None
        return {
            "current_user": current_user,
            "school_settings": school_settings,
        }

    @app.errorhandler(403)
    def forbidden(_err):
        return render_template(
            "errors/error.html",
            code=403,
            title="Access Denied",
            message="You do not have permission to view or perform this action.",
        ), 403

    @app.errorhandler(404)
    def not_found(_err):
        return render_template(
            "errors/error.html",
            code=404,
            title="Page Not Found",
            message="The page you requested does not exist.",
        ), 404

    @app.errorhandler(500)
    def server_error(err):
        detail = getattr(err, "original_exception", None)
        msg = "Something went wrong. Please check server logs and database configuration."
        if detail:
            msg = f"Database / server error: {detail}"
        return render_template(
            "errors/error.html",
            code=500,
            title="Server Error",
            message=msg,
        ), 500

    return app


app = create_app()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=Config.DEBUG)
