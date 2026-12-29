-- ============================================================
-- 明安实验室安全行为智能监测系统
-- MySQL 8.0+ 建库建表脚本
-- 执行方式（项目根目录）：
--   mysql --default-character-set=utf8mb4 -u root -p -e "source database/init.sql"
-- 说明：使用 CREATE TABLE IF NOT EXISTS，不会删除已有数据。
-- ============================================================

CREATE DATABASE IF NOT EXISTS lab_safety
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE lab_safety;

SET NAMES utf8mb4;

-- ---------- 用户 ----------
CREATE TABLE IF NOT EXISTS sys_user (
  id INT NOT NULL AUTO_INCREMENT,
  username VARCHAR(50) NOT NULL,
  password_hash VARCHAR(255) NOT NULL,
  real_name VARCHAR(50) NOT NULL DEFAULT '',
  student_no VARCHAR(30) DEFAULT NULL,
  role VARCHAR(20) NOT NULL DEFAULT 'student',
  phone VARCHAR(20) DEFAULT NULL,
  points_balance INT NOT NULL DEFAULT 100,
  is_active TINYINT(1) NOT NULL DEFAULT 1,
  last_login_at DATETIME DEFAULT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uk_sys_user_username (username),
  UNIQUE KEY uk_sys_user_student_no (student_no),
  KEY ix_sys_user_role (role)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='系统用户';

-- ---------- 实验室 ----------
CREATE TABLE IF NOT EXISTS lab (
  id INT NOT NULL AUTO_INCREMENT,
  name VARCHAR(100) NOT NULL,
  location VARCHAR(200) NOT NULL DEFAULT '',
  manager_id INT DEFAULT NULL,
  open_start TIME NOT NULL DEFAULT '08:00:00',
  open_end TIME NOT NULL DEFAULT '22:00:00',
  status VARCHAR(20) NOT NULL DEFAULT 'active',
  description VARCHAR(255) DEFAULT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  CONSTRAINT fk_lab_manager FOREIGN KEY (manager_id)
    REFERENCES sys_user (id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='实验室';

-- ---------- 摄像头 / 视频源 ----------
CREATE TABLE IF NOT EXISTS camera (
  id INT NOT NULL AUTO_INCREMENT,
  lab_id INT NOT NULL,
  name VARCHAR(100) NOT NULL,
  stream_url VARCHAR(500) NOT NULL DEFAULT '',
  source_type VARCHAR(10) NOT NULL DEFAULT 'file',
  status VARCHAR(20) NOT NULL DEFAULT 'active',
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY ix_camera_lab (lab_id),
  CONSTRAINT fk_camera_lab FOREIGN KEY (lab_id)
    REFERENCES lab (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='摄像头或视频源';

-- ---------- 检测规则 ----------
CREATE TABLE IF NOT EXISTS detect_rule (
  id INT NOT NULL AUTO_INCREMENT,
  lab_id INT NOT NULL,
  camera_id INT DEFAULT NULL,
  name VARCHAR(100) NOT NULL DEFAULT '默认规则',
  required_ppe JSON DEFAULT NULL,
  conf_threshold FLOAT NOT NULL DEFAULT 0.5,
  confirm_frames INT NOT NULL DEFAULT 5,
  cooldown_sec INT NOT NULL DEFAULT 30,
  danger_zone_json JSON DEFAULT NULL,
  intrusion_enabled TINYINT(1) NOT NULL DEFAULT 0,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uk_detect_rule_camera (camera_id),
  KEY ix_detect_rule_lab (lab_id),
  CONSTRAINT fk_rule_lab FOREIGN KEY (lab_id)
    REFERENCES lab (id) ON DELETE CASCADE,
  CONSTRAINT fk_rule_camera FOREIGN KEY (camera_id)
    REFERENCES camera (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='检测规则';

-- ---------- 实验室准入登记 ----------
CREATE TABLE IF NOT EXISTS access_registration (
  id INT NOT NULL AUTO_INCREMENT,
  user_id INT NOT NULL,
  lab_id INT NOT NULL,
  purpose VARCHAR(200) NOT NULL DEFAULT '',
  start_time DATETIME NOT NULL,
  end_time DATETIME NOT NULL,
  status VARCHAR(20) NOT NULL DEFAULT 'pending',
  approver_id INT DEFAULT NULL,
  approved_at DATETIME DEFAULT NULL,
  checkin_time DATETIME DEFAULT NULL,
  checkout_time DATETIME DEFAULT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY ix_access_user (user_id),
  KEY ix_access_lab (lab_id),
  KEY ix_access_status (status),
  CONSTRAINT fk_access_user FOREIGN KEY (user_id)
    REFERENCES sys_user (id) ON DELETE CASCADE,
  CONSTRAINT fk_access_lab FOREIGN KEY (lab_id)
    REFERENCES lab (id) ON DELETE CASCADE,
  CONSTRAINT fk_access_approver FOREIGN KEY (approver_id)
    REFERENCES sys_user (id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='实验室准入登记';

-- ---------- 违规记录 ----------
CREATE TABLE IF NOT EXISTS violation_record (
  id INT NOT NULL AUTO_INCREMENT,
  lab_id INT NOT NULL,
  camera_id INT DEFAULT NULL,
  user_id INT DEFAULT NULL,
  type VARCHAR(30) NOT NULL,
  confidence FLOAT DEFAULT NULL,
  source VARCHAR(20) NOT NULL DEFAULT 'ppe',
  snapshot_path VARCHAR(500) DEFAULT NULL,
  occurred_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  status VARCHAR(20) NOT NULL DEFAULT 'pending',
  confirmed_by INT DEFAULT NULL,
  confirmed_at DATETIME DEFAULT NULL,
  remark VARCHAR(500) DEFAULT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY ix_violation_lab_time (lab_id, occurred_at),
  KEY ix_violation_status_time (status, occurred_at),
  KEY ix_violation_user (user_id),
  KEY ix_violation_type (type),
  KEY ix_violation_source (source),
  CONSTRAINT fk_violation_lab FOREIGN KEY (lab_id)
    REFERENCES lab (id) ON DELETE CASCADE,
  CONSTRAINT fk_violation_camera FOREIGN KEY (camera_id)
    REFERENCES camera (id) ON DELETE SET NULL,
  CONSTRAINT fk_violation_user FOREIGN KEY (user_id)
    REFERENCES sys_user (id) ON DELETE SET NULL,
  CONSTRAINT fk_violation_confirmer FOREIGN KEY (confirmed_by)
    REFERENCES sys_user (id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='违规记录';

-- ---------- 整改单 ----------
CREATE TABLE IF NOT EXISTS rectification_order (
  id INT NOT NULL AUTO_INCREMENT,
  violation_id INT NOT NULL,
  order_no VARCHAR(40) NOT NULL,
  assignee_id INT DEFAULT NULL,
  status VARCHAR(20) NOT NULL DEFAULT 'pending',
  deadline DATETIME DEFAULT NULL,
  measures TEXT DEFAULT NULL,
  reviewer_id INT DEFAULT NULL,
  review_comment VARCHAR(500) DEFAULT NULL,
  started_at DATETIME DEFAULT NULL,
  rectified_at DATETIME DEFAULT NULL,
  reviewed_at DATETIME DEFAULT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uk_rectification_violation (violation_id),
  UNIQUE KEY uk_rectification_order_no (order_no),
  KEY ix_rectification_assignee (assignee_id),
  KEY ix_rectification_status (status),
  CONSTRAINT fk_rectification_violation FOREIGN KEY (violation_id)
    REFERENCES violation_record (id) ON DELETE CASCADE,
  CONSTRAINT fk_rectification_assignee FOREIGN KEY (assignee_id)
    REFERENCES sys_user (id) ON DELETE SET NULL,
  CONSTRAINT fk_rectification_reviewer FOREIGN KEY (reviewer_id)
    REFERENCES sys_user (id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='整改单';

-- ---------- 整改流转日志 ----------
CREATE TABLE IF NOT EXISTS rectification_log (
  id INT NOT NULL AUTO_INCREMENT,
  order_id INT NOT NULL,
  from_status VARCHAR(20) DEFAULT NULL,
  to_status VARCHAR(20) NOT NULL,
  operator_id INT DEFAULT NULL,
  action VARCHAR(50) NOT NULL DEFAULT '',
  remark VARCHAR(500) DEFAULT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY ix_rectification_log_order (order_id),
  CONSTRAINT fk_rectification_log_order FOREIGN KEY (order_id)
    REFERENCES rectification_order (id) ON DELETE CASCADE,
  CONSTRAINT fk_rectification_log_operator FOREIGN KEY (operator_id)
    REFERENCES sys_user (id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='整改流转日志';

-- ---------- 积分规则 ----------
CREATE TABLE IF NOT EXISTS point_rule (
  id INT NOT NULL AUTO_INCREMENT,
  violation_type VARCHAR(30) NOT NULL,
  deduct_points INT NOT NULL DEFAULT 0,
  overdue_extra_points INT NOT NULL DEFAULT 0,
  enabled TINYINT(1) NOT NULL DEFAULT 1,
  description VARCHAR(200) NOT NULL DEFAULT '',
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uk_point_rule_type (violation_type)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='积分规则';

-- ---------- 积分台账 ----------
CREATE TABLE IF NOT EXISTS point_log (
  id INT NOT NULL AUTO_INCREMENT,
  user_id INT NOT NULL,
  change_value INT NOT NULL,
  reason VARCHAR(200) NOT NULL DEFAULT '',
  violation_id INT DEFAULT NULL,
  order_id INT DEFAULT NULL,
  balance_after INT NOT NULL,
  operator_id INT DEFAULT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY ix_point_log_user (user_id),
  CONSTRAINT fk_point_log_user FOREIGN KEY (user_id)
    REFERENCES sys_user (id) ON DELETE CASCADE,
  CONSTRAINT fk_point_log_violation FOREIGN KEY (violation_id)
    REFERENCES violation_record (id) ON DELETE SET NULL,
  CONSTRAINT fk_point_log_order FOREIGN KEY (order_id)
    REFERENCES rectification_order (id) ON DELETE SET NULL,
  CONSTRAINT fk_point_log_operator FOREIGN KEY (operator_id)
    REFERENCES sys_user (id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='积分台账';

-- ---------- 通知 ----------
CREATE TABLE IF NOT EXISTS notification (
  id INT NOT NULL AUTO_INCREMENT,
  user_id INT NOT NULL,
  title VARCHAR(100) NOT NULL,
  content VARCHAR(500) NOT NULL DEFAULT '',
  type VARCHAR(20) NOT NULL DEFAULT 'system',
  biz_id VARCHAR(64) DEFAULT NULL,
  read_at DATETIME DEFAULT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY ix_notification_user (user_id),
  KEY ix_notification_type (type),
  CONSTRAINT fk_notification_user FOREIGN KEY (user_id)
    REFERENCES sys_user (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='站内通知';
