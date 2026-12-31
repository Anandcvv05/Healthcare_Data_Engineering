-- ============================================================================
-- Member 4 - Mission G: Pharmacy Dispensing Reconciliation
-- Database: healthcare_dwh (MySQL 8.0+)
--
-- Rules:
--   - Pre-aggregate stg_pharmacy_dispensing by prescription_id BEFORE joining
--     to stg_prescription so multiple dispenses never duplicate prescribed qty.
--   - Exclude Cancelled dispensing transactions (status = 'CANCELLED') from
--     valid dispensed quantity; track cancelled rows separately for auditability.
--   - Use LEFT JOIN + UNION ALL to emulate FULL OUTER JOIN and capture
--     UNMATCHED DISPENSING records in MySQL 8.0+.
-- ============================================================================

USE healthcare_dwh;

-- 1. Prescription-Level Reconciliation Detail (incl. Unmatched Dispensing)
WITH dsp_agg AS (
    SELECT
        prescription_id,
        COUNT(dispense_id) AS dispense_txn_count,
        SUM(CASE WHEN UPPER(status) <> 'CANCELLED' THEN 1 ELSE 0 END) AS valid_txn_count,
        SUM(CASE WHEN UPPER(status) = 'CANCELLED' THEN 1 ELSE 0 END) AS cancelled_txn_count,
        SUM(CASE WHEN UPPER(status) <> 'CANCELLED' AND quantity_dispensed >= 0 THEN quantity_dispensed ELSE 0 END) AS valid_dispensed_qty,
        SUM(CASE WHEN quantity_dispensed < 0 THEN 1 ELSE 0 END) AS invalid_qty_count,
        SUM(CASE WHEN UPPER(status) <> 'CANCELLED' THEN COALESCE(total_cost, 0.00) ELSE 0.00 END) AS valid_dispensed_cost,
        MIN(medication_name) AS dispensed_medication_name,
        MAX(dispensed_datetime) AS last_dispensed_datetime
    FROM stg_pharmacy_dispensing
    GROUP BY prescription_id
)
SELECT
    rx.prescription_id,
    rx.visit_id,
    rx.patient_id,
    COALESCE(rx.canonical_patient_id, rx.patient_id) AS canonical_patient_id,
    rx.department_id,
    COALESCE(dep.department_name, rx.department_id) AS department_name,
    rx.medication_name AS prescribed_medication,
    da.dispensed_medication_name,
    rx.prescribed_date,
    rx.status AS prescription_status,
    rx.quantity_prescribed,
    COALESCE(da.valid_dispensed_qty, 0) AS dispensed_quantity,
    COALESCE(da.valid_dispensed_qty, 0) - rx.quantity_prescribed AS quantity_variance,
    COALESCE(da.dispense_txn_count, 0) AS dispense_txn_count,
    COALESCE(da.cancelled_txn_count, 0) AS cancelled_txn_count,
    COALESCE(da.valid_dispensed_cost, 0.00) AS dispensed_cost,
    CASE
        WHEN rx.quantity_prescribed IS NULL OR rx.quantity_prescribed <= 0 OR COALESCE(da.invalid_qty_count, 0) > 0
            THEN 'INVALID QUANTITY'
        WHEN COALESCE(da.valid_txn_count, 0) = 0 OR COALESCE(da.valid_dispensed_qty, 0) = 0
            THEN 'NOT DISPENSED'
        WHEN da.valid_dispensed_qty = rx.quantity_prescribed
            THEN 'FULLY DISPENSED'
        WHEN da.valid_dispensed_qty < rx.quantity_prescribed
            THEN 'PARTIALLY DISPENSED'
        ELSE 'EXCESS DISPENSED'
    END AS reconciliation_status,
    CASE
        WHEN COALESCE(da.dispense_txn_count, 0) = 0 THEN 'NO_DISPENSING_RECORD'
        WHEN COALESCE(da.valid_txn_count, 0) = 0 AND da.cancelled_txn_count > 0 THEN 'CANCELLED_DISPENSING_ONLY'
        WHEN da.dispensed_medication_name IS NOT NULL AND UPPER(da.dispensed_medication_name) <> UPPER(rx.medication_name)
            THEN 'MEDICATION_NAME_MISMATCH'
        ELSE 'OK'
    END AS reconciliation_note
