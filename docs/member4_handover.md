# Member 4 – Final Handover Report

**Hackathon:** Day 10 – Healthcare Data Engineering Hackathon  
**Project:** Healthcare Operations & Patient Journey Intelligence Platform  
**Role:** Member 4 – Patient Journey, Analytics & Dashboard Engineer  
**Missions Completed:** **Mission E** (Patient Journey), **Mission F** (Operational & Lab Metrics), **Mission G** (Pharmacy, Billing & DQ Reconciliation), **Mission H** (18 SQL Queries, KPI Traceability & Streamlit Dashboard)  
**Repository:** https://github.com/Anandcvv05/Healthcare_Data_Engineering.git  

---

## 1. Files Created and Modified

### Created (Member 4 Only)
- **Analytics Package (`src/analytics/`):** `__init__.py`, `database.py`, `patient_journey.py`, `operational_metrics.py`, `laboratory_analytics.py`, `pharmacy_reconciliation.py`, `billing_reconciliation.py`, `data_quality.py`, `department_analytics.py`, `kpi_calculations.py`
- **SQL Analytics (`sql/analytics/`):** `01_patient_journey.sql`, `02_operational_metrics.sql`, `03_laboratory_analytics.sql`, `04_pharmacy_reconciliation.sql`, `05_billing_reconciliation.sql`, `06_data_quality.sql`, `07_department_metrics.sql`, `08_business_analytics.sql`
- **Streamlit Dashboard (`dashboard/`):** `app.py`, `components/__init__.py`, `components/sidebar.py`, `components/kpi_cards.py`, `components/charts.py`, `components/tables.py`, `pages/1_Patient_Journey.py`, `pages/2_Hospital_Operations.py`, `pages/3_Laboratory_Analytics.py`, `pages/4_Pharmacy_Reconciliation.py`, `pages/5_Billing_Analytics.py`, `pages/6_Data_Quality.py`, `pages/7_Department_Performance.py`
- **Generated CSV Reports (`reports/`):** `patient_journey_report.csv` (180 rows), `pharmacy_reconciliation_report.csv` (230 rows), `billing_reconciliation_report.csv` (240 rows), `data_quality_scorecard.csv` (32 rows), `department_metrics.csv` (557 rows), `department_scorecard.csv` (10 rows)
- **Automated Tests (`tests/`):** `test_patient_journey.py`, `test_operational_metrics.py`, `test_reconciliation.py`, `test_data_quality.py`, `test_kpis.py`
- **Documentation (`docs/`):** `member4_architecture.md`, `member4_sql_queries.md`, `member4_kpi_definitions.md`, `member4_reconciliation.md`, `member4_dashboard_guide.md`, `member4_handover.md`
- **Dashboard Screenshots (`screenshots/`):** `01_executive_overview.png` through `08_department_performance.png`

### Minimally Modified
- `requirements.txt` — appended `plotly>=5.18.0` and `streamlit>=1.32.0` (all existing lines preserved)
- `README.md` — appended Section 16 (Member 4 deliverables & commands; all Member 1/2 sections preserved)

