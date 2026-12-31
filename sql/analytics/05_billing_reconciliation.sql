-- ============================================================================
-- Member 4 - Mission G: Billing and Payment Reconciliation
-- Database: healthcare_dwh (MySQL 8.0+)
--
-- Rules:
--   - Pre-aggregate stg_payment by bill_id BEFORE joining to stg_bill so
--     multiple payment attempts never inflate billed amounts.
--   - Include ONLY successful payment statuses ('COMPLETED','SUCCESS','SUCCESSFUL')
--     in collected_amount; Failed, Pending, and Refunded amounts are reported
--     separately and NOT double-subtracted.
--   - Use rounding tolerance of 0.01 for floating-point balance comparisons.
--   - Capture UNMATCHED PAYMENTS using LEFT JOIN + UNION ALL.
-- ============================================================================

USE healthcare_dwh;

-- 1. Bill-Level Reconciliation Detail (incl. Unmatched Payments)
WITH pay_agg AS (
    SELECT
        bill_id,
        COUNT(payment_id) AS payment_txn_count,
        SUM(CASE WHEN UPPER(status) IN ('COMPLETED', 'SUCCESS', 'SUCCESSFUL') THEN 1 ELSE 0 END) AS successful_txn_count,
        SUM(CASE WHEN UPPER(status) = 'FAILED' THEN 1 ELSE 0 END) AS failed_txn_count,
        SUM(CASE WHEN UPPER(status) = 'PENDING' THEN 1 ELSE 0 END) AS pending_txn_count,
        SUM(CASE WHEN UPPER(status) = 'REFUNDED' THEN 1 ELSE 0 END) AS refunded_txn_count,
        SUM(CASE WHEN UPPER(status) IN ('COMPLETED', 'SUCCESS', 'SUCCESSFUL') AND amount_paid > 0
                 THEN amount_paid ELSE 0.00 END) AS successful_payment_amount,
        SUM(CASE WHEN UPPER(status) = 'FAILED' AND amount_paid > 0
                 THEN amount_paid ELSE 0.00 END) AS failed_payment_amount,
        SUM(CASE WHEN UPPER(status) = 'PENDING' AND amount_paid > 0
                 THEN amount_paid ELSE 0.00 END) AS pending_payment_amount,
        SUM(CASE WHEN UPPER(status) = 'REFUNDED' AND amount_paid > 0
                 THEN amount_paid ELSE 0.00 END) AS refunded_payment_amount,
        SUM(CASE WHEN amount_paid IS NULL OR amount_paid < 0 THEN 1 ELSE 0 END) AS invalid_payment_amount_count,
        MAX(CASE WHEN UPPER(status) IN ('COMPLETED', 'SUCCESS', 'SUCCESSFUL') THEN payment_datetime END) AS last_successful_payment_dt
    FROM stg_payment
    GROUP BY bill_id
)
SELECT
    b.bill_id,
    b.visit_id,
    b.patient_id,
    COALESCE(b.canonical_patient_id, b.patient_id) AS canonical_patient_id,
    b.department_id,
    COALESCE(dep.department_name, b.department_id) AS department_name,
    b.bill_date,
    b.status AS bill_status,
    b.total_amount AS gross_billed_amount,
    b.discount_amount,
    b.net_amount AS billed_amount,
    ROUND(COALESCE(pa.successful_payment_amount, 0.00), 2) AS successful_payment_amount,
    ROUND(COALESCE(pa.failed_payment_amount, 0.00), 2) AS failed_payment_amount,
    ROUND(COALESCE(pa.pending_payment_amount, 0.00), 2) AS pending_payment_amount,
    ROUND(COALESCE(pa.refunded_payment_amount, 0.00), 2) AS refunded_payment_amount,
    ROUND(COALESCE(b.net_amount, 0.00) - COALESCE(pa.successful_payment_amount, 0.00), 2) AS outstanding_amount,
    COALESCE(pa.payment_txn_count, 0) AS payment_txn_count,
    COALESCE(pa.failed_txn_count, 0) AS failed_txn_count,
    CASE
        WHEN b.net_amount IS NULL OR b.net_amount < 0 OR COALESCE(pa.invalid_payment_amount_count, 0) > 0
            THEN 'INVALID AMOUNT'
        WHEN COALESCE(pa.successful_payment_amount, 0.00) <= 0.00
            THEN 'UNPAID'
        WHEN ABS(b.net_amount - pa.successful_payment_amount) <= 0.01
            THEN 'FULLY PAID'
        WHEN pa.successful_payment_amount < b.net_amount - 0.01
            THEN 'PARTIALLY PAID'
        ELSE 'OVERPAID'
    END AS reconciliation_status,
    CASE
        WHEN UPPER(b.status) = 'CANCELLED' AND COALESCE(pa.successful_payment_amount, 0.00) = 0 THEN 'CANCELLED_BILL_NO_PAYMENT'
        WHEN COALESCE(pa.payment_txn_count, 0) = 0 THEN 'NO_PAYMENT_RECORD'
        WHEN COALESCE(pa.successful_txn_count, 0) = 0 AND pa.failed_txn_count > 0 THEN 'FAILED_PAYMENT_ONLY'
        WHEN COALESCE(pa.successful_txn_count, 0) = 0 AND pa.pending_txn_count > 0 THEN 'PENDING_PAYMENT_ONLY'
        WHEN COALESCE(pa.successful_txn_count, 0) = 0 AND pa.refunded_txn_count > 0 THEN 'REFUNDED_PAYMENT_ONLY'
        WHEN UPPER(b.status) = 'PAID' AND ABS(b.net_amount - COALESCE(pa.successful_payment_amount, 0.00)) > 0.01
            THEN 'BILL_STATUS_MISMATCH_MARKED_PAID'
        ELSE 'OK'
    END AS reconciliation_note
