-- ============================================================================
-- Member 4 - Mission H: 18 Business Analytics SQL Queries
-- Database: healthcare_dwh (MySQL 8.0+)
-- Source Schema: Member 3 standardized staging tables (stg_*, etl_*) aligned
--                with Member 1 clean datasets & canonical patient identity.
--
-- Prerequisites: Run sql/analytics/01_patient_journey.sql first for Query 18
--                (vw_patient_journey). All other queries run standalone.
-- ============================================================================

USE healthcare_dwh;

-- ----------------------------------------------------------------------------
-- QUERY 1: Total Registered Patients (Canonical vs Raw Records)
-- Business Explanation: Tracks deduplicated unique patient base alongside raw
-- registration rows and duplicate identities merged during Member 1 resolution.
-- ----------------------------------------------------------------------------
SELECT
    COUNT(DISTINCT COALESCE(canonical_patient_id, patient_id)) AS total_canonical_patients,
    COUNT(DISTINCT patient_id) AS total_raw_patient_records,
    COUNT(DISTINCT patient_id) - COUNT(DISTINCT COALESCE(canonical_patient_id, patient_id)) AS duplicate_identities_merged,
    SUM(CASE WHEN UPPER(status) = 'ACTIVE' THEN 1 ELSE 0 END) AS active_raw_records,
    MIN(registered_date) AS earliest_registration_date,
    MAX(registered_date) AS latest_registration_date
FROM stg_patient;


-- ----------------------------------------------------------------------------
-- QUERY 2: Daily Appointment Volume
-- Business Explanation: Monitors daily appointment demand and status mix to
-- support scheduling capacity planning and peak-day staffing.
-- ----------------------------------------------------------------------------
SELECT
    DATE(appointment_datetime) AS appointment_date,
    COUNT(*) AS total_appointments,
    SUM(CASE WHEN UPPER(status) = 'COMPLETED' THEN 1 ELSE 0 END) AS completed_count,
    SUM(CASE WHEN UPPER(status) = 'SCHEDULED' THEN 1 ELSE 0 END) AS scheduled_count,
    SUM(CASE WHEN UPPER(status) = 'CANCELLED' THEN 1 ELSE 0 END) AS cancelled_count,
    SUM(CASE WHEN UPPER(status) = 'NO-SHOW' THEN 1 ELSE 0 END) AS no_show_count
FROM stg_appointment
WHERE appointment_datetime IS NOT NULL
GROUP BY DATE(appointment_datetime)
ORDER BY appointment_date;


-- ----------------------------------------------------------------------------
-- QUERY 3: Department-Wise Appointment Statistics
-- Business Explanation: Compares appointment workload and unique patient reach
-- across hospital departments.
-- ----------------------------------------------------------------------------
SELECT
    a.department_id,
    COALESCE(d.department_name, a.department_id) AS department_name,
    COUNT(*) AS total_appointments,
    COUNT(DISTINCT COALESCE(a.canonical_patient_id, a.patient_id)) AS unique_patients,
    SUM(CASE WHEN UPPER(a.status) = 'COMPLETED' THEN 1 ELSE 0 END) AS completed_appointments,
    SUM(CASE WHEN UPPER(a.status) = 'CANCELLED' THEN 1 ELSE 0 END) AS cancelled_appointments,
    SUM(CASE WHEN UPPER(a.status) = 'NO-SHOW' THEN 1 ELSE 0 END) AS no_show_appointments,
    SUM(CASE WHEN UPPER(a.status) = 'SCHEDULED' THEN 1 ELSE 0 END) AS scheduled_appointments
FROM stg_appointment a
LEFT JOIN stg_department d ON d.department_id = a.department_id
GROUP BY a.department_id, COALESCE(d.department_name, a.department_id)
ORDER BY total_appointments DESC;


