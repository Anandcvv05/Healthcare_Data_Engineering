-- ============================================================================
-- Member 4 - Mission E: Complete Patient Journey Analytics Views & Gap Queries
-- Database: healthcare_dwh (MySQL 8.0+)
-- Source Schema: Member 3 standardized staging tables (stg_*) aligned with
--                Member 1 clean datasets & canonical patient cross-reference.
--
-- Design Principles:
--   1. Deduplicate patient identity using COALESCE(canonical_patient_id, patient_id)
--      so merged duplicate patient IDs (198 raw -> 180 canonical) never inflate counts.
--   2. Pre-aggregate every 1-to-many child entity at the canonical_patient_id or
--      visit_id grain BEFORE joining to prevent row fan-out and double-counted money.
--   3. Preserve raw patient_id counts/lists for full audit traceability back to source.
--   4. Compatible with Member 2's sql/02_create_tables.sql once column alignment is done
--      (see docs/member4_architecture.md for mapping notes).
-- ============================================================================

USE healthcare_dwh;

-- ----------------------------------------------------------------------------
-- 1. Integrated Canonical Patient Journey View (Grain: 1 row per canonical patient)
-- ----------------------------------------------------------------------------
CREATE OR REPLACE VIEW vw_patient_journey AS
WITH pat_agg AS (
    SELECT
        COALESCE(canonical_patient_id, patient_id) AS canonical_patient_id,
        GROUP_CONCAT(DISTINCT patient_id ORDER BY patient_id SEPARATOR ', ') AS raw_patient_ids,
        COUNT(DISTINCT patient_id) AS raw_record_count,
        MIN(registered_date) AS registration_date,
        MIN(CASE WHEN COALESCE(canonical_patient_id, patient_id) = CONCAT('CAN-', patient_id) THEN first_name END) AS primary_first_name,
        MIN(first_name) AS fallback_first_name,
        MIN(CASE WHEN COALESCE(canonical_patient_id, patient_id) = CONCAT('CAN-', patient_id) THEN last_name END) AS primary_last_name,
        MIN(last_name) AS fallback_last_name,
        MIN(gender) AS gender,
        MIN(date_of_birth) AS date_of_birth,
        MIN(city) AS city,
        MIN(state) AS state,
        MIN(blood_group) AS blood_group,
        MIN(insurance_provider) AS insurance_provider,
        MIN(status) AS patient_status
    FROM stg_patient
    GROUP BY COALESCE(canonical_patient_id, patient_id)
),
apt_agg AS (
    SELECT
        COALESCE(canonical_patient_id, patient_id) AS canonical_patient_id,
        COUNT(DISTINCT appointment_id) AS appointment_count,
        SUM(CASE WHEN UPPER(status) = 'COMPLETED' THEN 1 ELSE 0 END) AS completed_appointments,
        SUM(CASE WHEN UPPER(status) = 'CANCELLED' THEN 1 ELSE 0 END) AS cancelled_appointments,
        SUM(CASE WHEN UPPER(status) = 'NO-SHOW' THEN 1 ELSE 0 END) AS no_show_appointments,
        SUM(CASE WHEN UPPER(status) = 'SCHEDULED' THEN 1 ELSE 0 END) AS scheduled_appointments,
        MIN(appointment_datetime) AS first_appointment_dt,
        MAX(appointment_datetime) AS last_appointment_dt
    FROM stg_appointment
    GROUP BY COALESCE(canonical_patient_id, patient_id)
),
vis_agg AS (
    SELECT
        COALESCE(canonical_patient_id, patient_id) AS canonical_patient_id,
        COUNT(DISTINCT visit_id) AS visit_count,
        COUNT(DISTINCT department_id) AS departments_visited,
        ROUND(AVG(CASE WHEN consultation_minutes > 0 THEN consultation_minutes END), 2) AS avg_consultation_minutes,
        MIN(visit_datetime) AS first_visit_dt,
        MAX(visit_datetime) AS last_visit_dt
    FROM stg_visit
    GROUP BY COALESCE(canonical_patient_id, patient_id)
),
lab_agg AS (
    SELECT
        COALESCE(canonical_patient_id, patient_id) AS canonical_patient_id,
        COUNT(DISTINCT lab_order_id) AS lab_order_count,
        SUM(CASE WHEN UPPER(status) = 'COMPLETED' THEN 1 ELSE 0 END) AS completed_lab_count,
        SUM(CASE WHEN UPPER(status) IN ('ORDERED', 'IN-PROGRESS') THEN 1 ELSE 0 END) AS pending_lab_count
    FROM stg_lab_order
    GROUP BY COALESCE(canonical_patient_id, patient_id)
),
rx_agg AS (
    SELECT
        COALESCE(canonical_patient_id, patient_id) AS canonical_patient_id,
        COUNT(DISTINCT prescription_id) AS prescription_count,
        COALESCE(SUM(CASE WHEN quantity_prescribed >= 0 THEN quantity_prescribed ELSE 0 END), 0) AS total_prescribed_qty
    FROM stg_prescription
    GROUP BY COALESCE(canonical_patient_id, patient_id)
),
dsp_agg AS (
    SELECT
        COALESCE(canonical_patient_id, patient_id) AS canonical_patient_id,
        COUNT(DISTINCT dispense_id) AS dispense_record_count,
        COUNT(DISTINCT CASE WHEN UPPER(status) <> 'CANCELLED' AND quantity_dispensed > 0 THEN prescription_id END) AS dispensed_rx_count,
        COALESCE(SUM(CASE WHEN UPPER(status) <> 'CANCELLED' AND quantity_dispensed >= 0 THEN quantity_dispensed ELSE 0 END), 0) AS total_valid_dispensed_qty
    FROM stg_pharmacy_dispensing
    GROUP BY COALESCE(canonical_patient_id, patient_id)
),
bill_agg AS (
    SELECT
        COALESCE(canonical_patient_id, patient_id) AS canonical_patient_id,
        COUNT(DISTINCT bill_id) AS bill_count,
        COALESCE(SUM(net_amount), 0.00) AS total_billed_net,
        COALESCE(SUM(CASE WHEN UPPER(status) <> 'CANCELLED' THEN net_amount ELSE 0 END), 0.00) AS active_billed_net
    FROM stg_bill
    GROUP BY COALESCE(canonical_patient_id, patient_id)
),
pay_agg AS (
    SELECT
        COALESCE(canonical_patient_id, patient_id) AS canonical_patient_id,
        COUNT(DISTINCT payment_id) AS payment_attempt_count,
        COUNT(DISTINCT CASE WHEN UPPER(status) IN ('COMPLETED', 'SUCCESS', 'SUCCESSFUL') THEN payment_id END) AS successful_payment_count,
        COALESCE(SUM(CASE WHEN UPPER(status) IN ('COMPLETED', 'SUCCESS', 'SUCCESSFUL') THEN amount_paid ELSE 0 END), 0.00) AS total_collected_payment
    FROM stg_payment
    GROUP BY COALESCE(canonical_patient_id, patient_id)
),
adm_agg AS (
    SELECT
        COALESCE(canonical_patient_id, patient_id) AS canonical_patient_id,
        COUNT(DISTINCT admission_id) AS admission_count,
        SUM(CASE WHEN discharge_datetime IS NOT NULL THEN 1 ELSE 0 END) AS discharge_count,
        SUM(CASE WHEN UPPER(status) = 'ADMITTED' THEN 1 ELSE 0 END) AS active_admission_count
    FROM stg_admission
    GROUP BY COALESCE(canonical_patient_id, patient_id)
)
SELECT
    p.canonical_patient_id,
    p.raw_patient_ids,
    p.raw_record_count,
    CONCAT(COALESCE(p.primary_first_name, p.fallback_first_name), ' ',
           COALESCE(p.primary_last_name, p.fallback_last_name)) AS patient_name,
    p.gender,
    p.date_of_birth,
    p.city,
    p.state,
    p.blood_group,
    p.insurance_provider,
    p.patient_status,
    p.registration_date,
    COALESCE(a.appointment_count, 0) AS appointment_count,
    COALESCE(a.completed_appointments, 0) AS completed_appointments,
    COALESCE(a.cancelled_appointments, 0) AS cancelled_appointments,
    COALESCE(a.no_show_appointments, 0) AS no_show_appointments,
    COALESCE(a.scheduled_appointments, 0) AS scheduled_appointments,
    COALESCE(v.visit_count, 0) AS visit_count,
    COALESCE(v.departments_visited, 0) AS departments_visited,
    v.avg_consultation_minutes,
    COALESCE(l.lab_order_count, 0) AS lab_order_count,
    COALESCE(l.completed_lab_count, 0) AS completed_lab_count,
    COALESCE(l.pending_lab_count, 0) AS pending_lab_count,
    COALESCE(rx.prescription_count, 0) AS prescription_count,
    COALESCE(rx.total_prescribed_qty, 0) AS total_prescribed_qty,
    COALESCE(dsp.dispense_record_count, 0) AS dispense_record_count,
    COALESCE(dsp.dispensed_rx_count, 0) AS dispensed_rx_count,
    COALESCE(dsp.total_valid_dispensed_qty, 0) AS total_valid_dispensed_qty,
    COALESCE(b.bill_count, 0) AS bill_count,
    COALESCE(b.total_billed_net, 0.00) AS total_billed_net,
    COALESCE(b.active_billed_net, 0.00) AS active_billed_net,
    COALESCE(pay.payment_attempt_count, 0) AS payment_attempt_count,
    COALESCE(pay.successful_payment_count, 0) AS successful_payment_count,
    COALESCE(pay.total_collected_payment, 0.00) AS total_collected_payment,
    ROUND(COALESCE(b.total_billed_net, 0.00) - COALESCE(pay.total_collected_payment, 0.00), 2) AS outstanding_balance,
    COALESCE(adm.admission_count, 0) AS admission_count,
    COALESCE(adm.discharge_count, 0) AS discharge_count,
    COALESCE(adm.active_admission_count, 0) AS active_admission_count,
    a.first_appointment_dt,
    a.last_appointment_dt,
    v.first_visit_dt,
    v.last_visit_dt,
    CASE
        WHEN COALESCE(adm.discharge_count, 0) > 0 THEN 'Discharged'
        WHEN COALESCE(adm.admission_count, 0) > 0 THEN 'Admitted'
        WHEN COALESCE(pay.successful_payment_count, 0) > 0 THEN 'Payment Completed'
        WHEN COALESCE(b.bill_count, 0) > 0 THEN 'Billed'
        WHEN COALESCE(dsp.dispensed_rx_count, 0) > 0 THEN 'Pharmacy Dispensed'
        WHEN COALESCE(rx.prescription_count, 0) > 0 THEN 'Prescribed'
        WHEN COALESCE(l.lab_order_count, 0) > 0 THEN 'Lab Ordered'
        WHEN COALESCE(v.visit_count, 0) > 0 THEN 'Visited'
        WHEN COALESCE(a.appointment_count, 0) > 0 THEN 'Appointment Booked'
        ELSE 'Registered Only'
    END AS furthest_journey_stage,
    CASE
        WHEN COALESCE(a.appointment_count, 0) = 0 THEN 'Incomplete - No Appointment'
        WHEN COALESCE(v.visit_count, 0) = 0 THEN 'Incomplete - No Visit'
        WHEN COALESCE(b.bill_count, 0) = 0 THEN 'Incomplete - Unbilled Visit'
        WHEN COALESCE(b.total_billed_net, 0) - COALESCE(pay.total_collected_payment, 0) > 0.01 THEN 'Incomplete - Balance Pending'
        WHEN COALESCE(rx.prescription_count, 0) > COALESCE(dsp.dispensed_rx_count, 0) THEN 'Incomplete - Pending Dispensing'
        WHEN COALESCE(adm.admission_count, 0) > COALESCE(adm.discharge_count, 0) THEN 'Active - Inpatient Care'
        ELSE 'Complete'
    END AS journey_status
