# Smart Attendance System (Flask + MySQL + HTML/CSS/JS)

A complete, web-based **Smart Attendance System** for schools. Teachers open the website link in any phone browser and scan student QR codes using the camera—no mobile app required.

---

## Features Included

- **Roles & Server-Side Permissions**
  - **Admin**: Full control over users (add/edit/delete/change roles/reset passwords), classes, students, CSV import, attendance, settings, SMS queue, reports, and activity logs.
  - **Principal**: View all classes, attendance, reports, SMS queue, and activity logs; manage **teachers** and **class in-charges** only (cannot edit/delete admins or principals).
  - **Class In-Charge (Teacher)**: Manage students, attendance, and academic calendar for their assigned in-charge class(es).
  - **Normal Teacher**: Scan attendance and manage academic calendar for assigned class(es) only.
  - **First-time `/setup` page** creates the first Admin account and disables itself automatically afterward.
  - **Last Admin Protection**: Enforced in **both** Python routes and MySQL triggers (`trg_prevent_last_admin_delete`, `trg_prevent_last_admin_demote`).
  - **Activity Log**: Records who changed what and when.
  - **Hashed Passwords**: Uses `werkzeug.security` password hashing.

- **Admin Panel (Nothing Hardcoded)**
  - Add/edit/delete classes & sections, assign in-charges and teachers.
  - Add/edit/delete students individually or bulk import from CSV (`/students/import`, sample CSV included).
  - Auto-generated unique QR code per student (both in Python and MySQL `BEFORE INSERT` trigger).
  - Printable class QR ID card sheet (`/students/qr-cards`).
  - Editable school settings: school name, start time, auto-absent closing time, SMS sender SIM number (`03422505699`).

- **Attendance (MySQL Stored Procedures, Triggers & Views)**
  - Browser camera QR scanner (`html5-qrcode`) + manual roll number entry fallback.
  - `sp_mark_attendance`: Marks **present** or **late** based on `settings.school_start_time` (one record per student per day).
  - `sp_mark_absent_students`: Marks all unmarked active students **absent** at closing time (manual button, cron webhook, or scheduled script).
  - `trg_attendance_after_insert`: Automatically queues arrival or absent SMS into `sms_queue`.
  - Views: `vw_attendance_details`, `vw_daily_attendance_summary`, `vw_student_monthly_attendance`, `vw_sms_queue_summary`.

- **School SIM SMS Queue (No Paid Service)**
  - Uses your school's own SIM (`03422505699`) inside an Android phone running an HTTP SMS Gateway app.
  - Gateway URL and API key stay in `.env` (`SMS_GATEWAY_URL`, `SMS_GATEWAY_API_KEY`).
  - Failed messages remain in `sms_queue` for retry from the admin panel or cron script.

- **Academic Calendar**
  - Store `viva`, `assignment`, `test`, and `paper` dates per class.
  - Teachers/principals/admins manage entries at `/calendar-manage`.
  - Parents and students view them publicly at `/calendar` (no login needed).

- **Reports**
  - Daily attendance summary per class + CSV export.
  - Monthly attendance percentage per student + CSV export.

---

## 1. Local Setup (Windows / Linux / Mac)

### Prerequisites
- Python 3.10+
- MySQL 8.0+ (or MariaDB 10.6+ / XAMPP)

### Steps
```bash
# 1. Create and activate virtual environment
python -m venv venv
# Windows PowerShell:
.\venv\Scripts\Activate.ps1
# Linux/Mac:
# source venv/bin/activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. Copy .env.example to .env and fill in your MySQL credentials
copy .env.example .env

# 4. Initialize database schema + sample seed data
python scripts/init_db.py --with-seed

# 5. Start the Flask server
python app.py
```

Open `http://127.0.0.1:5000` in your browser:
1. You will be redirected to `/setup` to create your first **Admin** account.
2. Log in at `/login` and manage your classes, students, teachers, and school timings.

> **Alternative SQL import**: You can also import `sql/schema.sql` and then `sql/seed.sql` directly in MySQL Workbench or phpMyAdmin.

---

## 2. Setting Up the School SIM SMS Gateway (Android Phone)

1. Put your school SIM (`03422505699`) into an Android phone connected to Wi-Fi/mobile data.
2. Install an open-source/free Android HTTP SMS Gateway app such as:
   - **SMS Gate (android-sms-gateway)** or **Traccar SMS Gateway**.
3. Start the gateway server inside the app and copy its:
   - **Gateway URL** (e.g. `http://192.168.1.50:8080/message` on local Wi-Fi, or a public URL/tunnel if the website is hosted online)
   - **API Key / Token**
4. Set them in your `.env` file:
   ```env
   SMS_GATEWAY_URL=http://YOUR_PHONE_OR_TUNNEL_URL/message
   SMS_GATEWAY_API_KEY=your_secret_key
   SMS_GATEWAY_MODE=generic_json
   ```
   *(If using Traccar SMS Gateway, set `SMS_GATEWAY_MODE=traccar`.)*
