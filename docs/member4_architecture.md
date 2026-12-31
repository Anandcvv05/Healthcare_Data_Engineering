# Member 4 – Analytics & Dashboard Architecture

**Hackathon:** Day 10 – Healthcare Data Engineering Hackathon  
**Project:** Healthcare Operations & Patient Journey Intelligence Platform  
**Role:** Member 4 – Patient Journey, Analytics & Dashboard Engineer  
**Missions Covered:** Missions E, F, G, and H  

---

## 1. High-Level System Architecture

```mermaid
flowchart TD
    subgraph M1["Member 1 (Preserved)"]
        RAW["data/raw/ (10 CSVs, 1,981 rows)"]
        CLN["data/clean/ (10 CSVs, 1,938 rows)"]
        QRN["data/quarantine/ (43 rows)"]
        XREF["data/mapping/patient_identity_xref.csv"]
        DQREP["reports/dataset_inspection_summary.csv\n& data_quality_profiling_report.json"]
    end

    subgraph M2["Member 2 (Preserved)"]
        M2SQL["sql/01..08_*.sql\n(Target Schema & Star Schema Draft)"]
    end

    subgraph M3["Member 3 (Preserved)"]
        ETL["src/etl/* + main_etl.py"]
        STG["MySQL healthcare_dwh\n10 stg_* tables + etl_run_control\netl_watermarks + etl_rejected_records"]
        ETLR["reports/etl/etl_summary_*.json / .csv"]
    end

    subgraph M4["Member 4 (New Implementation)"]
        DB["src/analytics/database.py\n(SQLAlchemy + mysql-connector-python\n+ Offline Clean CSV Fallback)"]
        CORE["src/analytics/\npatient_journey.py | operational_metrics.py\nlaboratory_analytics.py | pharmacy_reconciliation.py\nbilling_reconciliation.py | data_quality.py\ndepartment_analytics.py | kpi_calculations.py"]
        SQLA["sql/analytics/01..08_*.sql\n(Views + 18 Business Queries)"]
        REPS["reports/\npatient_journey_report.csv\npharmacy_reconciliation_report.csv\nbilling_reconciliation_report.csv\ndata_quality_scorecard.csv\ndepartment_metrics.csv\ndepartment_scorecard.csv"]
        UI["dashboard/app.py + 7 pages\n(Streamlit + Plotly)"]
    end

    RAW --> CLN
    CLN --> ETL --> STG
    ETL --> ETLR
    STG --> DB
    CLN -.->|"Transparent Fallback\n(no .env credentials)"| DB
    RAW --> CORE
    QRN --> CORE
    XREF --> CORE
    DQREP --> CORE
    ETLR -.-> DB
    DB --> CORE
    CORE --> REPS
    CORE --> UI
    STG --> SQLA
```

---

## 2. Patient Journey Lifecycle Flow (Mission E)

```mermaid
flowchart LR
    S1["1. Patient Registration\n(180 canonical / 198 raw)"] --> S2["2. Appointment Booking\n(320 appts, 148 patients)"]
    S2 --> S3["3. Hospital Visit\n(260 visits, 136 patients)"]
    S3 --> S4["4. Laboratory Orders\n(220 orders, 89 patients)"]
    S3 --> S5["5. Prescriptions\n(230 Rx, 91 patients)"]
    S5 --> S6["6. Pharmacy Dispensing\n(185 valid / 197 rows)"]
    S3 --> S7["7. Billing\n(240 bills, 128 patients)"]
    S7 --> S8["8. Payment (Completed)\n(143 ok / 178 rows)"]
    S3 --> S9["9. Admission / Discharge\n(85 adm / 63 discharged)"]
```

Every child table is **pre-aggregated at the `canonical_patient_id` grain** (or `prescription_id` / `bill_id` / `department_id` grain) **before** joining, eliminating row fan-out and double-counted monetary amounts.

---

## 3. Repository Additions (Member 4 Only)

