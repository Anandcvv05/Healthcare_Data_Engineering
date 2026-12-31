-- ============================================================================
-- Member 4 - Mission G: Data Quality Scorecards & ETL Monitoring
-- Database: healthcare_dwh (MySQL 8.0+)
-- Sources: Member 3 etl_run_control, etl_watermarks, etl_rejected_records,
--          plus live profiling checks over stg_* staging tables.
-- ============================================================================

USE healthcare_dwh;

-- 1. Batch-Level ETL Execution & Load Quality Summary
SELECT
    batch_id,
    load_type,
    COUNT(*) AS datasets_run,
    SUM(CASE WHEN run_status = 'SUCCESS' THEN 1 ELSE 0 END) AS succeeded_datasets,
    SUM(CASE WHEN run_status <> 'SUCCESS' THEN 1 ELSE 0 END) AS non_success_datasets,
    SUM(source_record_count) AS total_source_records,
    SUM(inserted_count) AS total_inserted,
    SUM(updated_count) AS total_updated,
    SUM(rejected_count) AS total_rejected,
    SUM(failed_count) AS total_failed,
    ROUND(100.0 * (SUM(source_record_count) - SUM(rejected_count) - SUM(failed_count))
          / NULLIF(SUM(source_record_count), 0), 2) AS validity_rate_pct,
    ROUND(SUM(duration_seconds), 3) AS total_duration_seconds,
    MIN(start_time) AS batch_started_at,
    MAX(end_time) AS batch_ended_at
FROM etl_run_control
GROUP BY batch_id, load_type
ORDER BY batch_started_at DESC;

-- 2. Dataset-Level ETL Run History (latest runs first)
SELECT
    batch_id,
    run_id,
    dataset_name,
    load_type,
    run_status,
    source_record_count,
    inserted_count,
    updated_count,
    rejected_count,
    failed_count,
    ROUND(100.0 * (source_record_count - rejected_count - failed_count)
          / NULLIF(source_record_count, 0), 2) AS validity_pct,
    watermark_start,
    watermark_end,
    duration_seconds,
    start_time,
    end_time
FROM etl_run_control
ORDER BY start_time DESC, run_id DESC;

-- 3. Watermark Freshness Status
SELECT
    dataset_name,
    watermark_column,
    last_watermark_value,
    last_batch_id,
    last_successful_run_id,
    total_records_tracked,
    updated_at AS last_updated_at
FROM etl_watermarks
ORDER BY dataset_name;

-- 4. ETL Rejection Breakdown (from etl_rejected_records)
SELECT
    batch_id,
    dataset_name,
    rejection_reason,
    COUNT(*) AS rejected_count
FROM etl_rejected_records
GROUP BY batch_id, dataset_name, rejection_reason
ORDER BY rejected_count DESC;

-- 5. Live Staging Table Completeness (Required Fields) & Uniqueness Checks
SELECT
    'department_master' AS dataset_name,
    COUNT(*) AS total_rows,
    COUNT(DISTINCT department_id) AS unique_keys,
    ROUND(100.0 * COUNT(DISTINCT department_id) / NULLIF(COUNT(*), 0), 2) AS uniqueness_pct,
    ROUND(100.0 * (SUM(CASE WHEN department_id IS NOT NULL THEN 1 ELSE 0 END)
                 + SUM(CASE WHEN department_name IS NOT NULL THEN 1 ELSE 0 END)
                 + SUM(CASE WHEN status IS NOT NULL THEN 1 ELSE 0 END))
          / NULLIF(COUNT(*) * 3, 0), 2) AS required_completeness_pct
FROM stg_department
UNION ALL
SELECT 'patient_master', COUNT(*), COUNT(DISTINCT patient_id),
       ROUND(100.0 * COUNT(DISTINCT patient_id) / NULLIF(COUNT(*), 0), 2),
       ROUND(100.0 * (SUM(patient_id IS NOT NULL) + SUM(first_name IS NOT NULL) + SUM(last_name IS NOT NULL) + SUM(status IS NOT NULL))
             / NULLIF(COUNT(*) * 4, 0), 2)