FROM pat_agg p
LEFT JOIN apt_agg a   ON a.canonical_patient_id = p.canonical_patient_id
LEFT JOIN vis_agg v   ON v.canonical_patient_id = p.canonical_patient_id
LEFT JOIN lab_agg l   ON l.canonical_patient_id = p.canonical_patient_id
LEFT JOIN rx_agg rx   ON rx.canonical_patient_id = p.canonical_patient_id
LEFT JOIN dsp_agg dsp ON dsp.canonical_patient_id = p.canonical_patient_id
LEFT JOIN bill_agg b  ON b.canonical_patient_id = p.canonical_patient_id
LEFT JOIN pay_agg pay ON pay.canonical_patient_id = p.canonical_patient_id
LEFT JOIN adm_agg adm ON adm.canonical_patient_id = p.canonical_patient_id;


-- ----------------------------------------------------------------------------
-- 2. Visit-Level Integrated Journey View (Grain: 1 row per visit_id)
-- ----------------------------------------------------------------------------
CREATE OR REPLACE VIEW vw_visit_journey AS
WITH lab_v AS (
    SELECT visit_id,
           COUNT(*) AS lab_orders,
           SUM(CASE WHEN UPPER(status) = 'COMPLETED' THEN 1 ELSE 0 END) AS completed_labs
    FROM stg_lab_order GROUP BY visit_id
),
rx_v AS (
    SELECT visit_id,
           COUNT(*) AS prescriptions,
           SUM(quantity_prescribed) AS prescribed_qty
    FROM stg_prescription GROUP BY visit_id
),
dsp_v AS (
    SELECT rx.visit_id,
           COUNT(d.dispense_id) AS dispense_rows,
           SUM(CASE WHEN UPPER(d.status) <> 'CANCELLED' THEN d.quantity_dispensed ELSE 0 END) AS valid_dispensed_qty
    FROM stg_pharmacy_dispensing d
    INNER JOIN stg_prescription rx ON rx.prescription_id = d.prescription_id
    GROUP BY rx.visit_id
),
bill_v AS (
    SELECT visit_id,
           COUNT(*) AS bill_count,
           SUM(net_amount) AS net_billed
    FROM stg_bill GROUP BY visit_id
),
pay_v AS (
    SELECT b.visit_id,
           SUM(CASE WHEN UPPER(p.status) IN ('COMPLETED', 'SUCCESS', 'SUCCESSFUL') THEN p.amount_paid ELSE 0 END) AS collected_amount
    FROM stg_payment p
    INNER JOIN stg_bill b ON b.bill_id = p.bill_id
    GROUP BY b.visit_id
),
adm_v AS (
    SELECT visit_id,
           COUNT(*) AS admission_count,
           SUM(CASE WHEN discharge_datetime IS NOT NULL THEN 1 ELSE 0 END) AS discharge_count
    FROM stg_admission GROUP BY visit_id
)
SELECT
    v.visit_id,
    v.appointment_id,
    COALESCE(v.canonical_patient_id, v.patient_id) AS canonical_patient_id,
    v.patient_id,
    v.department_id,
    d.department_name,
    v.doctor_id,
    a.appointment_datetime,
    a.status AS appointment_status,
    v.visit_datetime,
    CASE
        WHEN a.appointment_datetime IS NOT NULL AND v.visit_datetime >= a.appointment_datetime
        THEN TIMESTAMPDIFF(MINUTE, a.appointment_datetime, v.visit_datetime)
        ELSE NULL
    END AS wait_minutes_proxy,
    v.visit_type,
    v.diagnosis,
    v.icd10_code,
    CASE WHEN v.consultation_minutes > 0 THEN v.consultation_minutes ELSE NULL END AS consultation_minutes,
    COALESCE(lv.lab_orders, 0) AS lab_orders,
    COALESCE(lv.completed_labs, 0) AS completed_labs,
    COALESCE(rv.prescriptions, 0) AS prescriptions,
    COALESCE(rv.prescribed_qty, 0) AS prescribed_qty,
    COALESCE(dv.valid_dispensed_qty, 0) AS valid_dispensed_qty,
    COALESCE(bv.bill_count, 0) AS bill_count,
    COALESCE(bv.net_billed, 0.00) AS net_billed,
    COALESCE(pv.collected_amount, 0.00) AS collected_amount,
    COALESCE(av.admission_count, 0) AS admission_count,
    COALESCE(av.discharge_count, 0) AS discharge_count
