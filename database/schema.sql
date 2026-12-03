-- Disease Outbreak Prediction System (DOPS India) - MySQL Schema
-- Local/XAMPP: mysql -u root -p disease_outbreak_db < schema.sql

-- Users
CREATE TABLE IF NOT EXISTS users (
    id INT AUTO_INCREMENT PRIMARY KEY,
    username VARCHAR(50) UNIQUE NOT NULL,
    email VARCHAR(100) UNIQUE NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    role ENUM('admin', 'epidemiologist', 'viewer') NOT NULL DEFAULT 'viewer',
    organization VARCHAR(100),
    is_active TINYINT(1) DEFAULT 1,
    last_login DATETIME,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
);

-- Audit Logs
CREATE TABLE IF NOT EXISTS audit_logs (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    action VARCHAR(100) NOT NULL,
    resource VARCHAR(100),
    details TEXT,
    ip_address VARCHAR(45),
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(id)
);

-- Diseases
CREATE TABLE IF NOT EXISTS diseases (
    id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(100) UNIQUE NOT NULL,
    transmission_type VARCHAR(100),
    incubation_days INT,
    description TEXT
);

-- Locations
CREATE TABLE IF NOT EXISTS locations (
    id INT AUTO_INCREMENT PRIMARY KEY,
    state_code VARCHAR(10) NOT NULL,
    state_name VARCHAR(100) NOT NULL,
    district_name VARCHAR(100),
    latitude FLOAT,
    longitude FLOAT,
    population INT
);

-- Case Surveillance
CREATE TABLE IF NOT EXISTS case_surveillance (
    id INT AUTO_INCREMENT PRIMARY KEY,
    disease_id INT NOT NULL,
    location_id INT NOT NULL,
    report_date DATETIME NOT NULL,
    case_count INT DEFAULT 0,
    death_count INT DEFAULT 0,
    hospitalized_count INT DEFAULT 0,
    source VARCHAR(100),
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (disease_id) REFERENCES diseases(id),
    FOREIGN KEY (location_id) REFERENCES locations(id)
);

-- Environmental Data
CREATE TABLE IF NOT EXISTS environmental_data (
    id INT AUTO_INCREMENT PRIMARY KEY,
    location_id INT NOT NULL,
    measurement_date DATETIME NOT NULL,
    temperature FLOAT,
    rainfall FLOAT,
    humidity FLOAT,
    wind_speed FLOAT,
    vegetation_index FLOAT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (location_id) REFERENCES locations(id)
);

-- ML Models
CREATE TABLE IF NOT EXISTS ml_models (
    id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    type ENUM('lstm', 'random_forest', 'ensemble') NOT NULL,
    disease_id INT NOT NULL,
    hyperparameters JSON,
    metrics JSON,
    feature_importance JSON,
    mlflow_run_id VARCHAR(100),
    is_production TINYINT(1) DEFAULT 0,
    file_path VARCHAR(255),
    created_by INT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (disease_id) REFERENCES diseases(id),
    FOREIGN KEY (created_by) REFERENCES users(id)
);

-- Training Jobs
CREATE TABLE IF NOT EXISTS training_jobs (
    id INT AUTO_INCREMENT PRIMARY KEY,
    job_id VARCHAR(50) UNIQUE NOT NULL,
    model_type ENUM('lstm', 'random_forest', 'ensemble') NOT NULL,
    disease_id INT,
    status VARCHAR(20) DEFAULT 'pending',
    progress INT DEFAULT 0,
    logs TEXT,
    result_model_id INT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    completed_at DATETIME,
    FOREIGN KEY (disease_id) REFERENCES diseases(id),
    FOREIGN KEY (result_model_id) REFERENCES ml_models(id)
);

-- Predictions
CREATE TABLE IF NOT EXISTS predictions (
    id INT AUTO_INCREMENT PRIMARY KEY,
    model_id INT NOT NULL,
    disease_id INT NOT NULL,
    location_id INT NOT NULL,
    target_date DATETIME NOT NULL,
    horizon_weeks INT DEFAULT 1,
    predicted_cases FLOAT,
    outbreak_probability FLOAT,
    confidence_lower FLOAT,
    confidence_upper FLOAT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (model_id) REFERENCES ml_models(id),
    FOREIGN KEY (disease_id) REFERENCES diseases(id),
    FOREIGN KEY (location_id) REFERENCES locations(id)
);

-- Alerts
CREATE TABLE IF NOT EXISTS alerts (
    id INT AUTO_INCREMENT PRIMARY KEY,
    prediction_id INT,
    disease_id INT,
    location_id INT,
    alert_level ENUM('low', 'medium', 'high', 'critical') NOT NULL,
    message TEXT NOT NULL,
    recommended_actions TEXT,
    status ENUM('active', 'acknowledged', 'resolved') DEFAULT 'active',
    sent_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    acknowledged_at DATETIME,
    acknowledged_by INT,
    resolved_at DATETIME,
    FOREIGN KEY (prediction_id) REFERENCES predictions(id),
    FOREIGN KEY (disease_id) REFERENCES diseases(id),
    FOREIGN KEY (location_id) REFERENCES locations(id),
    FOREIGN KEY (acknowledged_by) REFERENCES users(id)
);

-- Alert Thresholds
CREATE TABLE IF NOT EXISTS alert_thresholds (
    id INT AUTO_INCREMENT PRIMARY KEY,
    disease_id INT NOT NULL UNIQUE,
    low_threshold FLOAT DEFAULT 0.25,
    medium_threshold FLOAT DEFAULT 0.50,
    high_threshold FLOAT DEFAULT 0.75,
    critical_threshold FLOAT DEFAULT 0.90,
    updated_by INT,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    FOREIGN KEY (disease_id) REFERENCES diseases(id),
    FOREIGN KEY (updated_by) REFERENCES users(id)
);

-- Data Uploads
CREATE TABLE IF NOT EXISTS data_uploads (
    id INT AUTO_INCREMENT PRIMARY KEY,
    filename VARCHAR(255) NOT NULL,
    file_type VARCHAR(20),
    disease_id INT,
    rows_processed INT DEFAULT 0,
    rows_failed INT DEFAULT 0,
    status VARCHAR(20) DEFAULT 'processing',
    validation_report JSON,
    uploaded_by INT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (disease_id) REFERENCES diseases(id),
    FOREIGN KEY (uploaded_by) REFERENCES users(id)
);

-- Indexes
CREATE INDEX idx_case_disease_date ON case_surveillance(disease_id, report_date);
CREATE INDEX idx_case_location ON case_surveillance(location_id);
CREATE INDEX idx_pred_disease_location ON predictions(disease_id, location_id);
CREATE INDEX idx_pred_target_date ON predictions(target_date);
CREATE INDEX idx_alerts_status ON alerts(status);
CREATE INDEX idx_audit_user ON audit_logs(user_id, created_at);
