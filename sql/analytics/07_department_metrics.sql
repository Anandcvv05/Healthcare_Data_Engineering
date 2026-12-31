-- ============================================================================
-- Member 4 - Mission F & H: Department Performance & Daily Hospital Metrics
-- Database: healthcare_dwh (MySQL 8.0+)
-- ============================================================================

USE healthcare_dwh;

-- 1. Department Operational Scorecard (pre-aggregated to prevent join inflation)
WITH d_apt AS (
    SELECT department_id,
           COUNT(*) AS total_appointments,
           SUM(CASE WHEN UPPER(status) = 'COMPLETED' THEN 1 ELSE 0 END) AS completed_appointments,
           SUM(CASE WHEN UPPER(status) = 'CANCELLED' THEN 1 ELSE 0 END) AS cancelled_appointments,
           SUM(CASE WHEN UPPER(status) = 'NO-SHOW' THEN 1 ELSE 0 END) AS no_show_appointments,
           SUM(CASE WHEN UPPER(status) = 'SCHEDULED' THEN 1 ELSE 0 END) AS scheduled_appointments
    FROM stg_appointment GROUP BY department_id
),
d_vis AS (
    SELECT v.department_id,
           COUNT(*) AS total_visits,
           COUNT(DISTINCT COALESCE(v.canonical_patient_id, v.patient_id)) AS unique_patients,
           SUM(CASE WHEN UPPER(a.status) = 'COMPLETED' THEN 1 ELSE 0 END) AS visits_from_completed_appts,
           ROUND(AVG(CASE WHEN a.appointment_datetime IS NOT NULL AND v.visit_datetime >= a.appointment_datetime
                          THEN TIMESTAMPDIFF(MINUTE, a.appointment_datetime, v.visit_datetime) END), 2) AS avg_wait_minutes,
           ROUND(AVG(CASE WHEN v.consultation_minutes > 0 THEN v.consultation_minutes END), 2) AS avg_consultation_minutes
    FROM stg_visit v
    LEFT JOIN stg_appointment a ON a.appointment_id = v.appointment_id
    GROUP BY v.department_id
),
d_lab AS (
    SELECT department_id,
           COUNT(*) AS total_lab_orders,
           ROUND(AVG(CASE WHEN result_datetime >= order_datetime
                          THEN TIMESTAMPDIFF(MINUTE, order_datetime, result_datetime) / 60.0 END), 2) AS avg_lab_tat_hours
    FROM stg_lab_order GROUP BY department_id
),
d_rx AS (
    SELECT department_id, COUNT(*) AS total_prescriptions
    FROM stg_prescription GROUP BY department_id
),
d_bill AS (
    SELECT department_id,
           COUNT(*) AS total_bills,
           ROUND(SUM(net_amount), 2) AS total_billed_net
    FROM stg_bill GROUP BY department_id
),
d_pay AS (
    SELECT b.department_id,
           ROUND(SUM(CASE WHEN UPPER(p.status) IN ('COMPLETED', 'SUCCESS', 'SUCCESSFUL') THEN p.amount_paid ELSE 0.00 END), 2) AS collected_amount
    FROM stg_payment p
    INNER JOIN stg_bill b ON b.bill_id = p.bill_id
    GROUP BY b.department_id
),
d_adm AS (
    SELECT department_id,
           COUNT(*) AS total_admissions,
           SUM(CASE WHEN discharge_datetime IS NOT NULL THEN 1 ELSE 0 END) AS total_discharges,
           SUM(CASE WHEN UPPER(status) = 'ADMITTED' THEN 1 ELSE 0 END) AS active_inpatients,
           ROUND(AVG(CASE WHEN discharge_datetime >= admission_datetime
                          THEN TIMESTAMPDIFF(MINUTE, admission_datetime, discharge_datetime) / 1440.0 END), 2) AS avg_los_days
    FROM stg_admission GROUP BY department_id
)
SELECT
    d.department_id,
    d.department_name,
    d.building_block,
    d.head_of_department,
    d.bed_capacity,
    COALESCE(da.total_appointments, 0) AS total_appointments,
    COALESCE(da.completed_appointments, 0) AS completed_appointments,
    COALESCE(da.cancelled_appointments, 0) AS cancelled_appointments,
    COALESCE(da.no_show_appointments, 0) AS no_show_appointments,
    ROUND(100.0 * COALESCE(da.completed_appointments, 0) / NULLIF(COALESCE(da.total_appointments, 0), 0), 2) AS appointment_completion_pct,
    ROUND(100.0 * COALESCE(da.no_show_appointments, 0) / NULLIF(COALESCE(da.total_appointments, 0), 0), 2) AS no_show_rate_pct,
    COALESCE(dv.total_visits, 0) AS total_visits,
    COALESCE(dv.unique_patients, 0) AS unique_patients,
    COALESCE(dv.visits_from_completed_appts, 0) AS visits_from_completed_appts,
    dv.avg_wait_minutes,
    dv.avg_consultation_minutes,
    COALESCE(dl.total_lab_orders, 0) AS total_lab_orders,
    dl.avg_lab_tat_hours,
    COALESCE(dr.total_prescriptions, 0) AS total_prescriptions,
    COALESCE(db.total_bills, 0) AS total_bills,
    COALESCE(db.total_billed_net, 0.00) AS total_billed_net,
    COALESCE(dp.collected_amount, 0.00) AS collected_amount,
    COALESCE(dadm.total_admissions, 0) AS total_admissions,
    COALESCE(dadm.total_discharges, 0) AS total_discharges,
    COALESCE(dadm.active_inpatients, 0) AS active_inpatients,
    dadm.avg_los_days