FROM stg_visit v
LEFT JOIN stg_appointment a ON a.appointment_id = v.appointment_id
LEFT JOIN stg_department d  ON d.department_id = v.department_id
LEFT JOIN lab_v lv          ON lv.visit_id = v.visit_id
LEFT JOIN rx_v rv           ON rv.visit_id = v.visit_id
LEFT JOIN dsp_v dv          ON dv.visit_id = v.visit_id
LEFT JOIN bill_v bv         ON bv.visit_id = v.visit_id
LEFT JOIN pay_v pv          ON pv.visit_id = v.visit_id
LEFT JOIN adm_v av          ON av.visit_id = v.visit_id;


-- ----------------------------------------------------------------------------
-- 3. Patient Journey Gap Summary Query
-- ----------------------------------------------------------------------------
SELECT 'Canonical patients with no appointments' AS gap_type,
       COUNT(*) AS affected_count
FROM vw_patient_journey WHERE appointment_count = 0
UNION ALL
SELECT 'Raw patient_id records with no appointments',
       COUNT(*)
FROM stg_patient p
LEFT JOIN (SELECT DISTINCT patient_id FROM stg_appointment) a ON a.patient_id = p.patient_id
WHERE a.patient_id IS NULL
UNION ALL
SELECT 'Appointments without visits',
       COUNT(*)