FROM stg_prescription rx
LEFT JOIN dsp_agg da ON da.prescription_id = rx.prescription_id
LEFT JOIN stg_department dep ON dep.department_id = rx.department_id

UNION ALL

SELECT
    d.prescription_id,
    NULL AS visit_id,
    d.patient_id,
    COALESCE(d.canonical_patient_id, d.patient_id) AS canonical_patient_id,
    NULL AS department_id,
    NULL AS department_name,
    NULL AS prescribed_medication,
    d.medication_name AS dispensed_medication_name,
    NULL AS prescribed_date,
    NULL AS prescription_status,
    0 AS quantity_prescribed,
    COALESCE(d.quantity_dispensed, 0) AS dispensed_quantity,
    COALESCE(d.quantity_dispensed, 0) AS quantity_variance,
    1 AS dispense_txn_count,
    CASE WHEN UPPER(d.status) = 'CANCELLED' THEN 1 ELSE 0 END AS cancelled_txn_count,
    COALESCE(d.total_cost, 0.00) AS dispensed_cost,
    'UNMATCHED DISPENSING' AS reconciliation_status,
    'ORPHAN_DISPENSE_RECORD' AS reconciliation_note
FROM stg_pharmacy_dispensing d
LEFT JOIN stg_prescription rx ON rx.prescription_id = d.prescription_id
WHERE rx.prescription_id IS NULL;

-- 2. Summary KPIs for Pharmacy Reconciliation
WITH dsp_agg AS (
    SELECT
        prescription_id,
        SUM(CASE WHEN UPPER(status) <> 'CANCELLED' THEN 1 ELSE 0 END) AS valid_txn_count,
        SUM(CASE WHEN UPPER(status) <> 'CANCELLED' AND quantity_dispensed >= 0 THEN quantity_dispensed ELSE 0 END) AS valid_dispensed_qty
    FROM stg_pharmacy_dispensing
    GROUP BY prescription_id
),
rx_recon AS (
    SELECT
        rx.prescription_id,
        rx.quantity_prescribed,
        COALESCE(da.valid_dispensed_qty, 0) AS valid_dispensed_qty,
        CASE
            WHEN COALESCE(da.valid_txn_count, 0) = 0 OR COALESCE(da.valid_dispensed_qty, 0) = 0 THEN 'NOT DISPENSED'
            WHEN da.valid_dispensed_qty = rx.quantity_prescribed THEN 'FULLY DISPENSED'
            WHEN da.valid_dispensed_qty < rx.quantity_prescribed THEN 'PARTIALLY DISPENSED'
            ELSE 'EXCESS DISPENSED'
        END AS recon_status
    FROM stg_prescription rx
    LEFT JOIN dsp_agg da ON da.prescription_id = rx.prescription_id
)
SELECT
    COUNT(*) AS total_prescriptions,
    SUM(quantity_prescribed) AS total_prescribed_qty,
    SUM(valid_dispensed_qty) AS total_valid_dispensed_qty,
    SUM(CASE WHEN recon_status = 'FULLY DISPENSED' THEN 1 ELSE 0 END) AS fully_dispensed_count,
    SUM(CASE WHEN recon_status = 'PARTIALLY DISPENSED' THEN 1 ELSE 0 END) AS partially_dispensed_count,
    SUM(CASE WHEN recon_status = 'EXCESS DISPENSED' THEN 1 ELSE 0 END) AS excess_dispensed_count,
    SUM(CASE WHEN recon_status = 'NOT DISPENSED' THEN 1 ELSE 0 END) AS not_dispensed_count,
    (SELECT COUNT(*) FROM stg_pharmacy_dispensing d LEFT JOIN stg_prescription rx ON rx.prescription_id = d.prescription_id WHERE rx.prescription_id IS NULL) AS unmatched_dispensing_count,
    ROUND(100.0 * SUM(CASE WHEN recon_status = 'FULLY DISPENSED' THEN 1 ELSE 0 END) / NULLIF(COUNT(*), 0), 2) AS rx_completion_rate_pct,
    ROUND(100.0 * SUM(valid_dispensed_qty) / NULLIF(SUM(quantity_prescribed), 0), 2) AS qty_fulfillment_rate_pct
FROM rx_recon;