### Preserved Untouched
- All Member 1 datasets, pipelines, mappings, DQ reports, and `HANDOVER.md`
- All Member 2 SQL scripts (`sql/01..08_*.sql`), `src/load_staging.py`, `src/export_reports.py`, `docs/data_dictionary.md`, and `docs/star_schema.*`
- All Member 3 ETL modules, configs, `main_etl.py`, `sql/create_*.sql`, `reports/etl/*` summaries (restored `etl_latest_summary.*` and cleaned up test-run `0905*` artifacts after running Member 3's CLI pytest), tests, and docs
- Git history untouched; no commits or pushes executed

---

## 2. Patient Journey Implementation (Mission E)

Connects all **9 stages** (`Registration → Appointment → Visit → Lab Orders → Prescriptions → Pharmacy Dispensing → Billing → Payment → Admission/Discharge`) with pre-aggregation per grain to prevent join fan-out and double-counted revenue.

- **Unique Canonical Patients:** `180` (from `198` raw `patient_id` records; `18` duplicate identities merged via Member 1's `patient_identity_xref.csv`)
- **Complete Journeys:** `25` (`13.89%`) | **Incomplete Journeys:** `155`
- **Multi-Appointment Patients:** `99` | **Repeat Visit Patients:** `73`
- **Key Gaps & Anomalies Detected:**
  - Canonical patients with no appointments: `32` (`39` raw `patient_id` records)
  - Appointments without visits: `60` (including **`32` marked `Completed` without a visit!**)
  - Visits without appointments: `0`
  - Visits linked to `Cancelled`/`No-Show` appointments: **`47`** (`27` Cancelled + `20` No-Show)
  - Visits without lab orders: `119` | Visits without prescriptions: `112` | Visits without bills: `20`
  - Prescriptions without any dispensing row: `33` (`+12` cancelled 0-qty dispenses = `45` not dispensed)
  - Bills without any payment attempt: `62` (`+35` non-successful attempts = `97` unpaid bills)
  - Unmatched pharmacy dispensing: `0` | Unmatched payments: `0`
- **SQL View:** `vw_patient_journey` & `vw_visit_journey` in `sql/analytics/01_patient_journey.sql`

---

## 3. Operational Analytics (Mission F)

| Metric | Value | Notes |
| :--- | ---: | :--- |
| Total Appointments | 320 | 189 Completed, 69 Scheduled, 36 Cancelled, 26 No-Show |
| Completion / No-Show / Cancellation Rate | 59.06% / 8.12% / 11.25% | Protected via `NULLIF` |
| Appointment-to-Visit Conversion Rate | 81.25% | 260 / 320 appointments |
| Total Visits (Realized) | 260 | 157 linked to Completed appointments |
| Avg Waiting Time (Proxy) | **21.87 min** | `visit_datetime - appointment_datetime` (median 21.0, P90 42.0, range 0–45; 0 negative) |
| Avg Consultation Duration | **51.57 min** | `stg_visit.consultation_minutes` (range 15–90 min; 0 invalid) |
| Total Admissions / Discharged+Xfer / Active | 85 / 63 (58+5) / 18 | 4 Cancelled |
| Avg Inpatient Length of Stay (LOS) | **5.46 days** (131.06 hrs) | Range 1.04–10.50 days; excludes still-admitted/cancelled |
| Department × Date Granular Metrics | 557 rows | Exported to `reports/department_metrics.csv` |

---

## 4. Laboratory Analytics (Mission F)

| Metric | Value |
| :--- | ---: |
| Total Lab Orders | 220 |
| Completed / Ordered / In-Progress / Cancelled | 138 / 35 / 25 / 22 |
| Completion Rate | 62.73% |
| Average Turnaround Time (TAT) | **24.33 hrs** (median 25.0 hrs, P90 42.0 hrs, range 2–48 hrs) |
| Completed Orders Exceeding 24h SLA | **71** |
| Unmatched Lab Orders | **0** |
| Interactive SLA Slider | Adjustable 6–72 hrs on Dashboard Page 4 |

---

## 5. Pharmacy Reconciliation Results (Mission G)

- **Prescriptions:** `230` (`5,878` prescribed units) | **Valid Dispensed:** `4,437` units (`75.48%` unit fulfillment)
- **Fully Dispensed:** `155` (`67.39%` completion rate) | **Partially Dispensed:** `30` (`13.04%`)
- **Excess Dispensed:** `0` | **Unmatched Dispensing:** `0` | **Invalid Quantity:** `0`
- **Not Dispensed:** `45` (`33` with no dispensing row + `12` with `Cancelled` 0-qty dispensing only)
- **Valid Dispensed Value:** `₹199,571.50`
- **Report:** `reports/pharmacy_reconciliation_report.csv`

---

## 6. Billing & Payment Reconciliation Results (Mission G)

- **Total Bills:** `240` (`221` active + `19` cancelled)
- **Total Net Billed (All / Active / Cancelled):** `₹923,033.71` / `₹855,311.53` / `₹67,722.18`
- **Successful Collections (`Completed` only, 143 txns):** **`₹492,548.72`**
- **Outstanding Balance (All / Active):** `₹430,484.99` / `₹362,762.81`
- **Collection Rate (All / Active):** `53.36%` / `57.59%`
- **Excluded Non-Successful Txns:** Failed `₹64,568.16` (16), Pending `₹36,007.48` (13), Refunded `₹23,016.78` (6)
- **Classification:** `108` Fully Paid, `35` Partially Paid, `97` Unpaid, `0` Overpaid, `0` Unmatched
- **Audit Spotlight:** **`35` bills** are operationally marked `Paid`/`Partially Paid` despite non-successful payments (`BILL_STATUS_MISMATCH_*`).
- **Report:** `reports/billing_reconciliation_report.csv`

---

## 7. Data Quality Scorecard Results (Mission G)

Weighted formula: Completeness (`25%`), Validity (`35%`), Uniqueness (`20%`), Referential Integrity (`20%`), dynamically re-normalized when RI is N/A (root tables `department_master`, `patient_master`).

- **Member 1 Profiling Batch (`M1-DQ-20261231-102547`):** `1,981` source → `1,938` accepted (`97.83%`), `43` quarantined, `15` exact duplicates, `699` auto-corrected, **Avg Weighted Score: `98.12`**
- **Member 3 ETL Batches (3 verified runs):**
  - `BATCH-20261231-070903-459f16` (FULL): `1,938` loaded, `0` rejected (`SUCCESS`, score `100.00`)
  - `BATCH-20261231-070909-eaea64` (FULL rerun): `1,938` unchanged (`SUCCESS`, score `100.00`)
  - `BATCH-20261231-070913-6dab63` (INCREMENTAL): `580` unchanged (`SUCCESS`, score `100.00`)
- **Report:** `reports/data_quality_scorecard.csv` (32 rows)

---

## 8. SQL Business Analytics Queries (`sql/analytics/08_business_analytics.sql`)

All **12 required + 6 bonus = 18 queries** implemented with valid MySQL 8.0+ syntax, NULL handling, `NULLIF` division protection, anti-fan-out CTEs, and business explanations. Full reference: `docs/member4_sql_queries.md`.

---

## 9. Dashboard Features & 10. KPI Definitions

- **Title:** `HEALTHCARE OPERATIONS & PATIENT JOURNEY INTELLIGENCE PLATFORM`
- **8 Pages:** Executive Overview (`app.py`) + 7 dedicated pages (`pages/1..7_*.py`)
- **10 Dynamic KPI Cards** (zero hardcoded metrics), global date & department filters, DB status badge, freshness metadata, expandable KPI-to-SQL traceability table, and one-click CSV downloads on every page.
- Full KPI documentation: `docs/member4_kpi_definitions.md`.

---

## 11. Database Integration Status

- Local TCP port `3306` is **OPEN** on the host, confirming MySQL is running locally.
- However, no `.env` file exists in the repository (correctly excluded via `.gitignore`), so Member 4 did **not** guess credentials or connect to the host MySQL database.
- `src/analytics/database.py` implements full SQLAlchemy + `mysql-connector-python` connectivity driven by `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_NAME`, **verified live** against an isolated SQLite staging clone (`test_executive_kpis_and_sqlite_roundtrip` PASSED) and with transparent fallback to the repository's actual clean CSVs & ETL reports.

---

## 12. Test Execution Results

- **Command:** `python -m pytest tests/ -v`
- **Result:** **`42 passed, 1 skipped, 0 failed`** in `39.83s`
  - Member 4 tests (`15` tests across 5 files): **15 passed, 0 failed**
  - Member 3 tests (`28` tests across 7 files): **27 passed, 1 skipped** (`test_live_mysql_connection` skipped because `MYSQL_TEST_ENABLED != 1`)
- **SQL Parity Verification:** Verified Q1, Q4, Q5, Q6, Q7, Q9, Q10, Q12, Q13, Q14, Q15, Q17 against isolated SQLite staging DB — **exact bit-for-bit match** with Python modules.
- **Dashboard Smoke Test (`streamlit.testing.v1.AppTest`):** **8/8 pages passed** with **0 exceptions, 0 errors**.

---

## 13. Dashboard Screenshots (`screenshots/`)

All 8 screenshots were captured directly from the live running Streamlit server via headless Chrome (`1440×1120` / `1440×1220`) and visually verified:

1. `screenshots/01_executive_overview.png` — Executive Overview (10 KPIs, trends, donut, dept visits)
2. `screenshots/02_patient_journey.png` — Patient Journey (9-stage funnel, status donut, gap chart)
3. `screenshots/03_hospital_operations.png` — Hospital Operations (wait/consult bars, stacked mix, LOS histogram)
4. `screenshots/04_laboratory_analytics.png` — Laboratory Analytics (SLA slider, workload, TAT by test)
5. `screenshots/05_pharmacy_reconciliation.png` — Pharmacy Reconciliation (grouped bars, donut, audit table)
6. `screenshots/06_billing_analytics.png` — Billing & Payments (mismatch alert, revenue trend, payment methods)
7. `screenshots/07_data_quality.png` — Data Quality (4-dim heatmap, Top 12 rejection reasons, batch table)
8. `screenshots/08_department_performance.png` — Department Performance (revenue, adm/dis, completion, wait)

---

## 14. Instructions for Running the Solution

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. (Optional) Enable live MySQL mode
copy .env.example .env
# Edit .env with DB_HOST, DB_PORT, DB_USER, DB_PASSWORD, DB_NAME=healthcare_dwh

# 3. Generate all Member 4 CSV reports
python -m src.analytics.patient_journey

# 4. Run automated test suite
python -m pytest tests/ -v

# 5. Launch the interactive Streamlit dashboard
streamlit run dashboard/app.py
```

---

## 15. Known Limitations & Pending Dependencies

1. **No `.env` credentials present:** Live MySQL execution of `sql/analytics/*.sql` and live MySQL dashboard queries remain pending local `.env` configuration.
2. **Member 2 schema alignments pending:**
   - `sql/03_create_staging_tables.sql` still contains Python code instead of SQL DDL (use Member 3's `sql/create_staging_tables.sql`).
   - `stg_visit` lacks separate `checkin_time`, `consultation_start`, `consultation_end`, and `visit_status` columns; waiting time uses `visit_datetime - appointment_datetime` proxy until aligned.
   - `sql/05_load_dimensions.sql` seeds `dim_date` for **2026 only**, whereas actual data spans **2023-01-02 through 2025-12-18**.
   - `CREATE TABLE` DDL for `dim_*` / `fact_*` star-schema tables is not yet committed.
3. **Currency assumption:** No explicit currency column exists in `bills.csv` / `payments.csv`; INR (`₹`) is inferred from Indian cities, Aadhaar IDs, UPI/NetBanking, and fee ranges.
4. **ETL run-control fields:** `duplicate_count` and `corrected_count` are not tracked inside `etl_run_control` and are therefore marked unavailable (`NaN`) on `M3_ETL_LOAD` rows rather than fabricated as 0.
5. **Doctor master attributes:** Doctor names/specializations are not provided in source datasets (only `doctor_id` exists).
6. **Member 3 CLI pytest side effect:** Running `tests/test_pipeline.py::test_cli_full_incremental_all_and_single_dataset` writes temporary SQLite summary files into `reports/etl/`; those artifacts were cleaned up and Member 3's original `etl_latest_summary.*` restored.
