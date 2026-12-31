-- ============================================================================
-- Member 3 - Mission D: Healthcare Staging Tables DDL
-- Target Database: healthcare_dwh (MySQL 8.0+)
--
-- Note: Repository file sql/03_create_staging_tables.sql contained Python code
-- rather than SQL DDL. This script provides proper, idempotent CREATE TABLE
-- statements aligned with Member 1's standardized clean CSV schemas, plus
-- deterministic SHA-256 record_hash and ETL lineage columns for upserts.
-- Safe to run repeatedly (CREATE TABLE IF NOT EXISTS).
-- ============================================================================

USE healthcare_dwh;

-- 1. Department Master Staging
CREATE TABLE IF NOT EXISTS stg_department (
    department_id       VARCHAR(32)   NOT NULL,
    department_name     VARCHAR(150)  NULL,
    building_block      VARCHAR(100)  NULL,
    head_of_department  VARCHAR(150)  NULL,
    bed_capacity        INT           NULL,
    status              VARCHAR(50)   NULL,
    created_date        DATE          NULL,
    record_hash         CHAR(64)      NOT NULL,
    source_file         VARCHAR(255)  NULL,
    etl_batch_id        VARCHAR(64)   NULL,
    etl_run_id          VARCHAR(64)   NULL,
    etl_loaded_at       DATETIME      NOT NULL,
    etl_updated_at      DATETIME      NOT NULL,
    PRIMARY KEY (department_id),
    INDEX idx_stg_dept_status (status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


-- 2. Patient Master Staging
CREATE TABLE IF NOT EXISTS stg_patient (
    patient_id            VARCHAR(32)   NOT NULL,
    first_name            VARCHAR(100)  NULL,
    last_name             VARCHAR(100)  NULL,
    date_of_birth         DATE          NULL,
    gender                VARCHAR(20)   NULL,
    phone_number          VARCHAR(32)   NULL,
    email                 VARCHAR(150)  NULL,
    national_id           VARCHAR(64)   NULL,
    city                  VARCHAR(100)  NULL,
    state                 VARCHAR(100)  NULL,
    blood_group           VARCHAR(10)   NULL,
    insurance_provider    VARCHAR(150)  NULL,
    status                VARCHAR(50)   NULL,
    registered_date       DATE          NULL,
    canonical_patient_id  VARCHAR(32)   NULL,
    record_hash           CHAR(64)      NOT NULL,
    source_file           VARCHAR(255)  NULL,
    etl_batch_id          VARCHAR(64)   NULL,
    etl_run_id            VARCHAR(64)   NULL,
    etl_loaded_at         DATETIME      NOT NULL,
    etl_updated_at        DATETIME      NOT NULL,
    PRIMARY KEY (patient_id),
    INDEX idx_stg_patient_canonical (canonical_patient_id),
    INDEX idx_stg_patient_registered (registered_date)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


-- 3. Appointments Staging (Incremental Enabled)
CREATE TABLE IF NOT EXISTS stg_appointment (
    appointment_id        VARCHAR(32)   NOT NULL,
    patient_id            VARCHAR(32)   NOT NULL,
    department_id         VARCHAR(32)   NOT NULL,
    doctor_id             VARCHAR(32)   NULL,
    appointment_datetime  DATETIME      NULL,
    appointment_type      VARCHAR(100)  NULL,
    status                VARCHAR(50)   NULL,
    reason_for_visit      VARCHAR(255)  NULL,
    canonical_patient_id  VARCHAR(32)   NULL,
    record_hash           CHAR(64)      NOT NULL,
    source_file           VARCHAR(255)  NULL,
    etl_batch_id          VARCHAR(64)   NULL,
    etl_run_id            VARCHAR(64)   NULL,
    etl_loaded_at         DATETIME      NOT NULL,
    etl_updated_at        DATETIME      NOT NULL,
    PRIMARY KEY (appointment_id),
    INDEX idx_stg_appt_patient (patient_id),
    INDEX idx_stg_appt_dept (department_id),
    INDEX idx_stg_appt_dt (appointment_datetime),
    INDEX idx_stg_appt_canonical (canonical_patient_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


-- 4. Visits Staging (Incremental Enabled)
CREATE TABLE IF NOT EXISTS stg_visit (
    visit_id              VARCHAR(32)   NOT NULL,
    appointment_id        VARCHAR(32)   NOT NULL,
    patient_id            VARCHAR(32)   NOT NULL,
    department_id         VARCHAR(32)   NOT NULL,
    doctor_id             VARCHAR(32)   NULL,
    visit_datetime        DATETIME      NULL,
    visit_type            VARCHAR(50)   NULL,
    diagnosis             VARCHAR(255)  NULL,
    icd10_code            VARCHAR(32)   NULL,
    consultation_minutes  INT           NULL,
    chief_complaint       VARCHAR(255)  NULL,
    canonical_patient_id  VARCHAR(32)   NULL,
    record_hash           CHAR(64)      NOT NULL,
    source_file           VARCHAR(255)  NULL,
    etl_batch_id          VARCHAR(64)   NULL,
    etl_run_id            VARCHAR(64)   NULL,
    etl_loaded_at         DATETIME      NOT NULL,
    etl_updated_at        DATETIME      NOT NULL,
    PRIMARY KEY (visit_id),
    INDEX idx_stg_visit_appt (appointment_id),
    INDEX idx_stg_visit_patient (patient_id),
    INDEX idx_stg_visit_dept (department_id),
    INDEX idx_stg_visit_dt (visit_datetime),
    INDEX idx_stg_visit_canonical (canonical_patient_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


-- 5. Lab Orders Staging
CREATE TABLE IF NOT EXISTS stg_lab_order (
    lab_order_id          VARCHAR(32)   NOT NULL,
    visit_id              VARCHAR(32)   NOT NULL,
    patient_id            VARCHAR(32)   NOT NULL,
    department_id         VARCHAR(32)   NOT NULL,
    test_name             VARCHAR(150)  NULL,
    test_category         VARCHAR(100)  NULL,
    order_datetime        DATETIME      NULL,
    result_datetime       DATETIME      NULL,
    result_value          VARCHAR(255)  NULL,
    status                VARCHAR(50)   NULL,
    canonical_patient_id  VARCHAR(32)   NULL,
    record_hash           CHAR(64)      NOT NULL,
    source_file           VARCHAR(255)  NULL,
    etl_batch_id          VARCHAR(64)   NULL,
    etl_run_id            VARCHAR(64)   NULL,
    etl_loaded_at         DATETIME      NOT NULL,
    etl_updated_at        DATETIME      NOT NULL,
    PRIMARY KEY (lab_order_id),
    INDEX idx_stg_lab_visit (visit_id),
    INDEX idx_stg_lab_patient (patient_id),
    INDEX idx_stg_lab_order_dt (order_datetime),
    INDEX idx_stg_lab_canonical (canonical_patient_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


-- 6. Prescriptions Staging
CREATE TABLE IF NOT EXISTS stg_prescription (
    prescription_id       VARCHAR(32)   NOT NULL,
    visit_id              VARCHAR(32)   NOT NULL,
    patient_id            VARCHAR(32)   NOT NULL,
    department_id         VARCHAR(32)   NOT NULL,
    medication_name       VARCHAR(150)  NULL,
    dosage_form           VARCHAR(100)  NULL,
    dosage_instructions   VARCHAR(255)  NULL,
    quantity_prescribed   INT           NULL,
    duration_days         INT           NULL,
    prescribed_date       DATE          NULL,
    status                VARCHAR(50)   NULL,
    canonical_patient_id  VARCHAR(32)   NULL,
    record_hash           CHAR(64)      NOT NULL,
    source_file           VARCHAR(255)  NULL,
    etl_batch_id          VARCHAR(64)   NULL,
    etl_run_id            VARCHAR(64)   NULL,
    etl_loaded_at         DATETIME      NOT NULL,
    etl_updated_at        DATETIME      NOT NULL,
    PRIMARY KEY (prescription_id),
    INDEX idx_stg_rx_visit (visit_id),
    INDEX idx_stg_rx_patient (patient_id),
    INDEX idx_stg_rx_date (prescribed_date),
    INDEX idx_stg_rx_canonical (canonical_patient_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


-- 7. Pharmacy Dispensing Staging
CREATE TABLE IF NOT EXISTS stg_pharmacy_dispensing (
    dispense_id           VARCHAR(32)    NOT NULL,
    prescription_id       VARCHAR(32)    NOT NULL,
    patient_id            VARCHAR(32)    NOT NULL,
    medication_name       VARCHAR(150)   NULL,
    dispensed_datetime    DATETIME       NULL,
    quantity_dispensed    INT            NULL,
    unit_price            DECIMAL(12,2)  NULL,
    total_cost            DECIMAL(12,2)  NULL,
    pharmacist_id         VARCHAR(32)    NULL,
    status                VARCHAR(50)    NULL,
    canonical_patient_id  VARCHAR(32)    NULL,
    record_hash           CHAR(64)       NOT NULL,
    source_file           VARCHAR(255)   NULL,
    etl_batch_id          VARCHAR(64)    NULL,
    etl_run_id            VARCHAR(64)    NULL,
    etl_loaded_at         DATETIME       NOT NULL,
    etl_updated_at        DATETIME       NOT NULL,
    PRIMARY KEY (dispense_id),
    INDEX idx_stg_disp_rx (prescription_id),
    INDEX idx_stg_disp_patient (patient_id),
    INDEX idx_stg_disp_dt (dispensed_datetime),
    INDEX idx_stg_disp_canonical (canonical_patient_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


-- 8. Bills Staging
CREATE TABLE IF NOT EXISTS stg_bill (
    bill_id               VARCHAR(32)    NOT NULL,
    visit_id              VARCHAR(32)    NOT NULL,
    patient_id            VARCHAR(32)    NOT NULL,
    department_id         VARCHAR(32)    NOT NULL,
    bill_date             DATE           NULL,
    consultation_fee      DECIMAL(12,2)  NULL,
    lab_fee               DECIMAL(12,2)  NULL,
    pharmacy_fee          DECIMAL(12,2)  NULL,
    room_fee              DECIMAL(12,2)  NULL,
    total_amount          DECIMAL(12,2)  NULL,
    discount_amount       DECIMAL(12,2)  NULL,
    net_amount            DECIMAL(12,2)  NULL,
    status                VARCHAR(50)    NULL,
    canonical_patient_id  VARCHAR(32)    NULL,
    record_hash           CHAR(64)       NOT NULL,
    source_file           VARCHAR(255)   NULL,
    etl_batch_id          VARCHAR(64)    NULL,
    etl_run_id            VARCHAR(64)    NULL,
    etl_loaded_at         DATETIME       NOT NULL,
    etl_updated_at        DATETIME       NOT NULL,
    PRIMARY KEY (bill_id),
    INDEX idx_stg_bill_visit (visit_id),
    INDEX idx_stg_bill_patient (patient_id),
    INDEX idx_stg_bill_date (bill_date),
    INDEX idx_stg_bill_canonical (canonical_patient_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


-- 9. Payments Staging
CREATE TABLE IF NOT EXISTS stg_payment (
    payment_id            VARCHAR(32)    NOT NULL,
    bill_id               VARCHAR(32)    NOT NULL,
    patient_id            VARCHAR(32)    NOT NULL,
    payment_datetime      DATETIME       NULL,
    amount_paid           DECIMAL(12,2)  NULL,
    payment_method        VARCHAR(50)    NULL,
    transaction_ref       VARCHAR(100)   NULL,
    status                VARCHAR(50)    NULL,
    canonical_patient_id  VARCHAR(32)    NULL,
    record_hash           CHAR(64)       NOT NULL,
    source_file           VARCHAR(255)   NULL,
    etl_batch_id          VARCHAR(64)    NULL,
    etl_run_id            VARCHAR(64)    NULL,
    etl_loaded_at         DATETIME       NOT NULL,
    etl_updated_at        DATETIME       NOT NULL,
    PRIMARY KEY (payment_id),
    INDEX idx_stg_pay_bill (bill_id),
    INDEX idx_stg_pay_patient (patient_id),
    INDEX idx_stg_pay_dt (payment_datetime),
    INDEX idx_stg_pay_canonical (canonical_patient_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


-- 10. Admissions & Discharge Staging
CREATE TABLE IF NOT EXISTS stg_admission (
    admission_id          VARCHAR(32)   NOT NULL,
    visit_id              VARCHAR(32)   NOT NULL,
    patient_id            VARCHAR(32)   NOT NULL,
    department_id         VARCHAR(32)   NOT NULL,
    ward                  VARCHAR(100)  NULL,
    bed_number            VARCHAR(50)   NULL,
    admission_type        VARCHAR(50)   NULL,
    admission_datetime    DATETIME      NULL,
    discharge_datetime    DATETIME      NULL,
    discharge_summary     TEXT          NULL,
    status                VARCHAR(50)   NULL,
    canonical_patient_id  VARCHAR(32)   NULL,
    record_hash           CHAR(64)      NOT NULL,
    source_file           VARCHAR(255)  NULL,
    etl_batch_id          VARCHAR(64)   NULL,
    etl_run_id            VARCHAR(64)   NULL,
    etl_loaded_at         DATETIME      NOT NULL,
    etl_updated_at        DATETIME      NOT NULL,
    PRIMARY KEY (admission_id),
    INDEX idx_stg_adm_visit (visit_id),
    INDEX idx_stg_adm_patient (patient_id),
    INDEX idx_stg_adm_dt (admission_datetime),
    INDEX idx_stg_adm_canonical (canonical_patient_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