FROM stg_bill b
LEFT JOIN pay_agg pa ON pa.bill_id = b.bill_id
LEFT JOIN stg_department dep ON dep.department_id = b.department_id

UNION ALL

SELECT
    p.bill_id,
    NULL AS visit_id,
    p.patient_id,
    COALESCE(p.canonical_patient_id, p.patient_id) AS canonical_patient_id,
    NULL AS department_id,
    NULL AS department_name,
    NULL AS bill_date,
    NULL AS bill_status,
    0.00 AS gross_billed_amount,
    0.00 AS discount_amount,
    0.00 AS billed_amount,
    ROUND(CASE WHEN UPPER(p.status) IN ('COMPLETED', 'SUCCESS', 'SUCCESSFUL') THEN COALESCE(p.amount_paid, 0.00) ELSE 0.00 END, 2) AS successful_payment_amount,
    ROUND(CASE WHEN UPPER(p.status) = 'FAILED' THEN COALESCE(p.amount_paid, 0.00) ELSE 0.00 END, 2) AS failed_payment_amount,
    ROUND(CASE WHEN UPPER(p.status) = 'PENDING' THEN COALESCE(p.amount_paid, 0.00) ELSE 0.00 END, 2) AS pending_payment_amount,
    ROUND(CASE WHEN UPPER(p.status) = 'REFUNDED' THEN COALESCE(p.amount_paid, 0.00) ELSE 0.00 END, 2) AS refunded_payment_amount,
    ROUND(-1 * CASE WHEN UPPER(p.status) IN ('COMPLETED', 'SUCCESS', 'SUCCESSFUL') THEN COALESCE(p.amount_paid, 0.00) ELSE 0.00 END, 2) AS outstanding_amount,
    1 AS payment_txn_count,
    CASE WHEN UPPER(p.status) = 'FAILED' THEN 1 ELSE 0 END AS failed_txn_count,
    'UNMATCHED PAYMENT' AS reconciliation_status,
    'ORPHAN_PAYMENT_RECORD' AS reconciliation_note
FROM stg_payment p
LEFT JOIN stg_bill b ON b.bill_id = p.bill_id
WHERE b.bill_id IS NULL;

-- 2. Summary Billing & Collection KPIs
WITH pay_agg AS (
    SELECT
        bill_id,
        SUM(CASE WHEN UPPER(status) IN ('COMPLETED', 'SUCCESS', 'SUCCESSFUL') THEN amount_paid ELSE 0.00 END) AS paid_ok
    FROM stg_payment
    GROUP BY bill_id
),
recon AS (
    SELECT
        b.bill_id,
        b.status AS bill_status,
        b.net_amount,
        COALESCE(pa.paid_ok, 0.00) AS paid_ok,
        CASE
            WHEN COALESCE(pa.paid_ok, 0.00) <= 0.00 THEN 'UNPAID'
            WHEN ABS(b.net_amount - pa.paid_ok) <= 0.01 THEN 'FULLY PAID'
            WHEN pa.paid_ok < b.net_amount - 0.01 THEN 'PARTIALLY PAID'
            ELSE 'OVERPAID'
        END AS recon_status
    FROM stg_bill b
    LEFT JOIN pay_agg pa ON pa.bill_id = b.bill_id
)
SELECT
    COUNT(*) AS total_bills,
    ROUND(SUM(net_amount), 2) AS total_billed_amount,
    ROUND(SUM(CASE WHEN UPPER(bill_status) <> 'CANCELLED' THEN net_amount ELSE 0.00 END), 2) AS active_billed_amount,
    ROUND(SUM(paid_ok), 2) AS total_successful_payments,
    ROUND(SUM(net_amount) - SUM(paid_ok), 2) AS total_outstanding_balance,
    ROUND(SUM(CASE WHEN UPPER(bill_status) <> 'CANCELLED' THEN net_amount ELSE 0.00 END) - SUM(paid_ok), 2) AS active_outstanding_balance,
    SUM(CASE WHEN recon_status = 'FULLY PAID' THEN 1 ELSE 0 END) AS fully_paid_bills,
    SUM(CASE WHEN recon_status = 'PARTIALLY PAID' THEN 1 ELSE 0 END) AS partially_paid_bills,
    SUM(CASE WHEN recon_status = 'UNPAID' THEN 1 ELSE 0 END) AS unpaid_bills,
    SUM(CASE WHEN recon_status = 'OVERPAID' THEN 1 ELSE 0 END) AS overpaid_bills,
    (SELECT COUNT(*) FROM stg_payment WHERE UPPER(status) = 'FAILED') AS failed_payment_txns,
    (SELECT COUNT(*) FROM stg_payment p LEFT JOIN stg_bill b ON b.bill_id = p.bill_id WHERE b.bill_id IS NULL) AS unmatched_payment_txns,
    ROUND(100.0 * SUM(paid_ok) / NULLIF(SUM(net_amount), 0), 2) AS collection_rate_all_bills_pct,
    ROUND(100.0 * SUM(paid_ok) / NULLIF(SUM(CASE WHEN UPPER(bill_status) <> 'CANCELLED' THEN net_amount ELSE 0.00 END), 0), 2) AS collection_rate_active_bills_pct
FROM recon;