-- ----------------------------------------------------------------------------
-- QUERY 4: Appointment Completion and No-Show Rates (Overall & By Department)
-- Business Explanation: Quantifies scheduling efficiency and patient attendance
-- reliability to target reminder outreach where no-shows are highest.
-- ----------------------------------------------------------------------------
SELECT
    COALESCE(d.department_name, a.department_id) AS department_name,
    COUNT(*) AS total_appointments,
    ROUND(100.0 * SUM(CASE WHEN UPPER(a.status) = 'COMPLETED' THEN 1 ELSE 0 END) / NULLIF(COUNT(*), 0), 2) AS completion_rate_pct,
    ROUND(100.0 * SUM(CASE WHEN UPPER(a.status) = 'NO-SHOW' THEN 1 ELSE 0 END) / NULLIF(COUNT(*), 0), 2) AS no_show_rate_pct,
    ROUND(100.0 * SUM(CASE WHEN UPPER(a.status) = 'CANCELLED' THEN 1 ELSE 0 END) / NULLIF(COUNT(*), 0), 2) AS cancellation_rate_pct
FROM stg_appointment a
LEFT JOIN stg_department d ON d.department_id = a.department_id
GROUP BY COALESCE(d.department_name, a.department_id)
ORDER BY no_show_rate_pct DESC;


-- ----------------------------------------------------------------------------
-- QUERY 5: Average Patient Waiting Time by Department
-- Business Explanation: Measures average delay (minutes) from scheduled
-- appointment_datetime to visit_datetime (proxy; separate checkin_time is
-- unavailable in stg_visit). Excludes NULLs and negative intervals.
-- ----------------------------------------------------------------------------
SELECT
    v.department_id,
    COALESCE(d.department_name, v.department_id) AS department_name,
    COUNT(CASE WHEN a.appointment_datetime IS NOT NULL AND v.visit_datetime >= a.appointment_datetime THEN 1 END) AS valid_wait_observations,
    ROUND(AVG(CASE WHEN a.appointment_datetime IS NOT NULL AND v.visit_datetime >= a.appointment_datetime
                   THEN TIMESTAMPDIFF(MINUTE, a.appointment_datetime, v.visit_datetime) END), 2) AS avg_wait_minutes,
    MIN(CASE WHEN a.appointment_datetime IS NOT NULL AND v.visit_datetime >= a.appointment_datetime
             THEN TIMESTAMPDIFF(MINUTE, a.appointment_datetime, v.visit_datetime) END) AS min_wait_minutes,
    MAX(CASE WHEN a.appointment_datetime IS NOT NULL AND v.visit_datetime >= a.appointment_datetime
             THEN TIMESTAMPDIFF(MINUTE, a.appointment_datetime, v.visit_datetime) END) AS max_wait_minutes
FROM stg_visit v
LEFT JOIN stg_appointment a ON a.appointment_id = v.appointment_id
LEFT JOIN stg_department d ON d.department_id = v.department_id
GROUP BY v.department_id, COALESCE(d.department_name, v.department_id)
ORDER BY avg_wait_minutes DESC;


-- ----------------------------------------------------------------------------
-- QUERY 6: Average Consultation Duration by Department
-- Business Explanation: Evaluates physician consultation time (minutes) per
-- department using stg_visit.consultation_minutes (> 0 only).
-- ----------------------------------------------------------------------------
SELECT
    v.department_id,
    COALESCE(d.department_name, v.department_id) AS department_name,
    COUNT(CASE WHEN v.consultation_minutes > 0 THEN 1 END) AS valid_visits,
    ROUND(AVG(CASE WHEN v.consultation_minutes > 0 THEN v.consultation_minutes END), 2) AS avg_consultation_minutes,
    MIN(CASE WHEN v.consultation_minutes > 0 THEN v.consultation_minutes END) AS min_consultation_minutes,
    MAX(CASE WHEN v.consultation_minutes > 0 THEN v.consultation_minutes END) AS max_consultation_minutes
FROM stg_visit v
LEFT JOIN stg_department d ON d.department_id = v.department_id
GROUP BY v.department_id, COALESCE(d.department_name, v.department_id)
ORDER BY avg_consultation_minutes DESC;


