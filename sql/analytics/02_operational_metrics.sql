-- ============================================================================
-- Member 4 - Mission F: Healthcare Operational Metrics
-- Database: healthcare_dwh (MySQL 8.0+)
--
-- IMPORTANT SCHEMA NOTE:
--   Member 3's stg_visit contains visit_datetime and consultation_minutes
--   (separate checkin_time / consultation_start / consultation_end exist only
--   in Member 2's unaligned target schema sql/02_create_tables.sql).
--   Therefore:
--     - Waiting Time (proxy) = visit_datetime - appointment_datetime (minutes)
--     - Consultation Duration = stg_visit.consultation_minutes (minutes)
--   All invalid negative durations and NULL timestamps are excluded cleanly.
-- ============================================================================

USE healthcare_dwh;

-- 1. Appointment Status Summary & Rates
SELECT
    COUNT(*) AS total_appointments,
    SUM(CASE WHEN UPPER(status) = 'COMPLETED' THEN 1 ELSE 0 END) AS completed_appointments,
    SUM(CASE WHEN UPPER(status) = 'CANCELLED' THEN 1 ELSE 0 END) AS cancelled_appointments,
    SUM(CASE WHEN UPPER(status) = 'NO-SHOW' THEN 1 ELSE 0 END) AS missed_no_show_appointments,
    SUM(CASE WHEN UPPER(status) = 'SCHEDULED' THEN 1 ELSE 0 END) AS pending_scheduled_appointments,
    ROUND(100.0 * SUM(CASE WHEN UPPER(status) = 'COMPLETED' THEN 1 ELSE 0 END) / NULLIF(COUNT(*), 0), 2) AS completion_rate_pct,
    ROUND(100.0 * SUM(CASE WHEN UPPER(status) = 'NO-SHOW' THEN 1 ELSE 0 END) / NULLIF(COUNT(*), 0), 2) AS no_show_rate_pct,
    ROUND(100.0 * SUM(CASE WHEN UPPER(status) = 'CANCELLED' THEN 1 ELSE 0 END) / NULLIF(COUNT(*), 0), 2) AS cancellation_rate_pct
FROM stg_appointment;

-- 2. Patient Waiting Time Proxy (appointment_datetime -> visit_datetime)
SELECT
    COUNT(*) AS matched_visits,
    SUM(CASE WHEN a.appointment_datetime IS NULL OR v.visit_datetime IS NULL THEN 1 ELSE 0 END) AS missing_timestamp_count,
    SUM(CASE WHEN v.visit_datetime < a.appointment_datetime THEN 1 ELSE 0 END) AS excluded_negative_count,
    ROUND(AVG(CASE WHEN v.visit_datetime >= a.appointment_datetime
                   THEN TIMESTAMPDIFF(MINUTE, a.appointment_datetime, v.visit_datetime) END), 2) AS avg_wait_minutes,
    MIN(CASE WHEN v.visit_datetime >= a.appointment_datetime
             THEN TIMESTAMPDIFF(MINUTE, a.appointment_datetime, v.visit_datetime) END) AS min_wait_minutes,
    MAX(CASE WHEN v.visit_datetime >= a.appointment_datetime
             THEN TIMESTAMPDIFF(MINUTE, a.appointment_datetime, v.visit_datetime) END) AS max_wait_minutes
FROM stg_visit v
LEFT JOIN stg_appointment a ON a.appointment_id = v.appointment_id;

-- 3. Consultation Duration Overall & by Visit Type
SELECT
    COALESCE(visit_type, 'Unknown') AS visit_type,
    COUNT(*) AS total_visits,
    SUM(CASE WHEN consultation_minutes IS NULL THEN 1 ELSE 0 END) AS missing_duration_count,
    SUM(CASE WHEN consultation_minutes <= 0 THEN 1 ELSE 0 END) AS excluded_invalid_count,
    ROUND(AVG(CASE WHEN consultation_minutes > 0 THEN consultation_minutes END), 2) AS avg_consultation_minutes,
    MIN(CASE WHEN consultation_minutes > 0 THEN consultation_minutes END) AS min_consultation_minutes,
    MAX(CASE WHEN consultation_minutes > 0 THEN consultation_minutes END) AS max_consultation_minutes
FROM stg_visit
GROUP BY COALESCE(visit_type, 'Unknown')
ORDER BY total_visits DESC;

-- 4. Inpatient Length of Stay (LOS) Summary
SELECT
    COUNT(*) AS total_admissions,
    SUM(CASE WHEN UPPER(status) = 'DISCHARGED' THEN 1 ELSE 0 END) AS discharged_count,
    SUM(CASE WHEN UPPER(status) = 'TRANSFERRED' THEN 1 ELSE 0 END) AS transferred_count,
    SUM(CASE WHEN UPPER(status) = 'ADMITTED' THEN 1 ELSE 0 END) AS active_admitted_count,
    SUM(CASE WHEN UPPER(status) = 'CANCELLED' THEN 1 ELSE 0 END) AS cancelled_admissions,
    SUM(CASE WHEN discharge_datetime IS NOT NULL AND discharge_datetime < admission_datetime THEN 1 ELSE 0 END) AS excluded_negative_los_count,
    ROUND(AVG(CASE WHEN discharge_datetime IS NOT NULL AND admission_datetime IS NOT NULL
                    AND discharge_datetime >= admission_datetime
                   THEN TIMESTAMPDIFF(MINUTE, admission_datetime, discharge_datetime) / 60.0 END), 2) AS avg_los_hours,
    ROUND(AVG(CASE WHEN discharge_datetime IS NOT NULL AND admission_datetime IS NOT NULL
                    AND discharge_datetime >= admission_datetime
                   THEN TIMESTAMPDIFF(MINUTE, admission_datetime, discharge_datetime) / 1440.0 END), 2) AS avg_los_days,
    ROUND(MIN(CASE WHEN discharge_datetime IS NOT NULL AND admission_datetime IS NOT NULL
                    AND discharge_datetime >= admission_datetime
                   THEN TIMESTAMPDIFF(MINUTE, admission_datetime, discharge_datetime) / 24.0 / 60.0 END), 2) AS min_los_days,
    ROUND(MAX(CASE WHEN discharge_datetime IS NOT NULL AND admission_datetime IS NOT NULL
                    AND discharge_datetime >= admission_datetime
                   THEN TIMESTAMPDIFF(MINUTE, admission_datetime, discharge_datetime) / 24.0 / 60.0 END), 2) AS max_los_days
FROM stg_admission;

-- 5. Daily Hospital Operational Metrics (unified date spine from actual events)
WITH event_dates AS (
    SELECT DATE(appointment_datetime) AS metric_date FROM stg_appointment WHERE appointment_datetime IS NOT NULL
    UNION
    SELECT DATE(visit_datetime) FROM stg_visit WHERE visit_datetime IS NOT NULL
    UNION
    SELECT DATE(order_datetime) FROM stg_lab_order WHERE order_datetime IS NOT NULL
    UNION
    SELECT bill_date FROM stg_bill WHERE bill_date IS NOT NULL
    UNION
    SELECT DATE(payment_datetime) FROM stg_payment WHERE payment_datetime IS NOT NULL
    UNION
    SELECT DATE(admission_datetime) FROM stg_admission WHERE admission_datetime IS NOT NULL
    UNION
    SELECT DATE(discharge_datetime) FROM stg_admission WHERE discharge_datetime IS NOT NULL
),
d_apt AS (
    SELECT DATE(appointment_datetime) AS metric_date,
           COUNT(*) AS appointments,
           SUM(CASE WHEN UPPER(status) = 'COMPLETED' THEN 1 ELSE 0 END) AS completed_appointments,
           SUM(CASE WHEN UPPER(status) = 'NO-SHOW' THEN 1 ELSE 0 END) AS no_show_appointments
    FROM stg_appointment GROUP BY DATE(appointment_datetime)
),
d_vis AS (
    SELECT DATE(v.visit_datetime) AS metric_date,
           COUNT(*) AS visits,
           COUNT(DISTINCT COALESCE(v.canonical_patient_id, v.patient_id)) AS unique_patients_visited,
           ROUND(AVG(CASE WHEN a.appointment_datetime IS NOT NULL AND v.visit_datetime >= a.appointment_datetime
                          THEN TIMESTAMPDIFF(MINUTE, a.appointment_datetime, v.visit_datetime) END), 2) AS avg_wait_minutes,
           ROUND(AVG(CASE WHEN v.consultation_minutes > 0 THEN v.consultation_minutes END), 2) AS avg_consultation_minutes
    FROM stg_visit v
    LEFT JOIN stg_appointment a ON a.appointment_id = v.appointment_id
    GROUP BY DATE(v.visit_datetime)
),
d_lab AS (
    SELECT DATE(order_datetime) AS metric_date, COUNT(*) AS lab_orders
    FROM stg_lab_order GROUP BY DATE(order_datetime)
),
d_bill AS (
    SELECT bill_date AS metric_date, COALESCE(SUM(net_amount), 0.00) AS billed_net_amount
    FROM stg_bill GROUP BY bill_date
),
d_pay AS (
    SELECT DATE(payment_datetime) AS metric_date,
           COALESCE(SUM(CASE WHEN UPPER(status) IN ('COMPLETED', 'SUCCESS', 'SUCCESSFUL') THEN amount_paid ELSE 0 END), 0.00) AS collected_amount
    FROM stg_payment GROUP BY DATE(payment_datetime)
),
d_adm AS (
    SELECT DATE(admission_datetime) AS metric_date, COUNT(*) AS admissions
    FROM stg_admission WHERE admission_datetime IS NOT NULL GROUP BY DATE(admission_datetime)
),
d_dis AS (
    SELECT DATE(discharge_datetime) AS metric_date, COUNT(*) AS discharges
    FROM stg_admission WHERE discharge_datetime IS NOT NULL GROUP BY DATE(discharge_datetime)
)
SELECT
    e.metric_date,
    COALESCE(da.appointments, 0) AS appointments,
    COALESCE(da.completed_appointments, 0) AS completed_appointments,
    COALESCE(da.no_show_appointments, 0) AS no_show_appointments,
    COALESCE(dv.visits, 0) AS visits,
    COALESCE(dv.unique_patients_visited, 0) AS unique_patients_visited,
    dv.avg_wait_minutes,
    dv.avg_consultation_minutes,
    COALESCE(dl.lab_orders, 0) AS lab_orders,
    COALESCE(dadm.admissions, 0) AS admissions,
    COALESCE(ddis.discharges, 0) AS discharges,
    COALESCE(db.billed_net_amount, 0.00) AS billed_net_amount,
    COALESCE(dp.collected_amount, 0.00) AS collected_amount
FROM event_dates e
LEFT JOIN d_apt da    ON da.metric_date = e.metric_date
LEFT JOIN d_vis dv    ON dv.metric_date = e.metric_date
LEFT JOIN d_lab dl    ON dl.metric_date = e.metric_date
LEFT JOIN d_bill db   ON db.metric_date = e.metric_date
LEFT JOIN d_pay dp    ON dp.metric_date = e.metric_date
LEFT JOIN d_adm dadm  ON dadm.metric_date = e.metric_date
LEFT JOIN d_dis ddis  ON ddis.metric_date = e.metric_date
ORDER BY e.metric_date;
