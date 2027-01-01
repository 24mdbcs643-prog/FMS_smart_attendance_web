"""Application configuration loaded from environment variables."""
import os
from dotenv import load_dotenv

load_dotenv()


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-change-in-production")
    DEBUG = os.getenv("DEBUG", "False").lower() in ("1", "true", "yes")

    # MySQL database connection settings (supports DB_* or Railway MYSQL* vars)
    DB_HOST = os.getenv("DB_HOST") or os.getenv("MYSQLHOST", "127.0.0.1")
    DB_PORT = int(os.getenv("DB_PORT") or os.getenv("MYSQLPORT", "3306"))
    DB_USER = os.getenv("DB_USER") or os.getenv("MYSQLUSER", "root")
    DB_PASSWORD = os.getenv("DB_PASSWORD") or os.getenv("MYSQLPASSWORD", "")
    DB_NAME = os.getenv("DB_NAME") or os.getenv("MYSQLDATABASE", "smart_attendance")
    DB_SSL_CA = os.getenv("DB_SSL_CA", "").strip() or None

    # Android Phone SMS Gateway settings (no paid SMS service)
    SMS_GATEWAY_URL = os.getenv("SMS_GATEWAY_URL", "").strip()
    SMS_GATEWAY_API_KEY = os.getenv("SMS_GATEWAY_API_KEY", "").strip()
    SMS_GATEWAY_MODE = os.getenv("SMS_GATEWAY_MODE", "generic_json").strip()
    SMS_GATEWAY_TIMEOUT = int(os.getenv("SMS_GATEWAY_TIMEOUT", "10"))
    SMS_MAX_RETRIES = int(os.getenv("SMS_MAX_RETRIES", "3"))

    # Optional token for cron endpoint (/attendance/cron/mark-absent)
    CRON_SECRET_TOKEN = os.getenv("CRON_SECRET_TOKEN", "").strip()

    # Timezone used for attendance dates/times
    APP_TIMEZONE = os.getenv("APP_TIMEZONE", "Asia/Karachi")

    # Optional Google OAuth 2.0 Sign-In (SSO)
    GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID", "").strip()
    GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET", "").strip()

    # Session cookie security (enable SECURE automatically when using HTTPS in prod)
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.getenv("FLASK_ENV", "development") == "production"
    MAX_CONTENT_LENGTH = 5 * 1024 * 1024  # 5 MB CSV upload limit