-- ----------------------------------------------------------------------------
-- QUERY 7: Laboratory Turnaround Time by Test and Department
-- Business Explanation: Identifies diagnostic tests and departments with slow
-- lab result turnaround (hours) and tracks SLA breaches (>24h).
-- ----------------------------------------------------------------------------
SELECT
    COALESCE(d.department_name, l.department_id) AS department_name,
    l.test_name,
    l.test_category,
    COUNT(*) AS total_orders,
    COUNT(CASE WHEN l.result_datetime IS NOT NULL AND l.result_datetime >= l.order_datetime THEN 1 END) AS completed_with_tat,
    ROUND(AVG(CASE WHEN l.result_datetime >= l.order_datetime
                   THEN TIMESTAMPDIFF(MINUTE, l.order_datetime, l.result_datetime) / 60.0 END), 2) AS avg_tat_hours,
    SUM(CASE WHEN l.result_datetime >= l.order_datetime
              AND TIMESTAMPDIFF(MINUTE, l.order_datetime, l.result_datetime) / 60.0 > 24.0 THEN 1 ELSE 0 END) AS orders_over_24h_sla
FROM stg_lab_order l
LEFT JOIN stg_department d ON d.department_id = l.department_id
GROUP BY COALESCE(d.department_name, l.department_id), l.test_name, l.test_category
ORDER BY avg_tat_hours DESC, total_orders DESC;


-- ----------------------------------------------------------------------------
-- QUERY 8: Top Departments by Patient Visits
-- Business Explanation: Ranks departments by realized visit volume and share
-- of total hospital encounters for resource allocation.
-- ----------------------------------------------------------------------------
SELECT
    v.department_id,
    COALESCE(d.department_name, v.department_id) AS department_name,
    COUNT(*) AS total_visits,
    COUNT(DISTINCT COALESCE(v.canonical_patient_id, v.patient_id)) AS unique_patients,
    ROUND(100.0 * COUNT(*) / NULLIF((SELECT COUNT(*) FROM stg_visit), 0), 2) AS share_of_visits_pct
FROM stg_visit v
LEFT JOIN stg_department d ON d.department_id = v.department_id
GROUP BY v.department_id, COALESCE(d.department_name, v.department_id)
ORDER BY total_visits DESC;


-- ----------------------------------------------------------------------------
-- QUERY 9: Prescription Versus Pharmacy Dispensing Analysis
-- Business Explanation: Reconciles prescribed vs valid dispensed quantities
-- (excluding cancelled 0-qty dispenses) to detect fulfillment gaps and revenue leakage.
-- ----------------------------------------------------------------------------
WITH dsp_agg AS (
    SELECT
        prescription_id,
        SUM(CASE WHEN UPPER(status) <> 'CANCELLED' THEN 1 ELSE 0 END) AS valid_txn_count,
        SUM(CASE WHEN UPPER(status) <> 'CANCELLED' AND quantity_dispensed >= 0 THEN quantity_dispensed ELSE 0 END) AS valid_dispensed_qty
    FROM stg_pharmacy_dispensing
    GROUP BY prescription_id
),
rx_classified AS (
    SELECT
        rx.prescription_id,
        rx.quantity_prescribed,
        COALESCE(da.valid_dispensed_qty, 0) AS dispensed_qty,
        CASE
            WHEN COALESCE(da.valid_txn_count, 0) = 0 OR COALESCE(da.valid_dispensed_qty, 0) = 0 THEN 'NOT DISPENSED'
            WHEN da.valid_dispensed_qty = rx.quantity_prescribed THEN 'FULLY DISPENSED'
            WHEN da.valid_dispensed_qty < rx.quantity_prescribed THEN 'PARTIALLY DISPENSED'
            ELSE 'EXCESS DISPENSED'
        END AS reconciliation_status
    FROM stg_prescription rx
    LEFT JOIN dsp_agg da ON da.prescription_id = rx.prescription_id
)
SELECT
    reconciliation_status,
    COUNT(*) AS prescription_count,
    SUM(quantity_prescribed) AS total_prescribed_qty,
    SUM(dispensed_qty) AS total_dispensed_qty,
    SUM(dispensed_qty) - SUM(quantity_prescribed) AS net_qty_variance,
    ROUND(100.0 * COUNT(*) / NULLIF((SELECT COUNT(*) FROM stg_prescription), 0), 2) AS share_of_prescriptions_pct