FROM stg_patient
UNION ALL
SELECT 'appointments', COUNT(*), COUNT(DISTINCT appointment_id),
       ROUND(100.0 * COUNT(DISTINCT appointment_id) / NULLIF(COUNT(*), 0), 2),
       ROUND(100.0 * (SUM(appointment_id IS NOT NULL) + SUM(patient_id IS NOT NULL) + SUM(department_id IS NOT NULL) + SUM(status IS NOT NULL))
             / NULLIF(COUNT(*) * 4, 0), 2)
FROM stg_appointment
UNION ALL
SELECT 'visits', COUNT(*), COUNT(DISTINCT visit_id),
       ROUND(100.0 * COUNT(DISTINCT visit_id) / NULLIF(COUNT(*), 0), 2),
       ROUND(100.0 * (SUM(visit_id IS NOT NULL) + SUM(appointment_id IS NOT NULL) + SUM(patient_id IS NOT NULL) + SUM(department_id IS NOT NULL) + SUM(visit_type IS NOT NULL))
             / NULLIF(COUNT(*) * 5, 0), 2)
FROM stg_visit
UNION ALL
SELECT 'lab_orders', COUNT(*), COUNT(DISTINCT lab_order_id),
       ROUND(100.0 * COUNT(DISTINCT lab_order_id) / NULLIF(COUNT(*), 0), 2),
       ROUND(100.0 * (SUM(lab_order_id IS NOT NULL) + SUM(visit_id IS NOT NULL) + SUM(patient_id IS NOT NULL) + SUM(department_id IS NOT NULL) + SUM(status IS NOT NULL))
             / NULLIF(COUNT(*) * 5, 0), 2)
FROM stg_lab_order
UNION ALL
SELECT 'prescriptions', COUNT(*), COUNT(DISTINCT prescription_id),
       ROUND(100.0 * COUNT(DISTINCT prescription_id) / NULLIF(COUNT(*), 0), 2),
       ROUND(100.0 * (SUM(prescription_id IS NOT NULL) + SUM(visit_id IS NOT NULL) + SUM(patient_id IS NOT NULL) + SUM(department_id IS NOT NULL) + SUM(status IS NOT NULL))
             / NULLIF(COUNT(*) * 5, 0), 2)
FROM stg_prescription
UNION ALL
SELECT 'pharmacy_dispensing', COUNT(*), COUNT(DISTINCT dispense_id),
       ROUND(100.0 * COUNT(DISTINCT dispense_id) / NULLIF(COUNT(*), 0), 2),
       ROUND(100.0 * (SUM(dispense_id IS NOT NULL) + SUM(prescription_id IS NOT NULL) + SUM(patient_id IS NOT NULL) + SUM(status IS NOT NULL))
             / NULLIF(COUNT(*) * 4, 0), 2)
FROM stg_pharmacy_dispensing
UNION ALL
SELECT 'bills', COUNT(*), COUNT(DISTINCT bill_id),
       ROUND(100.0 * COUNT(DISTINCT bill_id) / NULLIF(COUNT(*), 0), 2),
       ROUND(100.0 * (SUM(bill_id IS NOT NULL) + SUM(visit_id IS NOT NULL) + SUM(patient_id IS NOT NULL) + SUM(department_id IS NOT NULL) + SUM(status IS NOT NULL))
             / NULLIF(COUNT(*) * 5, 0), 2)
FROM stg_bill
UNION ALL
SELECT 'payments', COUNT(*), COUNT(DISTINCT payment_id),
       ROUND(100.0 * COUNT(DISTINCT payment_id) / NULLIF(COUNT(*), 0), 2),
       ROUND(100.0 * (SUM(payment_id IS NOT NULL) + SUM(bill_id IS NOT NULL) + SUM(patient_id IS NOT NULL) + SUM(status IS NOT NULL))
             / NULLIF(COUNT(*) * 4, 0), 2)
FROM stg_payment
UNION ALL
SELECT 'admissions_discharge', COUNT(*), COUNT(DISTINCT admission_id),
       ROUND(100.0 * COUNT(DISTINCT admission_id) / NULLIF(COUNT(*), 0), 2),
       ROUND(100.0 * (SUM(admission_id IS NOT NULL) + SUM(visit_id IS NOT NULL) + SUM(patient_id IS NOT NULL) + SUM(department_id IS NOT NULL) + SUM(status IS NOT NULL))
             / NULLIF(COUNT(*) * 5, 0), 2)
