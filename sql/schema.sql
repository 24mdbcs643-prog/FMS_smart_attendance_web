-- ============================================================================
-- Smart Attendance System - MySQL Database Schema
-- Includes: Tables, Triggers, Stored Procedures, and Views
-- Compatible with MySQL 8.0+ / MariaDB 10.6+
-- ============================================================================

CREATE DATABASE IF NOT EXISTS smart_attendance
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE smart_attendance;

-- ----------------------------------------------------------------------------
-- 1. USERS TABLE (Roles: admin, principal, teacher)
-- ----------------------------------------------------------------------------
SET FOREIGN_KEY_CHECKS = 0;
DROP TABLE IF EXISTS activity_logs;
DROP TABLE IF EXISTS sms_queue;
DROP TABLE IF EXISTS attendance;
DROP TABLE IF EXISTS academic_calendar;
DROP TABLE IF EXISTS teacher_classes;
DROP TABLE IF EXISTS students;
DROP TABLE IF EXISTS classes;
DROP TABLE IF EXISTS settings;
DROP TABLE IF EXISTS users;
SET FOREIGN_KEY_CHECKS = 1;

CREATE TABLE users (
    id INT AUTO_INCREMENT PRIMARY KEY,
    full_name VARCHAR(120) NOT NULL,
    username VARCHAR(60) NOT NULL UNIQUE,
    email VARCHAR(150) DEFAULT NULL,
    phone VARCHAR(30) DEFAULT NULL,
    password_hash VARCHAR(255) NOT NULL,
    role ENUM('admin', 'principal', 'teacher') NOT NULL DEFAULT 'teacher',
    is_active TINYINT(1) NOT NULL DEFAULT 1,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_users_role (role),
    INDEX idx_users_active (is_active)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------------------------------------------------------
-- 2. SETTINGS TABLE (No hardcoded school settings)
-- ----------------------------------------------------------------------------
CREATE TABLE settings (
    setting_key VARCHAR(80) PRIMARY KEY,
    setting_value TEXT NOT NULL,
    description VARCHAR(255) DEFAULT NULL,
    updated_by INT DEFAULT NULL,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_settings_updated_by
        FOREIGN KEY (updated_by) REFERENCES users(id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------------------------------------------------------
-- 3. CLASSES & SECTIONS TABLE
-- ----------------------------------------------------------------------------
CREATE TABLE classes (
    id INT AUTO_INCREMENT PRIMARY KEY,
    class_name VARCHAR(60) NOT NULL,
    section VARCHAR(20) NOT NULL DEFAULT 'A',
    incharge_teacher_id INT DEFAULT NULL,
    is_active TINYINT(1) NOT NULL DEFAULT 1,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uq_class_section (class_name, section),
    CONSTRAINT fk_classes_incharge
        FOREIGN KEY (incharge_teacher_id) REFERENCES users(id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------------------------------------------------------
-- 4. TEACHER-TO-CLASS ASSIGNMENTS (Many-to-Many)
-- ----------------------------------------------------------------------------
CREATE TABLE teacher_classes (
    id INT AUTO_INCREMENT PRIMARY KEY,
    teacher_id INT NOT NULL,
    class_id INT NOT NULL,
    assigned_by INT DEFAULT NULL,
    assigned_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uq_teacher_class (teacher_id, class_id),
    CONSTRAINT fk_tc_teacher
        FOREIGN KEY (teacher_id) REFERENCES users(id) ON DELETE CASCADE,
    CONSTRAINT fk_tc_class
        FOREIGN KEY (class_id) REFERENCES classes(id) ON DELETE CASCADE,
    CONSTRAINT fk_tc_assigned_by
        FOREIGN KEY (assigned_by) REFERENCES users(id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------------------------------------------------------
-- 5. STUDENTS TABLE
-- ----------------------------------------------------------------------------
CREATE TABLE students (
    id INT AUTO_INCREMENT PRIMARY KEY,
    full_name VARCHAR(120) NOT NULL,
    roll_number VARCHAR(40) NOT NULL UNIQUE,
    class_id INT NOT NULL,
    student_phone VARCHAR(30) DEFAULT NULL,
    father_name VARCHAR(120) NOT NULL,
    parent_phone VARCHAR(30) NOT NULL,
    qr_code VARCHAR(64) NOT NULL UNIQUE,
    is_active TINYINT(1) NOT NULL DEFAULT 1,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_students_class (class_id),
    INDEX idx_students_roll (roll_number),
    INDEX idx_students_qr (qr_code),
    CONSTRAINT fk_students_class
        FOREIGN KEY (class_id) REFERENCES classes(id) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------------------------------------------------------
-- 6. ATTENDANCE TABLE (One record per student per day)
-- ----------------------------------------------------------------------------
CREATE TABLE attendance (
    id INT AUTO_INCREMENT PRIMARY KEY,
    student_id INT NOT NULL,
    attendance_date DATE NOT NULL,
    scan_time TIME DEFAULT NULL,
    status ENUM('present', 'late', 'absent') NOT NULL,
    method ENUM('qr', 'manual', 'auto_absent') NOT NULL DEFAULT 'qr',
    marked_by INT DEFAULT NULL,
    notes VARCHAR(255) DEFAULT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uq_student_date (student_id, attendance_date),
    INDEX idx_attendance_date (attendance_date),
    INDEX idx_attendance_status (status),
    CONSTRAINT fk_attendance_student
        FOREIGN KEY (student_id) REFERENCES students(id) ON DELETE CASCADE,
    CONSTRAINT fk_attendance_marked_by
        FOREIGN KEY (marked_by) REFERENCES users(id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------------------------------------------------------
-- 7. SMS QUEUE TABLE (School SIM Gateway - Retryable Queue)
-- ----------------------------------------------------------------------------
CREATE TABLE sms_queue (
    id INT AUTO_INCREMENT PRIMARY KEY,
    attendance_id INT DEFAULT NULL,
    student_id INT DEFAULT NULL,
    recipient_phone VARCHAR(30) NOT NULL,
    sender_number VARCHAR(30) NOT NULL DEFAULT '03422505699',
    message_text TEXT NOT NULL,
    status ENUM('pending', 'sent', 'failed') NOT NULL DEFAULT 'pending',
    retry_count INT NOT NULL DEFAULT 0,
    last_error TEXT DEFAULT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    sent_at TIMESTAMP NULL DEFAULT NULL,
    INDEX idx_sms_status (status),
    INDEX idx_sms_created (created_at),
    CONSTRAINT fk_sms_attendance
        FOREIGN KEY (attendance_id) REFERENCES attendance(id) ON DELETE SET NULL,
    CONSTRAINT fk_sms_student
        FOREIGN KEY (student_id) REFERENCES students(id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------------------------------------------------------
-- 8. ACADEMIC CALENDAR TABLE (Publicly viewable per class)
-- ----------------------------------------------------------------------------
CREATE TABLE academic_calendar (
    id INT AUTO_INCREMENT PRIMARY KEY,
    class_id INT NOT NULL,
    subject VARCHAR(100) NOT NULL,
    entry_type ENUM('viva', 'assignment', 'test', 'paper') NOT NULL,
    event_date DATE NOT NULL,
    event_time TIME DEFAULT NULL,
    notes TEXT DEFAULT NULL,
    created_by INT DEFAULT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_calendar_class_date (class_id, event_date),
    INDEX idx_calendar_type (entry_type),
    CONSTRAINT fk_calendar_class
        FOREIGN KEY (class_id) REFERENCES classes(id) ON DELETE CASCADE,
    CONSTRAINT fk_calendar_created_by
        FOREIGN KEY (created_by) REFERENCES users(id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------------------------------------------------------
-- 9. ACTIVITY LOGS TABLE (Audit trail: who changed what and when)
-- ----------------------------------------------------------------------------
CREATE TABLE activity_logs (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT DEFAULT NULL,
    username VARCHAR(60) DEFAULT NULL,
    action VARCHAR(80) NOT NULL,
    entity_type VARCHAR(50) DEFAULT NULL,
    entity_id INT DEFAULT NULL,
    details TEXT DEFAULT NULL,
    ip_address VARCHAR(45) DEFAULT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_logs_user (user_id),
    INDEX idx_logs_created (created_at),
    CONSTRAINT fk_logs_user
        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ============================================================================
-- TRIGGERS
-- ============================================================================
DELIMITER $$

-- Trigger 1: Prevent deleting the last active admin
DROP TRIGGER IF EXISTS trg_prevent_last_admin_delete$$
CREATE TRIGGER trg_prevent_last_admin_delete
BEFORE DELETE ON users
FOR EACH ROW
BEGIN
    DECLARE v_admin_count INT;
    IF OLD.role = 'admin' THEN
        SELECT COUNT(*) INTO v_admin_count
        FROM users
        WHERE role = 'admin' AND is_active = 1 AND id <> OLD.id;
        IF v_admin_count = 0 THEN
            SIGNAL SQLSTATE '45000'
                SET MESSAGE_TEXT = 'Cannot delete the last active admin account.';
        END IF;
    END IF;
END$$

-- Trigger 2: Prevent demoting or deactivating the last active admin
DROP TRIGGER IF EXISTS trg_prevent_last_admin_demote$$
CREATE TRIGGER trg_prevent_last_admin_demote
BEFORE UPDATE ON users
FOR EACH ROW
BEGIN
    DECLARE v_admin_count INT;
    IF OLD.role = 'admin' AND OLD.is_active = 1
       AND (NEW.role <> 'admin' OR NEW.is_active = 0) THEN
        SELECT COUNT(*) INTO v_admin_count
        FROM users
        WHERE role = 'admin' AND is_active = 1 AND id <> OLD.id;
        IF v_admin_count = 0 THEN
            SIGNAL SQLSTATE '45000'
                SET MESSAGE_TEXT = 'Cannot demote or deactivate the last active admin account.';
        END IF;
    END IF;
END$$

-- Trigger 3: Auto-generate a unique QR token if blank on student insert
DROP TRIGGER IF EXISTS trg_students_before_insert$$
CREATE TRIGGER trg_students_before_insert
BEFORE INSERT ON students
FOR EACH ROW
BEGIN
    IF NEW.qr_code IS NULL OR TRIM(NEW.qr_code) = '' THEN
        SET NEW.qr_code = UPPER(CONCAT('QR-', SUBSTRING(REPLACE(UUID(), '-', ''), 1, 16)));
    END IF;
END$$

-- Trigger 4: After inserting attendance, automatically queue SMS to parent
DROP TRIGGER IF EXISTS trg_attendance_after_insert$$
CREATE TRIGGER trg_attendance_after_insert
AFTER INSERT ON attendance
FOR EACH ROW
BEGIN
    DECLARE v_student_name VARCHAR(120);
    DECLARE v_roll_no VARCHAR(40);
    DECLARE v_parent_phone VARCHAR(30);
    DECLARE v_school_name VARCHAR(150) DEFAULT 'School';
    DECLARE v_sender_num VARCHAR(30) DEFAULT '03422505699';
    DECLARE v_sms_enabled VARCHAR(10) DEFAULT '1';
    DECLARE v_msg TEXT;

    SELECT setting_value INTO v_sms_enabled
    FROM settings WHERE setting_key = 'sms_enabled' LIMIT 1;

    IF v_sms_enabled = '1' THEN
        SELECT full_name, roll_number, parent_phone
          INTO v_student_name, v_roll_no, v_parent_phone
        FROM students WHERE id = NEW.student_id;

        SELECT COALESCE(setting_value, 'School') INTO v_school_name
        FROM settings WHERE setting_key = 'school_name' LIMIT 1;

        SELECT COALESCE(setting_value, '03422505699') INTO v_sender_num
        FROM settings WHERE setting_key = 'sms_sender_number' LIMIT 1;

        IF v_parent_phone IS NOT NULL AND TRIM(v_parent_phone) <> '' THEN
            IF NEW.status IN ('present', 'late') THEN
                SET v_msg = CONCAT(
                    v_school_name, ': ', v_student_name,
                    ' (Roll #', v_roll_no, ') arrived at school at ',
                    TIME_FORMAT(COALESCE(NEW.scan_time, CURRENT_TIME()), '%h:%i %p'),
                    ' on ', DATE_FORMAT(NEW.attendance_date, '%d-%b-%Y'),
                    IF(NEW.status = 'late', ' (Late).', ' (On Time).')
                );
            ELSE
                SET v_msg = CONCAT(
                    v_school_name, ': Absent Alert - ', v_student_name,
                    ' (Roll #', v_roll_no, ') did not come to school today (',
                    DATE_FORMAT(NEW.attendance_date, '%d-%b-%Y'), ').'
                );
            END IF;

            INSERT INTO sms_queue (
                attendance_id, student_id, recipient_phone,
                sender_number, message_text, status
            ) VALUES (
                NEW.id, NEW.student_id, v_parent_phone,
                v_sender_num, v_msg, 'pending'
            );
        END IF;
    END IF;
END$$

-- ============================================================================
-- STORED PROCEDURES
-- ============================================================================

-- Procedure 1: Mark a single student present or late (enforces once per day)
DROP PROCEDURE IF EXISTS sp_mark_attendance$$
CREATE PROCEDURE sp_mark_attendance(
    IN p_student_id INT,
    IN p_marked_by INT,
    IN p_date DATE,
    IN p_time TIME,
    IN p_method VARCHAR(20),
    OUT p_status VARCHAR(20),
    OUT p_message VARCHAR(255)
)
BEGIN
    DECLARE v_exists INT DEFAULT 0;
    DECLARE v_start_time TIME DEFAULT '08:00:00';
    DECLARE v_existing_status VARCHAR(20);
    DECLARE v_existing_time TIME;
    DECLARE v_student_active TINYINT DEFAULT 0;
    DECLARE v_student_name VARCHAR(120);
    DECLARE v_safe_method VARCHAR(20);
    DECLARE v_start_str VARCHAR(20);

    SELECT COUNT(*), MAX(is_active), MAX(full_name)
      INTO v_exists, v_student_active, v_student_name
    FROM students WHERE id = p_student_id;

    IF v_exists = 0 THEN
        SET p_status = 'error';
        SET p_message = 'Student not found.';
    ELSEIF v_student_active = 0 THEN
        SET p_status = 'error';
        SET p_message = CONCAT('Student ', v_student_name, ' is inactive.');
    ELSE
        SELECT status, scan_time
          INTO v_existing_status, v_existing_time
        FROM attendance
        WHERE student_id = p_student_id AND attendance_date = p_date
        LIMIT 1;

        IF v_existing_status IS NOT NULL THEN
            SET p_status = 'already_marked';
            SET p_message = CONCAT(
                v_student_name, ' is already marked ', UPPER(v_existing_status),
                IF(v_existing_time IS NOT NULL,
                   CONCAT(' at ', TIME_FORMAT(v_existing_time, '%h:%i %p')),
                   ''),
                ' today.'
            );
        ELSE
            SELECT setting_value INTO v_start_str
            FROM settings WHERE setting_key = 'school_start_time' LIMIT 1;

            IF v_start_str IS NOT NULL AND v_start_str <> '' THEN
                SET v_start_time = STR_TO_DATE(v_start_str, '%H:%i');
                IF v_start_time IS NULL THEN
                    SET v_start_time = TIME(v_start_str);
                END IF;
            END IF;

            IF p_time > v_start_time THEN
                SET p_status = 'late';
            ELSE
                SET p_status = 'present';
            END IF;

            SET v_safe_method = IF(p_method IN ('qr', 'manual', 'auto_absent'), p_method, 'manual');

            INSERT INTO attendance (
                student_id, attendance_date, scan_time, status, method, marked_by
            ) VALUES (
                p_student_id, p_date, p_time, p_status, v_safe_method, p_marked_by
            );

            SET p_message = CONCAT(
                v_student_name, ' marked ', UPPER(p_status),
                ' at ', TIME_FORMAT(p_time, '%h:%i %p'), '.'
            );
        END IF;
    END IF;
END$$

-- Procedure 2: Mark all unmarked active students as absent for a given date
DROP PROCEDURE IF EXISTS sp_mark_absent_students$$
CREATE PROCEDURE sp_mark_absent_students(
    IN p_date DATE,
    IN p_marked_by INT,
    OUT p_absent_count INT
)
BEGIN
    INSERT INTO attendance (
        student_id, attendance_date, scan_time, status, method, marked_by, notes
    )
    SELECT
        s.id,
        p_date,
        NULL,
        'absent',
        'auto_absent',
        p_marked_by,
        'Automatically marked absent after closing time'
    FROM students s
    INNER JOIN classes c ON c.id = s.class_id AND c.is_active = 1
    LEFT JOIN attendance a
           ON a.student_id = s.id AND a.attendance_date = p_date
    WHERE s.is_active = 1
      AND a.id IS NULL;

    SET p_absent_count = ROW_COUNT();
END$$

DELIMITER ;

-- ============================================================================
-- VIEWS
-- ============================================================================

-- View 1: Detailed attendance records
CREATE OR REPLACE VIEW vw_attendance_details AS
SELECT
    a.id AS attendance_id,
    a.attendance_date,
    a.scan_time,
    a.status,
    a.method,
    a.notes,
    a.created_at,
    s.id AS student_id,
    s.full_name AS student_name,
    s.roll_number,
    s.father_name,
    s.parent_phone,
    c.id AS class_id,
    c.class_name,
    c.section,
    u.full_name AS marked_by_name,
    u.role AS marked_by_role
FROM attendance a
INNER JOIN students s ON s.id = a.student_id
INNER JOIN classes c ON c.id = s.class_id
LEFT JOIN users u ON u.id = a.marked_by;

-- View 2: Daily attendance summary per class
CREATE OR REPLACE VIEW vw_daily_attendance_summary AS
SELECT
    c.id AS class_id,
    c.class_name,
    c.section,
    a.attendance_date,
    (SELECT COUNT(*) FROM students st WHERE st.class_id = c.id AND st.is_active = 1) AS total_students,
    SUM(CASE WHEN a.status = 'present' THEN 1 ELSE 0 END) AS present_count,
    SUM(CASE WHEN a.status = 'late' THEN 1 ELSE 0 END) AS late_count,
    SUM(CASE WHEN a.status = 'absent' THEN 1 ELSE 0 END) AS absent_count,
    SUM(CASE WHEN a.status IN ('present', 'late') THEN 1 ELSE 0 END) AS attended_count,
    ROUND(
        SUM(CASE WHEN a.status IN ('present', 'late') THEN 1 ELSE 0 END) * 100.0 /
        NULLIF(COUNT(a.id), 0),
        1
    ) AS attendance_percentage
FROM classes c
INNER JOIN students s ON s.class_id = c.id AND s.is_active = 1
INNER JOIN attendance a ON a.student_id = s.id
GROUP BY c.id, c.class_name, c.section, a.attendance_date;

-- View 3: Monthly attendance percentage per student
CREATE OR REPLACE VIEW vw_student_monthly_attendance AS
SELECT
    s.id AS student_id,
    s.full_name AS student_name,
    s.roll_number,
    s.father_name,
    s.parent_phone,
    c.id AS class_id,
    c.class_name,
    c.section,
    YEAR(a.attendance_date) AS att_year,
    MONTH(a.attendance_date) AS att_month,
    COUNT(a.id) AS total_days,
    SUM(CASE WHEN a.status = 'present' THEN 1 ELSE 0 END) AS present_days,
    SUM(CASE WHEN a.status = 'late' THEN 1 ELSE 0 END) AS late_days,
    SUM(CASE WHEN a.status = 'absent' THEN 1 ELSE 0 END) AS absent_days,
    ROUND(
        SUM(CASE WHEN a.status IN ('present', 'late') THEN 1 ELSE 0 END) * 100.0 /
        NULLIF(COUNT(a.id), 0),
        2
    ) AS attendance_percentage
FROM students s
INNER JOIN classes c ON c.id = s.class_id
INNER JOIN attendance a ON a.student_id = s.id
GROUP BY
    s.id, s.full_name, s.roll_number, s.father_name, s.parent_phone,
    c.id, c.class_name, c.section,
    YEAR(a.attendance_date), MONTH(a.attendance_date);

-- View 4: SMS queue summary counts
CREATE OR REPLACE VIEW vw_sms_queue_summary AS
SELECT
    COUNT(*) AS total_messages,
    SUM(CASE WHEN status = 'pending' THEN 1 ELSE 0 END) AS pending_count,
    SUM(CASE WHEN status = 'sent' THEN 1 ELSE 0 END) AS sent_count,
    SUM(CASE WHEN status = 'failed' THEN 1 ELSE 0 END) AS failed_count
FROM sms_queue;

-- ============================================================================
-- DEFAULT SETTINGS (Required baseline; editable in Admin Settings panel)
-- ============================================================================
INSERT INTO settings (setting_key, setting_value, description) VALUES
('school_name', 'FMS Group of Colleges', 'College name shown on site, QR cards, and SMS messages'),
('school_start_time', '08:00', 'Students arriving after this time (24h HH:MM) are marked Late'),
('closing_time', '10:30', 'After this time (24h HH:MM), unmarked students are auto-marked Absent'),
('sms_sender_number', '03422505699', 'School SIM phone number inside the Android SMS Gateway phone'),
('sms_enabled', '1', '1 = Queue SMS notifications automatically, 0 = Disabled')
ON DUPLICATE KEY UPDATE description = VALUES(description);
