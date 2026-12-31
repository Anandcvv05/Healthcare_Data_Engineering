USE healthcare_dwh;

-- ============================================
-- 1. PATIENT TABLE
-- ============================================

CREATE TABLE IF NOT EXISTS patient (
    patient_key BIGINT AUTO_INCREMENT PRIMARY KEY,
    patient_id VARCHAR(100) NOT NULL UNIQUE,
    name_token VARCHAR(255),
    dob DATE,
    gender_code VARCHAR(20),
    phone_token VARCHAR(255),
    city VARCHAR(100),
    registration_date DATE,
    updated_at DATETIME,

    INDEX idx_patient_city (city),
    INDEX idx_patient_updated (updated_at)
) ENGINE=InnoDB;


-- ============================================
-- 2. DEPARTMENT TABLE
-- ============================================

CREATE TABLE IF NOT EXISTS department (
    department_key BIGINT AUTO_INCREMENT PRIMARY KEY,
    department_id VARCHAR(100) NOT NULL UNIQUE,
    department_name VARCHAR(150),
    department_type VARCHAR(100),
    active_flag BOOLEAN,

    INDEX idx_department_type (department_type)
) ENGINE=InnoDB;


-- ============================================
-- 3. DOCTOR TABLE
-- ============================================

CREATE TABLE IF NOT EXISTS doctor (
    doctor_key BIGINT AUTO_INCREMENT PRIMARY KEY,
    doctor_id VARCHAR(100) NOT NULL UNIQUE
) ENGINE=InnoDB;


-- ============================================
-- 4. APPOINTMENT TABLE
-- ============================================

CREATE TABLE IF NOT EXISTS appointment (
    appointment_key BIGINT AUTO_INCREMENT PRIMARY KEY,
    appointment_id VARCHAR(100) NOT NULL UNIQUE,

    patient_key BIGINT NOT NULL,
    department_key BIGINT NOT NULL,
    doctor_key BIGINT,

    appointment_datetime DATETIME,
    status VARCHAR(50),
    source_system VARCHAR(100),

    CONSTRAINT fk_appointment_patient
        FOREIGN KEY (patient_key)
        REFERENCES patient(patient_key),

    CONSTRAINT fk_appointment_department
        FOREIGN KEY (department_key)
        REFERENCES department(department_key),

    CONSTRAINT fk_appointment_doctor
        FOREIGN KEY (doctor_key)
        REFERENCES doctor(doctor_key),

    INDEX idx_appointment_date (appointment_datetime),
    INDEX idx_appointment_status (status)
) ENGINE=InnoDB;


-- ============================================
-- 5. VISIT TABLE
-- ============================================

CREATE TABLE IF NOT EXISTS visit (
    visit_key BIGINT AUTO_INCREMENT PRIMARY KEY,
    visit_id VARCHAR(100) NOT NULL UNIQUE,

    appointment_key BIGINT,
    patient_key BIGINT NOT NULL,
    department_key BIGINT NOT NULL,

    checkin_time DATETIME,
    consultation_start DATETIME,
    consultation_end DATETIME,
    visit_status VARCHAR(50),

    CONSTRAINT fk_visit_appointment
        FOREIGN KEY (appointment_key)
        REFERENCES appointment(appointment_key),

    CONSTRAINT fk_visit_patient
        FOREIGN KEY (patient_key)
        REFERENCES patient(patient_key),

    CONSTRAINT fk_visit_department
        FOREIGN KEY (department_key)
        REFERENCES department(department_key),

    INDEX idx_visit_checkin (checkin_time),
    INDEX idx_visit_status (visit_status)
) ENGINE=InnoDB;


-- ============================================
-- 6. LAB ORDER TABLE
-- ============================================

CREATE TABLE IF NOT EXISTS lab_order (
    lab_order_key BIGINT AUTO_INCREMENT PRIMARY KEY,
    lab_order_id VARCHAR(100) NOT NULL UNIQUE,

    visit_key BIGINT NOT NULL,
    test_code VARCHAR(100),

    ordered_at DATETIME,
    sample_collected_at DATETIME,
    result_ready_at DATETIME,
    lab_status VARCHAR(50),

    CONSTRAINT fk_lab_visit
        FOREIGN KEY (visit_key)
        REFERENCES visit(visit_key),

    INDEX idx_lab_status (lab_status),
    INDEX idx_lab_test (test_code),
    INDEX idx_lab_ordered (ordered_at)
) ENGINE=InnoDB;