5. Open **SMS Queue** in the admin panel and click **Send Test** to verify.
6. The phone's SIM number (`03422505699`) is stored in `settings` and editable in **Settings**.

---

## 3. Free Online Hosting Deployment with HTTPS

> Camera QR scanning in phone browsers **requires HTTPS**. The steps below give you a free HTTPS website link you can share with teachers, parents, and students.

### Option A: PythonAnywhere (Easiest Free Flask + MySQL + HTTPS)

1. **Create a free account** at https://www.pythonanywhere.com.
2. **Enable MySQL database**:
   - Go to **Databases** tab → create a MySQL password → note your DB host (`<username>.mysql.pythonanywhere-services.com`), username, and database name (`<username>$smart_attendance`).
3. **Upload / Clone your project**:
   - Open a **Bash console** and clone your GitHub repo (or upload a zip via **Files** tab):
     ```bash
     git clone https://github.com/YOUR_USER/FMS_smart_attendace_web.git
     cd FMS_smart_attendace_web
     python3.10 -m venv venv
     source venv/bin/activate
     pip install -r requirements.txt
     ```
4. **Configure `.env`**:
   ```bash
   cp .env.example .env
   nano .env
   ```
   Set `FLASK_ENV=production`, a strong `SECRET_KEY`, `CRON_SECRET_TOKEN`, your PythonAnywhere MySQL credentials, and your SMS gateway values.
5. **Create tables, triggers, stored procedures, and views**:
   ```bash
   python scripts/init_db.py --with-seed
   ```
   *(Note: on free shared MySQL, if `TRIGGER` privileges are restricted, use Option B with a dedicated free MySQL host like Aiven or TiDB Cloud.)*
6. **Configure the Web App**:
   - Go to **Web** tab → **Add a new web app** → **Manual configuration** → **Python 3.10**.
   - Set **Virtualenv** path to `/home/<username>/FMS_smart_attendace_web/venv`.
   - Open the **WSGI configuration file** and replace its contents with:
     ```python
     import sys
     import os
     from dotenv import load_dotenv

     project_home = '/home/YOUR_USERNAME/FMS_smart_attendace_web'
     if project_home not in sys.path:
         sys.path.insert(0, project_home)

     load_dotenv(os.path.join(project_home, '.env'))
     from app import app as application
     ```
   - Click **Reload**. Your site is now live at **`https://YOUR_USERNAME.pythonanywhere.com`** with **free HTTPS**.
7. **Automate Closing-Time Absent Marking & SMS Retry**:
   - Go to **Tasks** tab → add a Scheduled Task running:
     ```bash
     /home/YOUR_USERNAME/FMS_smart_attendace_web/venv/bin/python /home/YOUR_USERNAME/FMS_smart_attendace_web/scripts/process_tasks.py
     ```
     Or use free https://cron-job.org to ping:
     `https://YOUR_USERNAME.pythonanywhere.com/attendance/cron/mark-absent?token=YOUR_CRON_SECRET_TOKEN`

### Option B: Render (Flask + HTTPS) + Aiven/TiDB Cloud (Free MySQL 8 with Triggers)

1. Create a free MySQL 8 database on **Aiven** or **TiDB Cloud** (note host, port, user, password, DB name, and CA certificate if SSL is required).
2. Push this project to a GitHub repository.
3. On https://render.com → **New Web Service** → connect your GitHub repo:
   - **Build Command**: `pip install -r requirements.txt`
   - **Start Command**: `gunicorn app:app`
   - **Environment Variables**: add all keys from `.env.example` (`FLASK_ENV=production`, `SECRET_KEY`, `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_NAME`, `DB_SSL_CA`, `SMS_GATEWAY_URL`, `SMS_GATEWAY_API_KEY`, `CRON_SECRET_TOKEN`).
4. Run `python scripts/init_db.py --with-seed` once locally pointing `.env` to the cloud MySQL database.
5. Render automatically gives you a free HTTPS URL like `https://fms-smart-attendance.onrender.com`.
6. Use https://cron-job.org (free) to call `/attendance/cron/mark-absent?token=YOUR_CRON_SECRET_TOKEN` every 10–15 minutes after school opening to automatically mark absent students and retry queued SMS.

---

## Project Structure

```
FMS_smart_attendace_web/
├── app.py                   # Flask app factory & entry point
├── config.py                # .env configuration
├── db.py                    # PyMySQL connection & helpers
├── auth.py                  # Server-side RBAC decorators & activity logger
├── routes/                  # Feature blueprints (users, classes, students, attendance, calendar, reports, sms, settings)
├── services/                # QR generator & Android SMS gateway sender
├── sql/                     # schema.sql (tables, triggers, procedures, views) & seed.sql
├── scripts/                 # init_db.py & process_tasks.py (cron)
├── templates/               # Responsive HTML templates
└── static/                  # CSS, JS, and browser QR scanner
```