FROM stg_department d
LEFT JOIN d_apt da   ON da.department_id = d.department_id
LEFT JOIN d_vis dv   ON dv.department_id = d.department_id
LEFT JOIN d_lab dl   ON dl.department_id = d.department_id
LEFT JOIN d_rx dr    ON dr.department_id = d.department_id
LEFT JOIN d_bill db  ON db.department_id = d.department_id
LEFT JOIN d_pay dp   ON dp.department_id = d.department_id
LEFT JOIN d_adm dadm ON dadm.department_id = d.department_id
ORDER BY total_visits DESC;

-- 2. Department-Wise Daily Hospital Metrics
WITH dept_dates AS (
    SELECT DATE(appointment_datetime) AS metric_date, department_id FROM stg_appointment WHERE appointment_datetime IS NOT NULL
    UNION
    SELECT DATE(visit_datetime), department_id FROM stg_visit WHERE visit_datetime IS NOT NULL
    UNION
    SELECT DATE(order_datetime), department_id FROM stg_lab_order WHERE order_datetime IS NOT NULL
    UNION
    SELECT bill_date, department_id FROM stg_bill WHERE bill_date IS NOT NULL
    UNION
    SELECT DATE(admission_datetime), department_id FROM stg_admission WHERE admission_datetime IS NOT NULL
    UNION
    SELECT DATE(discharge_datetime), department_id FROM stg_admission WHERE discharge_datetime IS NOT NULL
),
dd_apt AS (
    SELECT DATE(appointment_datetime) AS metric_date, department_id,
           COUNT(*) AS appointments,
           SUM(CASE WHEN UPPER(status) = 'COMPLETED' THEN 1 ELSE 0 END) AS completed_appointments
    FROM stg_appointment GROUP BY DATE(appointment_datetime), department_id
),
dd_vis AS (
    SELECT DATE(v.visit_datetime) AS metric_date, v.department_id,
           COUNT(*) AS visits,
           ROUND(AVG(CASE WHEN a.appointment_datetime IS NOT NULL AND v.visit_datetime >= a.appointment_datetime
                          THEN TIMESTAMPDIFF(MINUTE, a.appointment_datetime, v.visit_datetime) END), 2) AS avg_wait_minutes,
           ROUND(AVG(CASE WHEN v.consultation_minutes > 0 THEN v.consultation_minutes END), 2) AS avg_consultation_minutes
    FROM stg_visit v
    LEFT JOIN stg_appointment a ON a.appointment_id = v.appointment_id
    GROUP BY DATE(v.visit_datetime), v.department_id
),
dd_lab AS (
    SELECT DATE(order_datetime) AS metric_date, department_id, COUNT(*) AS lab_orders
    FROM stg_lab_order GROUP BY DATE(order_datetime), department_id
),
dd_adm AS (
    SELECT DATE(admission_datetime) AS metric_date, department_id, COUNT(*) AS admissions
    FROM stg_admission WHERE admission_datetime IS NOT NULL GROUP BY DATE(admission_datetime), department_id
),
dd_dis AS (
    SELECT DATE(discharge_datetime) AS metric_date, department_id, COUNT(*) AS discharges
    FROM stg_admission WHERE discharge_datetime IS NOT NULL GROUP BY DATE(discharge_datetime), department_id
),
dd_bill AS (
    SELECT bill_date AS metric_date, department_id, ROUND(SUM(net_amount), 2) AS billed_net_amount
    FROM stg_bill GROUP BY bill_date, department_id
)
SELECT
    dd.metric_date,
    dd.department_id,
    COALESCE(d.department_name, dd.department_id) AS department_name,
    COALESCE(da.appointments, 0) AS appointments,
    COALESCE(da.completed_appointments, 0) AS completed_appointments,
    COALESCE(dv.visits, 0) AS visits,
    dv.avg_wait_minutes,
    dv.avg_consultation_minutes,
    COALESCE(dl.lab_orders, 0) AS lab_orders,
    COALESCE(dadm.admissions, 0) AS admissions,
    COALESCE(ddis.discharges, 0) AS discharges,
    COALESCE(db.billed_net_amount, 0.00) AS billed_net_amount
FROM dept_dates dd
LEFT JOIN stg_department d ON d.department_id = dd.department_id
LEFT JOIN dd_apt da        ON da.metric_date = dd.metric_date AND da.department_id = dd.department_id
LEFT JOIN dd_vis dv        ON dv.metric_date = dd.metric_date AND dv.department_id = dd.department_id
LEFT JOIN dd_lab dl        ON dl.metric_date = dd.metric_date AND dl.department_id = dd.department_id
LEFT JOIN dd_adm dadm      ON dadm.metric_date = dd.metric_date AND dadm.department_id = dd.department_id
LEFT JOIN dd_dis ddis      ON ddis.metric_date = dd.metric_date AND ddis.department_id = dd.department_id
LEFT JOIN dd_bill db       ON db.metric_date = dd.metric_date AND db.department_id = dd.department_id
ORDER BY dd.metric_date, dd.department_id;