-- ============================================
-- 7. PRESCRIPTION TABLE
-- ============================================

CREATE TABLE IF NOT EXISTS prescription (
    prescription_key BIGINT AUTO_INCREMENT PRIMARY KEY,
    prescription_id VARCHAR(100) NOT NULL UNIQUE,

    visit_key BIGINT NOT NULL,
    medicine_code VARCHAR(100),
    prescribed_quantity INT,
    prescribed_at DATETIME,
    prescription_status VARCHAR(50),

    CONSTRAINT fk_prescription_visit
        FOREIGN KEY (visit_key)
        REFERENCES visit(visit_key),

    CONSTRAINT chk_prescribed_quantity
        CHECK (prescribed_quantity >= 0),

    INDEX idx_prescription_medicine (medicine_code)
) ENGINE=InnoDB;


-- ============================================
-- 8. PHARMACY DISPENSING TABLE
-- ============================================

CREATE TABLE IF NOT EXISTS pharmacy_dispensing (
    dispense_key BIGINT AUTO_INCREMENT PRIMARY KEY,
    dispense_id VARCHAR(100) NOT NULL UNIQUE,

    prescription_key BIGINT NOT NULL,
    medicine_code VARCHAR(100),
    dispensed_quantity INT,
    dispensed_at DATETIME,
    dispense_status VARCHAR(50),

    CONSTRAINT fk_dispensing_prescription
        FOREIGN KEY (prescription_key)
        REFERENCES prescription(prescription_key),

    CONSTRAINT chk_dispensed_quantity
        CHECK (dispensed_quantity >= 0),

    INDEX idx_dispensing_date (dispensed_at),
    INDEX idx_dispensing_medicine (medicine_code)
) ENGINE=InnoDB;


-- ============================================
-- 9. ADMISSION TABLE
-- ============================================

CREATE TABLE IF NOT EXISTS admission (
    admission_key BIGINT AUTO_INCREMENT PRIMARY KEY,
    admission_id VARCHAR(100) NOT NULL UNIQUE,

    patient_key BIGINT NOT NULL,
    visit_key BIGINT,

    ward_id VARCHAR(100),
    admitted_at DATETIME,
    discharged_at DATETIME,
    discharge_status VARCHAR(50),

    CONSTRAINT fk_admission_patient
        FOREIGN KEY (patient_key)
        REFERENCES patient(patient_key),

    CONSTRAINT fk_admission_visit
        FOREIGN KEY (visit_key)
        REFERENCES visit(visit_key),

    INDEX idx_admission_date (admitted_at),
    INDEX idx_discharge_status (discharge_status)
) ENGINE=InnoDB;


-- ============================================
-- 10. BILL TABLE
-- ============================================

CREATE TABLE IF NOT EXISTS bill (
    bill_key BIGINT AUTO_INCREMENT PRIMARY KEY,
    bill_id VARCHAR(100) NOT NULL UNIQUE,

    visit_key BIGINT NOT NULL,
    bill_date DATE,

    consultation_charge DECIMAL(12,2),
    lab_charge DECIMAL(12,2),
    pharmacy_charge DECIMAL(12,2),
    discount DECIMAL(12,2),
    net_amount DECIMAL(12,2),
    bill_status VARCHAR(50),

    CONSTRAINT fk_bill_visit
        FOREIGN KEY (visit_key)
        REFERENCES visit(visit_key),

    INDEX idx_bill_date (bill_date),
    INDEX idx_bill_status (bill_status)
) ENGINE=InnoDB;


-- ============================================
-- 11. PAYMENT TABLE
-- ============================================

CREATE TABLE IF NOT EXISTS payment (
    payment_key BIGINT AUTO_INCREMENT PRIMARY KEY,
    payment_id VARCHAR(100) NOT NULL UNIQUE,

    bill_key BIGINT NOT NULL,
    payment_datetime DATETIME,
    amount DECIMAL(12,2),
    payment_mode VARCHAR(50),
    payment_status VARCHAR(50),
    transaction_reference VARCHAR(150),

    CONSTRAINT fk_payment_bill
        FOREIGN KEY (bill_key)
        REFERENCES bill(bill_key),

    CONSTRAINT chk_payment_amount
        CHECK (amount >= 0),

    INDEX idx_payment_date (payment_datetime),
    INDEX idx_payment_status (payment_status)
) ENGINE=InnoDB;


-- ============================================
-- VERIFY CREATED TABLES
-- ============================================

SHOW TABLES;