FROM rx_classified
GROUP BY reconciliation_status
ORDER BY prescription_count DESC;


-- ----------------------------------------------------------------------------
-- QUERY 10: Fully Paid, Partially Paid, Unpaid & Overpaid Bill Analysis
-- Business Explanation: Classifies every hospital bill strictly against
-- successful payment transactions (Completed/Success/Successful only).
-- ----------------------------------------------------------------------------
WITH pay_agg AS (
    SELECT
        bill_id,
        SUM(CASE WHEN UPPER(status) IN ('COMPLETED', 'SUCCESS', 'SUCCESSFUL') THEN amount_paid ELSE 0.00 END) AS successful_paid
    FROM stg_payment
    GROUP BY bill_id
),
bill_classified AS (
    SELECT
        b.bill_id,
        b.net_amount,
        COALESCE(pa.successful_paid, 0.00) AS successful_paid,
        b.net_amount - COALESCE(pa.successful_paid, 0.00) AS outstanding_balance,
        CASE
            WHEN COALESCE(pa.successful_paid, 0.00) <= 0.00 THEN 'UNPAID'
            WHEN ABS(b.net_amount - pa.successful_paid) <= 0.01 THEN 'FULLY PAID'
            WHEN pa.successful_paid < b.net_amount - 0.01 THEN 'PARTIALLY PAID'
            ELSE 'OVERPAID'
        END AS reconciliation_status
    FROM stg_bill b
    LEFT JOIN pay_agg pa ON pa.bill_id = b.bill_id
)
SELECT
    reconciliation_status,
    COUNT(*) AS bill_count,
    ROUND(SUM(net_amount), 2) AS total_billed_amount,
    ROUND(SUM(successful_paid), 2) AS total_collected_amount,
    ROUND(SUM(outstanding_balance), 2) AS total_outstanding_balance,
    ROUND(100.0 * COUNT(*) / NULLIF((SELECT COUNT(*) FROM stg_bill), 0), 2) AS share_of_bills_pct
FROM bill_classified
GROUP BY reconciliation_status
ORDER BY bill_count DESC;


-- ----------------------------------------------------------------------------
-- QUERY 11: Daily Hospital Revenue and Successful Collections
-- Business Explanation: Tracks daily net billed revenue vs actual cash/digital
-- collections (successful transactions only) to monitor cash-flow realization.
-- ----------------------------------------------------------------------------
WITH dates AS (
    SELECT bill_date AS activity_date FROM stg_bill WHERE bill_date IS NOT NULL
    UNION
    SELECT DATE(payment_datetime) FROM stg_payment WHERE payment_datetime IS NOT NULL
),
d_bill AS (
    SELECT bill_date AS activity_date,
           COUNT(*) AS bills_issued,
           ROUND(SUM(net_amount), 2) AS billed_net_amount
    FROM stg_bill GROUP BY bill_date
),
d_pay AS (
    SELECT DATE(payment_datetime) AS activity_date,
           COUNT(CASE WHEN UPPER(status) IN ('COMPLETED', 'SUCCESS', 'SUCCESSFUL') THEN 1 END) AS successful_txns,
           ROUND(SUM(CASE WHEN UPPER(status) IN ('COMPLETED', 'SUCCESS', 'SUCCESSFUL') THEN amount_paid ELSE 0.00 END), 2) AS collected_amount,
           ROUND(SUM(CASE WHEN UPPER(status) = 'FAILED' THEN amount_paid ELSE 0.00 END), 2) AS failed_amount
    FROM stg_payment GROUP BY DATE(payment_datetime)
)
SELECT
    dt.activity_date,
    COALESCE(db.bills_issued, 0) AS bills_issued,
    COALESCE(db.billed_net_amount, 0.00) AS billed_net_amount,
    COALESCE(dp.successful_txns, 0) AS successful_txns,
    COALESCE(dp.collected_amount, 0.00) AS collected_amount,
    COALESCE(dp.failed_amount, 0.00) AS failed_amount,
    ROUND(SUM(COALESCE(db.billed_net_amount, 0.00)) OVER (ORDER BY dt.activity_date), 2) AS cumulative_billed,
    ROUND(SUM(COALESCE(dp.collected_amount, 0.00)) OVER (ORDER BY dt.activity_date), 2) AS cumulative_collected
