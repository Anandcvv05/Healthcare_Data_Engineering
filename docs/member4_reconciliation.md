# Member 4 – Pharmacy, Billing & Data Quality Reconciliation Report

## 1. Pharmacy Reconciliation Logic (`reports/pharmacy_reconciliation_report.csv`)

### Methodology
1. Pre-aggregate `pharmacy_dispensing` at the `prescription_id` grain so multiple dispensing transactions never multiply prescribed quantities.
2. Exclude `status = 'Cancelled'` dispensing rows from valid dispensed quantities (while counting them in `cancelled_txn_count`).
3. Perform an outer-equivalent reconciliation (LEFT join + orphan capture) to surface `UNMATCHED DISPENSING` rows.
4. Check medication name alignment (`MEDICATION_MISMATCH`) and negative/missing quantities (`INVALID QUANTITY`).

### Classification Rules
- **FULLY DISPENSED:** Valid dispensed quantity = prescribed quantity (> 0)
- **PARTIALLY DISPENSED:** 0 < valid dispensed quantity < prescribed quantity
- **EXCESS DISPENSED:** Valid dispensed quantity > prescribed quantity
- **NOT DISPENSED:** Zero valid dispensed quantity (sub-tagged `NO_DISPENSING_RECORD` vs `CANCELLED_DISPENSING_ONLY`)
- **UNMATCHED DISPENSING:** Dispensing record with no matching `prescription_id`

### Verified Results (230 Prescriptions, 197 Dispensing Rows)

| Metric | Value |
| :--- | ---: |
| Total Prescriptions | 230 |
| Total Prescribed Quantity | 5,878 units |
| Total Valid Dispensed Quantity | 4,437 units |
| **FULLY DISPENSED** | **155** (67.39%) |
| **PARTIALLY DISPENSED** | **30** (13.04%) |
| **EXCESS DISPENSED** | **0** (0.00%) |
| **NOT DISPENSED** | **45** (33 no dispensing row + 12 cancelled 0-qty only) |
| **UNMATCHED DISPENSING** | **0** |
| **INVALID QUANTITY** | **0** |
| Unit Fulfillment Rate | **75.48%** |
| Total Valid Dispensed Value | **₹199,571.50** |

---

## 2. Billing & Payment Reconciliation Logic (`reports/billing_reconciliation_report.csv`)

### Methodology
1. Pre-aggregate `payments` at the `bill_id` grain so multiple payment attempts never inflate `bills.net_amount`.
2. Count **only** successful payment statuses (`COMPLETED`, `SUCCESS`, `SUCCESSFUL` — case-insensitive) toward `successful_payment_amount`.
3. Report `Failed`, `Pending`, and `Refunded` transactions in dedicated columns so they are neither counted as collections nor double-subtracted.
4. Apply `±0.01` rounding tolerance for floating-point balance classification.
5. Capture `UNMATCHED PAYMENT` rows and cross-check operational `bill_status` against actual payment reconciliation.

### Verified Results (240 Bills, 178 Payment Transactions)

| Metric | Value |
| :--- | ---: |
| Total Bills (All / Active / Cancelled) | 240 / 221 / 19 |
| Total Billed Net Amount (All Bills) | **₹923,033.71** |
| Active Billed Net Amount (excl. 19 Cancelled) | **₹855,311.53** |
| Cancelled Billed Net Amount | ₹67,722.18 |
| **Successful Payment Collections (143 Completed txns)** | **₹492,548.72** |
| Outstanding Balance (All Bills) | **₹430,484.99** |
| Outstanding Balance (Active Non-Cancelled) | **₹362,762.81** |
| Failed Payments (16 txns — excluded) | ₹64,568.16 |
| Pending Payments (13 txns — excluded) | ₹36,007.48 |
| Refunded Payments (6 txns — excluded) | ₹23,016.78 |
| **FULLY PAID Bills** | **108** (45.00%) |
| **PARTIALLY PAID Bills** | **35** (14.58%) |
| **UNPAID Bills** | **97** (40.42%) |
| **OVERPAID / UNMATCHED / INVALID** | **0 / 0 / 0** |
| Collection Rate (All / Active) | **53.36% / 57.59%** |
| **Audit Alert: `bill_status` Mismatch** | **35 bills** (marked `Paid`/`Partially Paid` despite Failed/Pending/Refunded attempt) |

---

## 3. Data Quality Scorecard Logic (`reports/data_quality_scorecard.csv`)

### Weighted Formula
- **Completeness (25%):** `(Non-null required field values / Total required field values) × 100`
- **Validity (35%):** `(Accepted valid records / Total evaluated records) × 100`
- **Uniqueness (20%):** `(Unique non-empty primary keys / Total evaluated records) × 100`
- **Referential Integrity (20%):** `(Valid FK references / Total evaluated FK references) × 100`

When a dimension cannot be measured (e.g., `referential_integrity` on root tables `department_master` and `patient_master` which have zero foreign keys), it is stored as `NULL`/`N/A` and weights are **re-normalized** across the remaining measurable dimensions.

### Verified Batch Summary

| Stage | Batch ID | Source Records | Accepted / Loaded | Rejected | Duplicates | Corrected | Avg Quality Score | Status |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| `M1_INGESTION_DQ` | `M1-DQ-20261231-102547` | 1,981 | 1,938 | 43 | 15 | 699 | **98.12** | `SUCCESS` |
| `M3_ETL_LOAD` | `BATCH-20261231-070903-459f16` (FULL) | 1,938 | 1,938 | 0 | N/A | N/A | **100.00** | `SUCCESS` |
| `M3_ETL_LOAD` | `BATCH-20261231-070909-eaea64` (FULL rerun) | 1,938 | 1,938 | 0 | N/A | N/A | **100.00** | `SUCCESS` |
| `M3_ETL_LOAD` | `BATCH-20261231-070913-6dab63` (INCREMENTAL) | 580 | 580 | 0 | N/A | N/A | **100.00** | `SUCCESS` |

*(Duplicate and corrected counts are not separately logged inside `etl_run_control` and are therefore left blank/N/A rather than fabricated as 0.)*