FROM stg_appointment a
LEFT JOIN stg_visit v ON v.appointment_id = a.appointment_id
WHERE v.visit_id IS NULL
UNION ALL
SELECT 'Visits without appointments',
       COUNT(*)
FROM stg_visit v
LEFT JOIN stg_appointment a ON a.appointment_id = v.appointment_id
WHERE a.appointment_id IS NULL
UNION ALL
SELECT 'Visits with Cancelled or No-Show appointment status',
       COUNT(*)
FROM stg_visit v
INNER JOIN stg_appointment a ON a.appointment_id = v.appointment_id
WHERE UPPER(a.status) IN ('CANCELLED', 'NO-SHOW')
UNION ALL
SELECT 'Visits without lab orders',
       COUNT(*)
FROM stg_visit v
LEFT JOIN (SELECT DISTINCT visit_id FROM stg_lab_order) l ON l.visit_id = v.visit_id
WHERE l.visit_id IS NULL
UNION ALL
SELECT 'Visits without prescriptions',
       COUNT(*)
FROM stg_visit v
LEFT JOIN (SELECT DISTINCT visit_id FROM stg_prescription) rx ON rx.visit_id = v.visit_id
WHERE rx.visit_id IS NULL
UNION ALL
SELECT 'Visits without bills',
       COUNT(*)
FROM stg_visit v
LEFT JOIN (SELECT DISTINCT visit_id FROM stg_bill) b ON b.visit_id = v.visit_id
WHERE b.visit_id IS NULL
UNION ALL
SELECT 'Prescriptions without any dispensing row',
       COUNT(*)
FROM stg_prescription rx
LEFT JOIN (SELECT DISTINCT prescription_id FROM stg_pharmacy_dispensing) d
       ON d.prescription_id = rx.prescription_id
WHERE d.prescription_id IS NULL
UNION ALL
SELECT 'Bills without any payment attempt',
       COUNT(*)
FROM stg_bill b
LEFT JOIN (SELECT DISTINCT bill_id FROM stg_payment) p ON p.bill_id = b.bill_id
WHERE p.bill_id IS NULL
UNION ALL
SELECT 'Canonical patients with multiple appointments',
       COUNT(*)
FROM vw_patient_journey WHERE appointment_count > 1
UNION ALL
SELECT 'Canonical patients with repeated visits',
       COUNT(*)
FROM vw_patient_journey WHERE visit_count > 1
UNION ALL
SELECT 'Incomplete patient journeys',
       COUNT(*)
FROM vw_patient_journey WHERE journey_status <> 'Complete';