FROM stg_admission;

-- 6. Staging Referential Integrity Checks
SELECT 'appointments.patient_id -> patient_master' AS fk_check,
       COUNT(*) AS total_refs,
       SUM(CASE WHEN p.patient_id IS NOT NULL THEN 1 ELSE 0 END) AS valid_refs,
       ROUND(100.0 * SUM(CASE WHEN p.patient_id IS NOT NULL THEN 1 ELSE 0 END) / NULLIF(COUNT(*), 0), 2) AS ri_pct
FROM stg_appointment a LEFT JOIN stg_patient p ON p.patient_id = a.patient_id
UNION ALL
SELECT 'visits.appointment_id -> appointments', COUNT(*),
       SUM(CASE WHEN a.appointment_id IS NOT NULL THEN 1 ELSE 0 END),
       ROUND(100.0 * SUM(CASE WHEN a.appointment_id IS NOT NULL THEN 1 ELSE 0 END) / NULLIF(COUNT(*), 0), 2)
FROM stg_visit v LEFT JOIN stg_appointment a ON a.appointment_id = v.appointment_id
UNION ALL
SELECT 'lab_orders.visit_id -> visits', COUNT(*),
       SUM(CASE WHEN v.visit_id IS NOT NULL THEN 1 ELSE 0 END),
       ROUND(100.0 * SUM(CASE WHEN v.visit_id IS NOT NULL THEN 1 ELSE 0 END) / NULLIF(COUNT(*), 0), 2)
FROM stg_lab_order l LEFT JOIN stg_visit v ON v.visit_id = l.visit_id
UNION ALL
SELECT 'prescriptions.visit_id -> visits', COUNT(*),
       SUM(CASE WHEN v.visit_id IS NOT NULL THEN 1 ELSE 0 END),
       ROUND(100.0 * SUM(CASE WHEN v.visit_id IS NOT NULL THEN 1 ELSE 0 END) / NULLIF(COUNT(*), 0), 2)
FROM stg_prescription rx LEFT JOIN stg_visit v ON v.visit_id = rx.visit_id
UNION ALL
SELECT 'pharmacy_dispensing.prescription_id -> prescriptions', COUNT(*),
       SUM(CASE WHEN rx.prescription_id IS NOT NULL THEN 1 ELSE 0 END),
       ROUND(100.0 * SUM(CASE WHEN rx.prescription_id IS NOT NULL THEN 1 ELSE 0 END) / NULLIF(COUNT(*), 0), 2)
FROM stg_pharmacy_dispensing d LEFT JOIN stg_prescription rx ON rx.prescription_id = d.prescription_id
UNION ALL
SELECT 'bills.visit_id -> visits', COUNT(*),
       SUM(CASE WHEN v.visit_id IS NOT NULL THEN 1 ELSE 0 END),
       ROUND(100.0 * SUM(CASE WHEN v.visit_id IS NOT NULL THEN 1 ELSE 0 END) / NULLIF(COUNT(*), 0), 2)
FROM stg_bill b LEFT JOIN stg_visit v ON v.visit_id = b.visit_id
UNION ALL
SELECT 'payments.bill_id -> bills', COUNT(*),
       SUM(CASE WHEN b.bill_id IS NOT NULL THEN 1 ELSE 0 END),
       ROUND(100.0 * SUM(CASE WHEN b.bill_id IS NOT NULL THEN 1 ELSE 0 END) / NULLIF(COUNT(*), 0), 2)
FROM stg_payment p LEFT JOIN stg_bill b ON b.bill_id = p.bill_id
UNION ALL
SELECT 'admissions.visit_id -> visits', COUNT(*),
       SUM(CASE WHEN v.visit_id IS NOT NULL THEN 1 ELSE 0 END),
       ROUND(100.0 * SUM(CASE WHEN v.visit_id IS NOT NULL THEN 1 ELSE 0 END) / NULLIF(COUNT(*), 0), 2)
FROM stg_admission adm LEFT JOIN stg_visit v ON v.visit_id = adm.visit_id;
