-- ============================================================================
-- Member 4 - Mission F: Laboratory Analytics & Turnaround Time (TAT)
-- Database: healthcare_dwh (MySQL 8.0+)
-- ============================================================================

USE healthcare_dwh;

-- 1. Overall Laboratory Order Summary
SELECT
    COUNT(*) AS total_lab_orders,
    SUM(CASE WHEN UPPER(status) = 'COMPLETED' THEN 1 ELSE 0 END) AS completed_orders,
    SUM(CASE WHEN UPPER(status) = 'ORDERED' THEN 1 ELSE 0 END) AS ordered_pending,
    SUM(CASE WHEN UPPER(status) = 'IN-PROGRESS' THEN 1 ELSE 0 END) AS in_progress_pending,
    SUM(CASE WHEN UPPER(status) = 'CANCELLED' THEN 1 ELSE 0 END) AS cancelled_orders,
    ROUND(100.0 * SUM(CASE WHEN UPPER(status) = 'COMPLETED' THEN 1 ELSE 0 END) / NULLIF(COUNT(*), 0), 2) AS completion_rate_pct,
    SUM(CASE WHEN result_datetime IS NOT NULL AND order_datetime IS NOT NULL AND result_datetime < order_datetime THEN 1 ELSE 0 END) AS excluded_negative_tat_count,
    ROUND(AVG(CASE WHEN result_datetime IS NOT NULL AND order_datetime IS NOT NULL AND result_datetime >= order_datetime
                   THEN TIMESTAMPDIFF(MINUTE, order_datetime, result_datetime) / 60.0 END), 2) AS avg_tat_hours
FROM stg_lab_order;

-- 2. Turnaround Time by Test Name & Category
SELECT
    test_name,
    test_category,
    COUNT(*) AS total_orders,
    SUM(CASE WHEN UPPER(status) = 'COMPLETED' THEN 1 ELSE 0 END) AS completed_orders,
    ROUND(AVG(CASE WHEN result_datetime >= order_datetime
                   THEN TIMESTAMPDIFF(MINUTE, order_datetime, result_datetime) / 60.0 END), 2) AS avg_tat_hours,
    ROUND(MIN(CASE WHEN result_datetime >= order_datetime
                   THEN TIMESTAMPDIFF(MINUTE, order_datetime, result_datetime) / 60.0 END), 2) AS min_tat_hours,
    ROUND(MAX(CASE WHEN result_datetime >= order_datetime
                   THEN TIMESTAMPDIFF(MINUTE, order_datetime, result_datetime) / 60.0 END), 2) AS max_tat_hours
FROM stg_lab_order
GROUP BY test_name, test_category
ORDER BY avg_tat_hours DESC, total_orders DESC;

-- 3. Department-Wise Laboratory Workload & TAT
SELECT
    l.department_id,
    COALESCE(d.department_name, 'Unknown') AS department_name,
    COUNT(*) AS total_orders,
    SUM(CASE WHEN UPPER(l.status) = 'COMPLETED' THEN 1 ELSE 0 END) AS completed_orders,
    SUM(CASE WHEN UPPER(l.status) IN ('ORDERED', 'IN-PROGRESS') THEN 1 ELSE 0 END) AS pending_orders,
    SUM(CASE WHEN UPPER(l.status) = 'CANCELLED' THEN 1 ELSE 0 END) AS cancelled_orders,
    ROUND(AVG(CASE WHEN l.result_datetime >= l.order_datetime
                   THEN TIMESTAMPDIFF(MINUTE, l.order_datetime, l.result_datetime) / 60.0 END), 2) AS avg_tat_hours,
    SUM(CASE WHEN l.result_datetime >= l.order_datetime
              AND TIMESTAMPDIFF(MINUTE, l.order_datetime, l.result_datetime) / 60.0 > 24.0 THEN 1 ELSE 0 END) AS delayed_completed_over_24h
FROM stg_lab_order l
LEFT JOIN stg_department d ON d.department_id = l.department_id
GROUP BY l.department_id, COALESCE(d.department_name, 'Unknown')
ORDER BY total_orders DESC;

-- 4. Delayed Completed Lab Orders (SLA > 24 Hours)
SELECT
    l.lab_order_id,
    l.visit_id,
    COALESCE(l.canonical_patient_id, l.patient_id) AS canonical_patient_id,
    COALESCE(d.department_name, l.department_id) AS department_name,
    l.test_name,
    l.test_category,
    l.order_datetime,
    l.result_datetime,
    ROUND(TIMESTAMPDIFF(MINUTE, l.order_datetime, l.result_datetime) / 60.0, 2) AS tat_hours,
    l.status
FROM stg_lab_order l
LEFT JOIN stg_department d ON d.department_id = l.department_id
WHERE l.result_datetime IS NOT NULL
  AND l.order_datetime IS NOT NULL
  AND l.result_datetime >= l.order_datetime
  AND TIMESTAMPDIFF(MINUTE, l.order_datetime, l.result_datetime) / 60.0 > 24.0
ORDER BY tat_hours DESC;

-- 5. Pending Laboratory Orders Aged > 24 Hours (relative to dataset max snapshot date)
WITH snapshot_ref AS (
    SELECT MAX(COALESCE(result_datetime, order_datetime)) AS ref_dt FROM stg_lab_order
)
SELECT
    l.lab_order_id,
    l.visit_id,
    COALESCE(l.canonical_patient_id, l.patient_id) AS canonical_patient_id,
    COALESCE(d.department_name, l.department_id) AS department_name,
    l.test_name,
    l.test_category,
    l.order_datetime,
    l.status,
    ROUND(TIMESTAMPDIFF(MINUTE, l.order_datetime, sr.ref_dt) / 60.0, 2) AS hours_pending_at_snapshot
FROM stg_lab_order l
CROSS JOIN snapshot_ref sr
LEFT JOIN stg_department d ON d.department_id = l.department_id
WHERE UPPER(l.status) IN ('ORDERED', 'IN-PROGRESS')
  AND l.result_datetime IS NULL
  AND TIMESTAMPDIFF(MINUTE, l.order_datetime, sr.ref_dt) / 60.0 > 24.0
ORDER BY hours_pending_at_snapshot DESC;

-- 6. Unmatched Laboratory Orders (missing visit or patient link)
SELECT
    l.lab_order_id,
    l.visit_id,
    l.patient_id,
    l.test_name,
    l.order_datetime,
    l.status,
    CASE WHEN v.visit_id IS NULL THEN 'MISSING_VISIT' ELSE 'OK' END AS visit_fk_status,
    CASE WHEN p.patient_id IS NULL THEN 'MISSING_PATIENT' ELSE 'OK' END AS patient_fk_status
FROM stg_lab_order l
LEFT JOIN stg_visit v ON v.visit_id = l.visit_id
LEFT JOIN stg_patient p ON p.patient_id = l.patient_id
WHERE v.visit_id IS NULL OR p.patient_id IS NULL;
