# Member 4 – SQL Analytics Queries Reference

All SQL scripts target **MySQL 8.0+** database `healthcare_dwh` using Member 3's verified staging and ETL control schema (`stg_*`, `etl_run_control`, `etl_watermarks`, `etl_rejected_records`) without modifying any Member 2 files.

## Script Inventory

| File | Purpose |
| :--- | :--- |
| `sql/analytics/01_patient_journey.sql` | Creates `vw_patient_journey`, `vw_visit_journey`, and 13-metric patient journey gap audit query |
| `sql/analytics/02_operational_metrics.sql` | Appointment rates, waiting time proxy, consultation duration, inpatient LOS, unified daily metrics |
| `sql/analytics/03_laboratory_analytics.sql` | Lab order status summary, TAT by test & dept, SLA >24h breaches, aged pending backlog, unmatched orders |
| `sql/analytics/04_pharmacy_reconciliation.sql` | Pre-aggregated Rx vs dispensing reconciliation (with `UNION ALL` unmatched rows) & summary KPIs |
| `sql/analytics/05_billing_reconciliation.sql` | Pre-aggregated Bill vs successful-payment reconciliation & mismatch audit |
| `sql/analytics/06_data_quality.sql` | ETL batch/dataset audit, watermarks, rejected records, live staging completeness/uniqueness/RI |
| `sql/analytics/07_department_metrics.sql` | Pre-aggregated 10-department operational scorecard & department × date daily metrics |
| `sql/analytics/08_business_analytics.sql` | **18 documented business analytics queries** (12 required + 6 bonus) |

## Execution Order

```sql
SOURCE sql/analytics/01_patient_journey.sql;
SOURCE sql/analytics/08_business_analytics.sql;
-- Other scripts (02 through 07) execute standalone.
```

## Summary of the 18 Queries in `08_business_analytics.sql`

| # | Query Title | Business Question | Key Tables | Anti-Fan-Out / Safety Measure |
| :---: | :--- | :--- | :--- | :--- |
| 1 | Total Registered Patients | Canonical unique patients vs raw registration rows & duplicates merged | `stg_patient` | `COUNT(DISTINCT COALESCE(canonical_patient_id, patient_id))` |
| 2 | Daily Appointment Volume | Daily booking demand split by status | `stg_appointment` | Filters non-null `appointment_datetime` |
| 3 | Department-Wise Appointment Stats | Workload and unique canonical patient reach per department | `stg_appointment`, `stg_department` | `LEFT JOIN` to preserve all departments |
| 4 | Completion & No-Show Rates | Scheduling efficiency and attendance reliability per department | `stg_appointment`, `stg_department` | `NULLIF(COUNT(*), 0)` |
| 5 | Average Waiting Time by Dept | Average delay (minutes) from appointment to visit start (proxy) | `stg_visit`, `stg_appointment`, `stg_department` | Excludes NULLs & negative intervals |
| 6 | Average Consultation Duration | Mean/min/max consultation minutes by department | `stg_visit`, `stg_department` | Excludes NULLs & `<= 0` |
| 7 | Lab Turnaround Time | Avg TAT (hours) and >24h SLA breaches by dept & test | `stg_lab_order`, `stg_department` | Excludes NULLs & negative TAT |
| 8 | Top Departments by Visits | Rank departments by realized encounters & share % | `stg_visit`, `stg_department` | `NULLIF` denominator |
| 9 | Rx vs Pharmacy Dispensing | Reconcile prescribed vs valid dispensed quantities | `stg_prescription`, `stg_pharmacy_dispensing` | CTE pre-aggregates dispensing per `prescription_id`; excludes `Cancelled` |
| 10 | Bill Payment Classification | Fully paid, partially paid, unpaid, overpaid bills | `stg_bill`, `stg_payment` | CTE pre-aggregates **successful** payments only; 0.01 rounding tolerance |
| 11 | Daily Revenue & Collections | Daily & cumulative net billed vs successful collections | `stg_bill`, `stg_payment` | Unified date spine CTE + window cumulative sum |
| 12 | Inpatient Admissions & LOS | Dept admissions, discharges, active patients, avg LOS (hrs/days) | `stg_admission`, `stg_department` | Excludes still-admitted & negative stays |
| 13 | *(Bonus)* Repeated Visits | Canonical patients with >1 hospital visit & care span | `stg_visit` | Grouped on `canonical_patient_id` |
| 14 | *(Bonus)* Appts w/o Visits | Appointments lacking realized visits (flags `Completed` anomalies) | `stg_appointment`, `stg_visit`, `stg_department` | `LEFT JOIN ... WHERE v.visit_id IS NULL` |
| 15 | *(Bonus)* Unmatched Lab Orders | Lab orders missing visit or patient FK | `stg_lab_order`, `stg_visit`, `stg_patient` | `LEFT JOIN` orphan detection |
| 16 | *(Bonus)* Dept Daily Volume | Department × date visit counts & unique patients | `stg_visit`, `stg_department` | Grouped cleanly at daily dept grain |
| 17 | *(Bonus)* Batch ETL Quality | Batch-level run count, accepted/rejected/failed & validity % | `etl_run_control` | `NULLIF` denominator |
| 18 | *(Bonus)* Journey Completion | Canonical patient count & financials by journey status & stage | `vw_patient_journey` | Pre-aggregated view (no row fan-out) |

## Verification Note

- Member 4's SQL logic for canonical deduplication, successful-payment filtering, and parameterized execution was verified via automated pytest against an isolated SQLite database seeded from the repository's clean CSVs (`tests/test_kpis.py`).
- Live MySQL 8.0 execution of `sql/analytics/*.sql` requires configuring `.env` credentials for `healthcare_dwh` (`.env` is absent in the workspace, so credentials were not guessed).