```text
Healthcare_Data_Engineering/
├── src/analytics/
│   ├── __init__.py
│   ├── database.py                  # SQLAlchemy + mysql-connector-python + offline fallback
│   ├── patient_journey.py           # Mission E lifecycle + CLI report generator
│   ├── operational_metrics.py       # Mission F appointments, wait, consult, LOS, daily
│   ├── laboratory_analytics.py      # Mission F lab TAT, SLA breaches, backlog, unmatched
│   ├── pharmacy_reconciliation.py   # Mission G Rx vs dispensing reconciliation
│   ├── billing_reconciliation.py    # Mission G bill vs successful payment reconciliation
│   ├── data_quality.py              # Mission G weighted batch & dataset DQ scorecards
│   ├── department_analytics.py      # Mission F/H dept scorecard & daily metrics
│   └── kpi_calculations.py          # Mission H KPI registry, formulas & freshness
├── sql/analytics/
│   ├── 01_patient_journey.sql
│   ├── 02_operational_metrics.sql
│   ├── 03_laboratory_analytics.sql
│   ├── 04_pharmacy_reconciliation.sql
│   ├── 05_billing_reconciliation.sql
│   ├── 06_data_quality.sql
│   ├── 07_department_metrics.sql
│   └── 08_business_analytics.sql    # 18 documented business analytics queries
├── dashboard/
│   ├── app.py                       # Page 1: Executive Overview
│   ├── components/
│   │   ├── __init__.py
│   │   ├── sidebar.py               # Theme, cache, DB status, freshness & global filters
│   │   ├── kpi_cards.py             # KPI card components & formatters
│   │   ├── charts.py                # Reusable Plotly visual builders
│   │   └── tables.py                # DataFrame + CSV export helper
│   └── pages/
│       ├── 1_Patient_Journey.py
│       ├── 2_Hospital_Operations.py
│       ├── 3_Laboratory_Analytics.py
│       ├── 4_Pharmacy_Reconciliation.py
│       ├── 5_Billing_Analytics.py
│       ├── 6_Data_Quality.py
│       └── 7_Department_Performance.py
├── reports/
│   ├── patient_journey_report.csv
│   ├── pharmacy_reconciliation_report.csv
│   ├── billing_reconciliation_report.csv
│   ├── data_quality_scorecard.csv
│   ├── department_metrics.csv
│   └── department_scorecard.csv
├── screenshots/                     # Real captured dashboard screenshots
├── tests/
│   ├── test_patient_journey.py
│   ├── test_operational_metrics.py
│   ├── test_reconciliation.py
│   ├── test_data_quality.py
│   └── test_kpis.py
└── docs/
    ├── member4_architecture.md
    ├── member4_sql_queries.md
    ├── member4_kpi_definitions.md
    ├── member4_reconciliation.md
    ├── member4_dashboard_guide.md
    └── member4_handover.md
```

---

## 4. Schema Inspection & Pending Member 2 Alignments

Inspection of the existing repository confirmed the following schema facts:

1. **Member 3's live `stg_*` tables** (`sql/create_staging_tables.sql`) match **Member 1's clean CSVs** (`data/clean/*.csv`) 1-to-1 and include `canonical_patient_id` on all 9 patient-linked tables. All Member 4 SQL scripts and Python modules target these exact verified tables and columns.
2. **Waiting Time & Consultation Duration columns:** `stg_visit` contains `visit_datetime` and `consultation_minutes`, whereas Member 2's unaligned `sql/02_create_tables.sql` defines `checkin_time`, `consultation_start`, and `consultation_end`.
   - Member 4's Python module automatically detects `checkin_time`/`consultation_start` if ever added, and otherwise computes **Appointment-to-Visit Waiting Time proxy** (`visit_datetime - appointment_datetime`, minutes) and tags `metric_basis = "appointment_to_visit_proxy"`.
3. **Standalone `visit_status`:** Absent from `stg_visit`. Completed-visit metrics clearly distinguish total realized visits (`260`) from visits linked to `Completed` appointments (`157`).
4. **Member 2 Pending Items (unchanged by Member 4):**
   - `sql/03_create_staging_tables.sql` still contains Python code rather than SQL DDL.
   - `sql/05_load_dimensions.sql` seeds `dim_date` for **2026 only**, whereas actual data spans **2023-01-02 through 2025-12-18**.
   - `CREATE TABLE` DDL for star-schema `dim_*`/`fact_*` tables is not yet committed.

---

## 5. Database Configuration & Security

- Credentials are read strictly from environment variables (`DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_NAME`, plus optional `DB_DIALECT` / `DB_SQLITE_PATH`) via `.env` (gitignored; template in `.env.example`).
- Passwords are excluded from `repr`, logs, and UI error messages using `redact_secrets`.
- All dynamic SQL uses parameterized `sqlalchemy.text()` queries.
- No hardcoded credentials or fabricated fallback numbers exist anywhere in Member 4 code.
