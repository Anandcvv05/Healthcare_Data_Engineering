# Member 4 – KPI Definitions & Traceability Matrix

Every KPI displayed in the Streamlit dashboard and exported CSV reports is generated dynamically from `src/analytics/kpi_calculations.py` (`KPI_REGISTRY`). Zero metrics are hardcoded.

| KPI ID | KPI Name | Business Meaning | Calculation Formula | Source Tables | SQL Query Reference | Refresh Frequency | Known Limitations |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **KPI-01** | Total Registered Patients | Deduplicated count of unique registered patients using `canonical_patient_id` | `COUNT(DISTINCT COALESCE(canonical_patient_id, patient_id))` | `stg_patient`, `patient_identity_xref.csv` | `08_business_analytics.sql` (QUERY 1) | Per ETL batch | 198 raw `patient_id` rows map to 180 canonical patients (18 merged duplicates). |
| **KPI-02** | Total Appointments | Total appointment bookings across all statuses in filtered scope | `COUNT(DISTINCT appointment_id)` | `stg_appointment` | `02_operational_metrics.sql` (#1), `08_business_analytics.sql` (QUERY 2, 3) | Incremental / per ETL batch | Includes Completed, Scheduled, Cancelled, and No-Show bookings. |
| **KPI-03** | Total Visits (Realized) | Total recorded hospital visits (plus count linked to Completed appointments) | `COUNT(DISTINCT visit_id)` | `stg_visit`, `stg_appointment` | `08_business_analytics.sql` (QUERY 8) | Incremental / per ETL batch | `stg_visit` lacks `visit_status`; Completed Visits references linked appointment status `Completed`. |
| **KPI-04** | Average Patient Waiting Time | Average elapsed minutes between scheduled appointment and hospital visit start (proxy) | `AVG(visit_datetime - appointment_datetime)` in minutes (`>= 0`) | `stg_visit`, `stg_appointment` | `02_operational_metrics.sql` (#2), `08_business_analytics.sql` (QUERY 5) | Incremental / per ETL batch | Separate `checkin_time`/`consultation_start` exist only in unaligned `sql/02_create_tables.sql`. |
| **KPI-05** | Total Billed Revenue (Net) | Sum of net billed amounts across issued hospital bills (also tracks active non-cancelled net) | `SUM(net_amount)` at `bill_id` grain | `stg_bill` | `05_billing_reconciliation.sql` (#2), `08_business_analytics.sql` (QUERY 10, 11) | Per ETL batch | Currency assumed INR (`₹`) from Indian dataset context; no explicit currency column in CSVs. |
| **KPI-06** | Successful Payment Collections | Total collected strictly from successful payment transactions | `SUM(amount_paid) WHERE UPPER(status) IN ('COMPLETED','SUCCESS','SUCCESSFUL')` | `stg_payment` | `05_billing_reconciliation.sql` (#2), `08_business_analytics.sql` (QUERY 10, 11) | Per ETL batch | Excludes `Failed` (`₹64,568.16`), `Pending` (`₹36,007.48`), and `Refunded` (`₹23,016.78`). |
| **KPI-07** | Lab Average Turnaround Time | Mean elapsed hours from laboratory order placement to result completion | `AVG(result_datetime - order_datetime)` in hours (`>= 0`) | `stg_lab_order` | `03_laboratory_analytics.sql` (#1), `08_business_analytics.sql` (QUERY 7) | Per ETL batch | Excludes Ordered, In-Progress, and Cancelled orders without `result_datetime`. |
| **KPI-08** | Average Inpatient Length of Stay | Mean stay duration across discharged and transferred admissions | `AVG(discharge_datetime - admission_datetime)` in days (`>= 0`) | `stg_admission` | `02_operational_metrics.sql` (#4), `08_business_analytics.sql` (QUERY 12) | Per ETL batch | Excludes currently `Admitted` (18) and `Cancelled` (4) rows lacking `discharge_datetime`. |
| **KPI-09** | Pharmacy Dispensing Completion Rate | Share of prescriptions fulfilled completely by valid (non-cancelled) dispensing | `(Fully Dispensed Rx / Total Rx) × 100` | `stg_prescription`, `stg_pharmacy_dispensing` | `04_pharmacy_reconciliation.sql` (#2), `08_business_analytics.sql` (QUERY 9) | Per ETL batch | Also reports Unit Fulfillment Rate (`4,437 / 5,878 = 75.48%`). Cancelled 0-qty rows excluded. |
| **KPI-10** | Overall Data Quality Score | Weighted quality score over measurable dimensions (Completeness 25%, Validity 35%, Uniqueness 20%, RI 20%) | Re-normalized weighted mean across non-null dimensions | `data/raw/*.csv`, `data/clean/*.csv`, `reports/dataset_inspection_summary.csv`, `etl_run_control` | `06_data_quality.sql` (#1, #5, #6) | Per ingestion / ETL batch | Root tables (`department_master`, `patient_master`) lack FKs; RI is marked N/A rather than 100%. |

## Additional Operational & Reconciliation KPIs

- **Appointment Completion Rate:** `Completed / Total × 100` (`189 / 320 = 59.06%`)
- **No-Show Rate:** `No-Show / Total × 100` (`26 / 320 = 8.12%`)
- **Cancellation Rate:** `Cancelled / Total × 100` (`36 / 320 = 11.25%`)
- **Appointment-to-Visit Conversion Rate:** `Appointments with matching visit / Total × 100` (`260 / 320 = 81.25%`)
- **Average Consultation Duration:** Mean `consultation_minutes` where `> 0` (`51.57 min`, range `15–90 min`)
- **Payment Collection Rate (All Bills):** `Successful Collections / Total Net Billed × 100` (`53.36%`)
- **Payment Collection Rate (Active Non-Cancelled):** `Successful Collections / Active Net Billed × 100` (`57.59%`)
- **Patient Journey Completion Rate:** `Complete Journeys / Canonical Patients × 100` (`25 / 180 = 13.89%`)

> **Unavailable vs Zero Policy:** Support departments (`DEPT-007 Pathology & Labs`, `DEPT-008 Pharmacy`) have 0 appointments/visits; their average wait time, consultation duration, and rates are stored as `NULL`/`NaN` (`N/A` in UI), never fabricated zeros.