FROM dates dt
LEFT JOIN d_bill db ON db.activity_date = dt.activity_date
LEFT JOIN d_pay dp  ON dp.activity_date = dt.activity_date
ORDER BY dt.activity_date;


-- ----------------------------------------------------------------------------
-- QUERY 12: Inpatient Admission and Average Length-of-Stay (LOS) Analysis
-- Business Explanation: Tracks ward/department inpatient utilization and
-- discharge turnaround (hours and days), excluding still-admitted and invalid intervals.
-- ----------------------------------------------------------------------------
SELECT
    adm.department_id,
    COALESCE(d.department_name, adm.department_id) AS department_name,
    COUNT(*) AS total_admissions,
    SUM(CASE WHEN UPPER(adm.status) = 'DISCHARGED' THEN 1 ELSE 0 END) AS discharged_count,
    SUM(CASE WHEN UPPER(adm.status) = 'TRANSFERRED' THEN 1 ELSE 0 END) AS transferred_count,
    SUM(CASE WHEN UPPER(adm.status) = 'ADMITTED' THEN 1 ELSE 0 END) AS active_inpatients,
    ROUND(AVG(CASE WHEN adm.discharge_datetime IS NOT NULL AND adm.discharge_datetime >= adm.admission_datetime
                   THEN TIMESTAMPDIFF(MINUTE, adm.admission_datetime, adm.discharge_datetime) / 60.0 END), 2) AS avg_los_hours,
    ROUND(AVG(CASE WHEN adm.discharge_datetime IS NOT NULL AND adm.discharge_datetime >= adm.admission_datetime
                   THEN TIMESTAMPDIFF(MINUTE, adm.admission_datetime, adm.discharge_datetime) / 1440.0 END), 2) AS avg_los_days
FROM stg_admission adm
LEFT JOIN stg_department d ON d.department_id = adm.department_id
GROUP BY adm.department_id, COALESCE(d.department_name, adm.department_id)
ORDER BY total_admissions DESC;


-- ----------------------------------------------------------------------------
-- QUERY 13 (Bonus): Patients with Repeated Visits (Canonical Deduplicated)
-- Business Explanation: Identifies returning patients using canonical_patient_id
-- to support chronic-care management and revisit-rate monitoring.
-- ----------------------------------------------------------------------------
SELECT
    COALESCE(v.canonical_patient_id, v.patient_id) AS canonical_patient_id,
    COUNT(*) AS visit_count,
    COUNT(DISTINCT v.department_id) AS departments_visited,
    MIN(v.visit_datetime) AS first_visit_dt,
    MAX(v.visit_datetime) AS last_visit_dt,
    DATEDIFF(MAX(v.visit_datetime), MIN(v.visit_datetime)) AS care_span_days
FROM stg_visit v
GROUP BY COALESCE(v.canonical_patient_id, v.patient_id)
HAVING COUNT(*) > 1
ORDER BY visit_count DESC, care_span_days DESC;


-- ----------------------------------------------------------------------------
-- QUERY 14 (Bonus): Appointments Without Corresponding Visits
-- Business Explanation: Flags appointment records with no realized visit,
-- including anomalies where appointment status is marked 'Completed'.
-- ----------------------------------------------------------------------------
SELECT
    a.appointment_id,
    COALESCE(a.canonical_patient_id, a.patient_id) AS canonical_patient_id,
    COALESCE(d.department_name, a.department_id) AS department_name,
    a.doctor_id,
    a.appointment_datetime,
    a.appointment_type,
    a.status AS appointment_status,
    CASE WHEN UPPER(a.status) = 'COMPLETED' THEN 'ANOMALY_COMPLETED_NO_VISIT' ELSE 'EXPECTED_OR_OPEN' END AS gap_flag
