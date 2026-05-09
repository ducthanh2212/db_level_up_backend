-- DEWS database initialization script
-- Creates schema + seed occupation_lookup + 1 admin user.

-- Use DB created by docker env: MYSQL_DATABASE=dews_db

SET NAMES utf8mb4;
SET FOREIGN_KEY_CHECKS = 0;

DROP TABLE IF EXISTS ml_predictions;
DROP TABLE IF EXISTS ml_models;
DROP TABLE IF EXISTS fact_behavior_engagement;
DROP TABLE IF EXISTS fact_academic_results;
DROP TABLE IF EXISTS fact_enrollment_status;
DROP TABLE IF EXISTS dim_family_background;
DROP TABLE IF EXISTS dim_students;
DROP TABLE IF EXISTS occupation_lookup;
DROP TABLE IF EXISTS users;

SET FOREIGN_KEY_CHECKS = 1;

-- 1) occupation_lookup
CREATE TABLE occupation_lookup (
  code INT NOT NULL,
  name_en VARCHAR(100) NULL,
  name_vi VARCHAR(100) NULL,
  socioeconomic_level VARCHAR(20) NULL,
  PRIMARY KEY (code)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 2) dim_students
CREATE TABLE dim_students (
  student_id VARCHAR(20) NOT NULL,
  full_name VARCHAR(100) NOT NULL,
  date_of_birth DATE NULL,
  enrollment_age INT NULL,
  gender TINYINT NULL,
  ethnicity_code INT NULL,
  distance_to_school VARCHAR(20) NULL,
  is_orphan TINYINT NOT NULL DEFAULT 0,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (student_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 3) dim_family_background
CREATE TABLE dim_family_background (
  family_id INT NOT NULL AUTO_INCREMENT,
  student_id VARCHAR(20) NOT NULL,
  father_occupation_code INT NULL,
  father_age INT NULL,
  mother_occupation_code INT NULL,
  mother_age INT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (family_id),
  UNIQUE KEY uq_family_student (student_id),
  CONSTRAINT fk_family_student FOREIGN KEY (student_id) REFERENCES dim_students(student_id) ON DELETE CASCADE,
  CONSTRAINT fk_family_father_occ FOREIGN KEY (father_occupation_code) REFERENCES occupation_lookup(code),
  CONSTRAINT fk_family_mother_occ FOREIGN KEY (mother_occupation_code) REFERENCES occupation_lookup(code)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 4) fact_academic_results
CREATE TABLE fact_academic_results (
  record_id INT NOT NULL AUTO_INCREMENT,
  student_id VARCHAR(20) NOT NULL,
  academic_year VARCHAR(15) NOT NULL,
  class_id VARCHAR(10) NULL,
  score_math DECIMAL(4,2) NULL,
  score_literature DECIMAL(4,2) NULL,
  score_english DECIMAL(4,2) NULL,
  gpa DECIMAL(4,2) NULL,
  failed_subjects_count INT NOT NULL DEFAULT 0,
  critical_failed_count INT NOT NULL DEFAULT 0,
  academic_rank_code INT NULL,
  academic_honor_code INT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (record_id),
  KEY idx_academic_student (student_id),
  UNIQUE KEY uq_academic_student_year (student_id, academic_year),
  CONSTRAINT fk_academic_student FOREIGN KEY (student_id) REFERENCES dim_students(student_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 5) fact_behavior_engagement
CREATE TABLE fact_behavior_engagement (
  behavior_id INT NOT NULL AUTO_INCREMENT,
  student_id VARCHAR(20) NOT NULL,
  semester VARCHAR(10) NOT NULL,
  academic_year VARCHAR(15) NOT NULL,
  absent_days INT NOT NULL DEFAULT 0,
  conduct_rank_code INT NULL,
  total_assignments DECIMAL(5,2) NULL,
  total_time_online DECIMAL(10,2) NULL,
  engagement_trend DECIMAL(4,2) NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (behavior_id),
  KEY idx_behavior_student (student_id),
  UNIQUE KEY uq_behavior_student_year_sem (student_id, academic_year, semester),
  CONSTRAINT fk_behavior_student FOREIGN KEY (student_id) REFERENCES dim_students(student_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 6) fact_enrollment_status
CREATE TABLE fact_enrollment_status (
  status_id INT NOT NULL AUTO_INCREMENT,
  student_id VARCHAR(20) NOT NULL,
  original_status VARCHAR(50) NULL,
  dropout_reason VARCHAR(255) NULL,
  promotion_result VARCHAR(50) NULL,
  previous_retained TINYINT NOT NULL DEFAULT 0,
  target VARCHAR(20) NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (status_id),
  UNIQUE KEY uq_enrollment_student (student_id),
  CONSTRAINT fk_enroll_student FOREIGN KEY (student_id) REFERENCES dim_students(student_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 7) ml_models
CREATE TABLE ml_models (
  model_id INT NOT NULL AUTO_INCREMENT,
  model_name VARCHAR(50) NULL,
  file_path VARCHAR(255) NULL,
  f1_score DECIMAL(5,4) NULL,
  auc_roc DECIMAL(5,4) NULL,
  accuracy DECIMAL(5,4) NULL,
  confusion_matrix JSON NULL,
  is_active TINYINT NOT NULL DEFAULT 0,
  smote_applied TINYINT NULL,
  trained_at DATETIME NULL,
  PRIMARY KEY (model_id),
  KEY idx_ml_models_active (is_active)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 8) ml_predictions
CREATE TABLE ml_predictions (
  prediction_id INT NOT NULL AUTO_INCREMENT,
  student_id VARCHAR(20) NOT NULL,
  model_id INT NULL,
  prob_dropout DECIMAL(5,4) NULL,
  prob_enrolled DECIMAL(5,4) NULL,
  prob_graduate DECIMAL(5,4) NULL,
  predicted_label VARCHAR(20) NULL,
  top_features JSON NULL,
  predicted_at DATETIME NULL,
  PRIMARY KEY (prediction_id),
  UNIQUE KEY uq_prediction_student (student_id),
  KEY idx_prediction_prob_dropout (prob_dropout),
  CONSTRAINT fk_pred_student FOREIGN KEY (student_id) REFERENCES dim_students(student_id) ON DELETE CASCADE,
  CONSTRAINT fk_pred_model FOREIGN KEY (model_id) REFERENCES ml_models(model_id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 9) users
CREATE TABLE users (
  user_id INT NOT NULL AUTO_INCREMENT,
  username VARCHAR(50) NOT NULL,
  password_hash VARCHAR(255) NOT NULL,
  role VARCHAR(20) NULL,
  created_at DATETIME NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (user_id),
  UNIQUE KEY uq_users_username (username)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- Seed occupation_lookup (codes 0-8).
-- Note: The technical design references a provided mapping table but doesn't specify the labels in this file.
-- Using a sensible 9-row placeholder mapping that can be adjusted later.
INSERT INTO occupation_lookup (code, name_en, name_vi, socioeconomic_level) VALUES
  (0, 'Unemployed', 'Thất nghiệp', 'Low'),
  (1, 'Laborer', 'Lao động phổ thông', 'Low'),
  (2, 'Farmer', 'Nông dân', 'Low'),
  (3, 'Small business', 'Kinh doanh nhỏ', 'Mid'),
  (4, 'Skilled worker', 'Lao động có tay nghề', 'Mid'),
  (5, 'Office worker', 'Nhân viên văn phòng', 'Mid'),
  (6, 'Teacher', 'Giáo viên', 'High'),
  (7, 'Engineer', 'Kỹ sư', 'High'),
  (8, 'Manager', 'Quản lý', 'High');

-- Seed 1 admin user.
-- bcrypt hash for password: admin123 (generated with bcrypt)
INSERT INTO users (username, password_hash, role) VALUES
  ('admin', '$2b$12$vxRpOxR81L0etrars6WGne3DgsZegy1xDEqodQsVKANcNkxUcHbv.', 'admin');
