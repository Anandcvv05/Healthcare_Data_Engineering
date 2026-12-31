# Healthcare Data Engineering

## 1. Project Overview

The Healthcare Data Engineering project aims to build an integrated healthcare data warehouse using Python, PySpark, MySQL and SQL. The project processes healthcare datasets, performs data quality validation, integrates transactional records and generates analytical reports.

The system covers the complete data engineering lifecycle, from data ingestion and cleansing to data warehousing, business intelligence and reconciliation.

## 2. Project Objectives

- Generate and ingest healthcare datasets.
- Identify and resolve data quality issues.
- Separate clean, corrected and rejected records.
- Design and implement a MySQL healthcare data warehouse.
- Integrate healthcare transactional datasets.
- Create dimension and fact tables.
- Perform business intelligence analysis.
- Validate data consistency and relationships.
- Generate reconciliation and analytical reports.

## 3. Technology Stack

| Technology | Purpose |
|---|---|
| Python | Data processing and automation |
| PySpark | Data ingestion and data quality processing |
| Pandas | Dataset processing and validation |
| MySQL | Data warehouse storage |
| SQL | Data integration and analytics |
| MySQL Workbench | Database development |
| VS Code | Development environment |
| Git and GitHub | Version control and collaboration |

## 4. Project Architecture

```text
Healthcare Source Data
          |
          v
Data Ingestion using Python and PySpark
          |
          v
Data Quality Validation
          |
          v
Clean / Corrected / Quarantine Data
          |
          v
MySQL Staging Tables
          |
          v
Dimension and Fact Tables
          |
          v
Healthcare Analytics
          |
          v
Reconciliation and Reports
```

## 5. Team Contributions

### Member 1 – Data Ingestion and Data Quality Engineer

#### Responsibilities

Member 1 is responsible for generating healthcare datasets, developing the data ingestion pipeline and implementing data quality validation.

#### Technical Implementation

- Developed a synthetic healthcare data generation module.
- Created healthcare CSV datasets.
- Implemented a Python and PySpark data ingestion pipeline.
- Defined dataset schemas and validation rules.
- Identified null values and duplicate records.
- Detected invalid values and malformed dates.
- Segregated clean, corrected and rejected records.
- Generated data quality reports.
- Prepared technical documentation and project handover.

#### Key Deliverables

- `generate_synthetic_data.py`
- `ingestion_dq_pipeline.py`
- Raw healthcare datasets.
- Clean healthcare datasets.
- Corrected datasets.
- Quarantine records.
- Data quality reports.
- Data ingestion documentation.
- Handover documentation.

### Member 2 – MySQL Data Warehouse and Integration Engineer

#### Responsibilities

Member 2 is responsible for designing the healthcare data warehouse, integrating datasets, developing SQL analytics and implementing reconciliation reports.

#### Technical Implementation

- Created the MySQL database `healthcare_dwh`.
- Designed staging, dimension and fact tables.
- Implemented primary and foreign key relationships.
- Developed staging data loading using Python and MySQL.
- Designed a healthcare star schema.
- Developed duplicate-safe dimension and fact loading scripts.
- Implemented healthcare analytical SQL queries.
- Developed source-to-target reconciliation queries.
- Created a Python-based CSV report exporter.
- Prepared a data dictionary and star schema diagram.

#### Key Deliverables

- `01_create_database.sql`
- `02_create_tables.sql`
- `03_create_staging_tables.sql`
- `04_integration_validation.sql`
- `05_load_dimensions.sql`
- `06_load_fact_tables.sql`
- `07_analytical_queries.sql`
- `08_reconciliation.sql`
- `load_staging.py`
- `export_reports.py`
- `data_dictionary.md`
- `star_schema.png`

## 6. Healthcare Datasets

The project includes the following ten datasets:

| No. | Dataset |
|---:|---|
| 1 | Patient Master |
| 2 | Department Master |
| 3 | Appointments |
| 4 | Visits |
| 5 | Admissions and Discharge |
| 6 | Bills |
| 7 | Payments |
| 8 | Laboratory Orders |
| 9 | Prescriptions |
| 10 | Pharmacy Dispensing |

## 7. Data Warehouse Design

### Dimension Tables