FROM stg_appointment a
LEFT JOIN stg_visit v ON v.appointment_id = a.appointment_id
LEFT JOIN stg_department d ON d.department_id = a.department_id
WHERE v.visit_id IS NULL
ORDER BY gap_flag, a.appointment_datetime DESC;


-- ----------------------------------------------------------------------------
-- QUERY 15 (Bonus): Unmatched Laboratory Orders
-- Business Explanation: Audits lab orders missing valid visit or patient links
-- to protect diagnostic integrity and billing completeness.
-- ----------------------------------------------------------------------------
SELECT
    l.lab_order_id,
    l.visit_id,
    l.patient_id,
    l.department_id,
    l.test_name,
    l.order_datetime,
    l.status
FROM stg_lab_order l
LEFT JOIN stg_visit v ON v.visit_id = l.visit_id
LEFT JOIN stg_patient p ON p.patient_id = l.patient_id
WHERE v.visit_id IS NULL OR p.patient_id IS NULL;


-- ----------------------------------------------------------------------------
-- QUERY 16 (Bonus): Department-Wise Daily Patient Volume
-- Business Explanation: Granular daily visit volume and unique patient count
-- by department for staffing schedules and trend dashboards.
-- ----------------------------------------------------------------------------
SELECT
    DATE(v.visit_datetime) AS visit_date,
    v.department_id,
    COALESCE(d.department_name, v.department_id) AS department_name,
    COUNT(*) AS visit_count,
    COUNT(DISTINCT COALESCE(v.canonical_patient_id, v.patient_id)) AS unique_patients
FROM stg_visit v
LEFT JOIN stg_department d ON d.department_id = v.department_id
WHERE v.visit_datetime IS NOT NULL
GROUP BY DATE(v.visit_datetime), v.department_id, COALESCE(d.department_name, v.department_id)
ORDER BY visit_date, visit_count DESC;


-- ----------------------------------------------------------------------------
-- QUERY 17 (Bonus): Batch-Level ETL Quality Statistics
-- Business Explanation: Summarizes Member 3's ETL run-control audit logs to
-- verify pipeline reliability, throughput, and record acceptance rates.
-- ----------------------------------------------------------------------------
SELECT
    batch_id,
    load_type,
    COUNT(*) AS dataset_runs,
    SUM(CASE WHEN run_status = 'SUCCESS' THEN 1 ELSE 0 END) AS succeeded_runs,
    SUM(source_record_count) AS source_records,
    SUM(inserted_count) AS inserted_records,
    SUM(updated_count) AS updated_records,
    SUM(rejected_count) AS rejected_records,
    SUM(failed_count) AS failed_records,
    ROUND(100.0 * (SUM(source_record_count) - SUM(rejected_count) - SUM(failed_count))
          / NULLIF(SUM(source_record_count), 0), 2) AS load_validity_pct,
    ROUND(SUM(duration_seconds), 3) AS total_duration_seconds
FROM etl_run_control
GROUP BY batch_id, load_type
ORDER BY MIN(start_time) DESC;


-- ----------------------------------------------------------------------------
-- QUERY 18 (Bonus): Patient Journey Completion Analysis
-- Business Explanation: Breaks down canonical patients by journey status and
-- furthest care stage reached using vw_patient_journey (from 01_patient_journey.sql).
-- ----------------------------------------------------------------------------
SELECT
    journey_status,
    furthest_journey_stage,
    COUNT(*) AS canonical_patient_count,
    ROUND(100.0 * COUNT(*) / NULLIF((SELECT COUNT(*) FROM vw_patient_journey), 0), 2) AS share_of_patients_pct,
    ROUND(SUM(total_billed_net), 2) AS total_billed_net,
    ROUND(SUM(total_collected_payment), 2) AS total_collected_payment,
    ROUND(SUM(outstanding_balance), 2) AS total_outstanding_balance
FROM vw_patient_journey
GROUP BY journey_status, furthest_journey_stage
ORDER BY canonical_patient_count DESC;