| Table | Description |
|---|---|
| `dim_patient` | Patient information |
| `dim_department` | Hospital department information |
| `dim_doctor` | Doctor information |
| `dim_date` | Calendar attributes for time-based analysis |

### Fact Tables

| Table | Description |
|---|---|
| `fact_visit` | Patient visit transactions |
| `fact_billing` | Billing transactions |
| `fact_payment` | Payment transactions |
| `fact_lab` | Laboratory transactions |
| `fact_pharmacy` | Pharmacy dispensing transactions |

The warehouse uses surrogate keys, business identifiers, primary keys and foreign key relationships to support integrated healthcare analysis.

## 8. Healthcare Analytics

The analytical SQL scripts cover:

1. Daily appointment volume.
2. Appointment-to-visit conversion rate.
3. Average patient waiting time.
4. Average consultation duration.
5. Laboratory turnaround time.
6. Pending laboratory orders.
7. Prescription and dispensing reconciliation.
8. Daily billing and revenue analysis.
9. Bill-to-payment reconciliation.
10. Inpatient admission and length-of-stay analysis.
11. Patient revisit analysis.
12. Department operational scorecard.

## 9. Project Folder Structure

```text
Healthcare_Data_Engineering/
|
|-- data/
|   |-- raw/
|   |-- clean/
|   |-- corrected/
|   |-- mapping/
|   `-- quarantine/
|
|-- docs/
|   |-- data_dictionary.md
|   `-- star_schema.png
|
|-- reports/
|
|-- sql/
|   |-- staging/
|   |-- 01_create_database.sql
|   |-- 02_create_tables.sql
|   |-- 03_create_staging_tables.sql
|   |-- 04_integration_validation.sql
|   |-- 05_load_dimensions.sql
|   |-- 06_load_fact_tables.sql
|   |-- 07_analytical_queries.sql
|   `-- 08_reconciliation.sql
|
|-- src/
|   |-- __init__.py
|   |-- generate_synthetic_data.py
|   |-- ingestion_dq_pipeline.py
|   |-- load_staging.py
|   `-- export_reports.py
|
|-- .gitignore
|-- HANDOVER.md
|-- README.md
`-- requirements.txt
```

## 10. Installation and Setup

### Step 1: Clone the Repository

```bash
git clone https://github.com/Anandcvv05/Healthcare_Data_Engineering.git
cd Healthcare_Data_Engineering
```

### Step 2: Create a Virtual Environment

```bash
python -m venv venv
```

Activate on Windows:

```bash
venv\Scripts\activate
```

### Step 3: Install Dependencies

```bash
pip install -r requirements.txt
```

### Step 4: Configure Environment Variables

Create a `.env` file in the project root:

```env
DB_HOST=localhost
DB_PORT=3306
DB_USER=root
DB_PASSWORD=your_password
DB_NAME=healthcare_dwh
```

### Step 5: Generate Synthetic Data

```bash
python -m src.generate_synthetic_data
```

### Step 6: Run the Data Quality Pipeline

```bash
python -m src.ingestion_dq_pipeline
```

### Step 7: Create the MySQL Database and Tables

Execute the database and table creation scripts using MySQL Workbench.

### Step 8: Load Staging Data

```bash
python -m src.load_staging
```

### Step 9: Load Dimensions and Facts

Execute:

```text
05_load_dimensions.sql
06_load_fact_tables.sql
```

### Step 10: Run Analytics and Reconciliation

Execute:

```text
07_analytical_queries.sql
08_reconciliation.sql
```

### Step 11: Export Reports

```bash
python -m src.export_reports
```

## 11. Data Quality and Reconciliation

The project implements validation checks for:

- Null and missing values.
- Duplicate business identifiers.
- Invalid numeric values.
- Invalid date formats.
- Missing foreign key relationships.
- Source-to-target record counts.
- Prescription and dispensing consistency.
- Billing and payment consistency.
- Invalid consultation and admission timestamps.

These checks help identify data inconsistencies before final analytical reporting.

## 12. Project Status

### Member 1 – Data Ingestion and Quality

| Task | Status |
|---|---|
| Synthetic data generation | Completed |
| Data ingestion pipeline | Completed |
| Data quality validation | Completed |
| Data segregation | Completed |
| Documentation and handover | Completed |

### Member 2 – Data Warehouse and Integration

| Task | Status |
|---|---|
| Database creation | Completed |
| Staging table creation | Completed |
| Dimension table creation | Completed |
| Fact table creation | Completed |
| Patient staging load | Completed |
| Patient and date dimension loading | Completed |
| Remaining staging data loading | Pending |
| Remaining dimension and fact loading | Pending |
| Analytical SQL development | Prepared |
| Reconciliation SQL development | Prepared |
| Data dictionary and schema diagram | Prepared |
| Report exporter development | Prepared |
| End-to-end integration validation | Pending |

## 13. Expected Business Benefits

- Centralized healthcare data management.
- Improved data quality and consistency.
- Faster healthcare reporting.
- Better visibility into patient operations.
- Improved billing and payment reconciliation.
- Identification of pending laboratory and pharmacy transactions.
- Department-level performance monitoring.

## 14. Security and Privacy

- Use synthetic or anonymized healthcare data.
- Never upload database credentials to GitHub.
- Store sensitive configuration in `.env`.
- Exclude sensitive datasets and local environments using `.gitignore`.

## 15. Future Enhancements

- Complete end-to-end warehouse integration.
- Automate scheduled ETL execution.
- Implement incremental data loading.
- Introduce historical dimension tracking.
- Develop Power BI healthcare dashboards.
- Deploy the data warehouse on a cloud platform.
- Implement automated data quality monitoring.

---

## 16. Member 4 – Patient Journey, Analytics & Dashboard (Missions E, F, G & H)

Member 4 extends the repository with a modular analytics layer, 8 MySQL 8.0+ SQL analytics scripts (18 business queries), 6 exported analytical CSV reports, an 8-page interactive Streamlit + Plotly dashboard, automated pytest coverage, real dashboard screenshots, and complete KPI-to-SQL traceability documentation.

### Key Deliverables

| Category | Path |
| :--- | :--- |
| Analytics Modules | `src/analytics/` (`database.py`, `patient_journey.py`, `operational_metrics.py`, `laboratory_analytics.py`, `pharmacy_reconciliation.py`, `billing_reconciliation.py`, `data_quality.py`, `department_analytics.py`, `kpi_calculations.py`) |
| SQL Analytics (18 Queries) | `sql/analytics/01_patient_journey.sql` – `08_business_analytics.sql` |
| Streamlit Dashboard (8 Pages) | `dashboard/app.py`, `dashboard/components/`, `dashboard/pages/1..7_*.py` |
| Exported CSV Reports | `reports/patient_journey_report.csv`, `pharmacy_reconciliation_report.csv`, `billing_reconciliation_report.csv`, `data_quality_scorecard.csv`, `department_metrics.csv`, `department_scorecard.csv` |
| Automated Tests | `tests/test_patient_journey.py`, `test_operational_metrics.py`, `test_reconciliation.py`, `test_data_quality.py`, `test_kpis.py` |
| Documentation | `docs/member4_architecture.md`, `member4_sql_queries.md`, `member4_kpi_definitions.md`, `member4_reconciliation.md`, `member4_dashboard_guide.md`, `member4_handover.md` |
| Screenshots | `screenshots/01_executive_overview.png` – `08_department_performance.png` |

### Execution Commands (Member 4)

```bash
# Install dependencies (includes plotly and streamlit)
pip install -r requirements.txt

# Generate all Member 4 CSV reports (uses live MySQL when .env is configured; falls back cleanly to data/clean/)
python -m src.analytics.patient_journey

# Launch interactive 8-page Streamlit dashboard
streamlit run dashboard/app.py

# Run full automated test suite (use python -m pytest on Windows)
python -m pytest tests/ -v
```

> **Note on Database Mode:** Copy `.env.example` to `.env` with `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, and `DB_NAME=healthcare_dwh` for live MySQL connectivity. Without `.env`, the analytics layer and dashboard transparently load the repository's actual `data/clean/*.csv`, `data/raw/*.csv`, `data/quarantine/*.csv`, and `reports/etl/` summaries.

---

**Healthcare Data Engineering Project**

Developed collaboratively as part of a team-based data engineering initiative.
