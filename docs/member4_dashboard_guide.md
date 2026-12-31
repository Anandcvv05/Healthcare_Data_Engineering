# Member 4 – Streamlit Dashboard User Guide

## Launch Command

```bash
pip install -r requirements.txt
streamlit run dashboard/app.py
```

By default, Streamlit serves the dashboard at `http://localhost:8501`.

## Data Source Modes

1. **Live MySQL Mode (Production):**
   Copy `.env.example` to `.env` and fill in `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, and `DB_NAME=healthcare_dwh`. The sidebar displays a green `LIVE DB CONNECTED` badge and reads directly from `stg_*`, `etl_run_control`, `etl_watermarks`, and `etl_rejected_records`.
2. **Offline Clean CSV Mode (Automatic Fallback):**
   When `.env` is absent or MySQL is unreachable, the sidebar displays an amber `OFFLINE CLEAN CSV MODE` badge alongside the sanitized fallback reason, and loads the team's actual `data/clean/*.csv`, `data/raw/*.csv`, `data/quarantine/*.csv`, and `reports/etl/etl_summary_*.json` files. Zero fabricated data is used.

## Global Controls (Sidebar)

- **Activity Date Range:** Filters all operational, lab, pharmacy, billing, payment, and admission metrics across every page.
- **Departments Multi-Select:** Filters clinical & financial views to selected departments (linked downstream to pharmacy dispensing and payments via prescription/bill keys).
- **Data Freshness Panel:** Shows latest ETL batch ID, load status, last execution timestamp, and dataset date window.
- **Refresh Data Cache:** Clears the 5-minute Streamlit cache to pull fresh warehouse data.

## Dashboard Pages (8 Total)

| Page | File | Key Visuals & Controls |
| :--- | :--- | :--- |
| **1. Executive Overview** | `dashboard/app.py` | 10 KPI cards, monthly volume trend, appointment status donut, dept visits bar, revenue vs collections, freshness strip, expandable KPI-to-SQL registry |
| **2. Patient Journey** | `dashboard/pages/1_Patient_Journey.py` | 9-stage canonical funnel, journey status donut, gap counts bar, 5 drill-down tabs (appts w/o visits, visits w/o appts, status anomalies, no-appt patients, repeat visitors), searchable explorer + CSV download |
| **3. Hospital Operations** | `dashboard/pages/2_Hospital_Operations.py` | Completion/no-show rates, wait time proxy & consultation duration by dept, stacked appointment status mix, LOS histogram, visit-type bar, daily metrics table |
| **4. Laboratory Analytics** | `dashboard/pages/3_Laboratory_Analytics.py` | Interactive SLA threshold slider (6–72h), dept workload, status donut, TAT by test with SLA line, delayed completed & snapshot-aged pending tabs, unmatched orders audit |
| **5. Pharmacy Reconciliation** | `dashboard/pages/4_Pharmacy_Reconciliation.py` | Prescribed vs valid dispensed qty, completion & unit fulfillment rates, top-medications grouped bar, status donut, status/search filters, CSV export |
| **6. Billing & Payments** | `dashboard/pages/5_Billing_Analytics.py` | Billed vs successful collections vs outstanding, bill-status mismatch audit banner, revenue trend, payment status bars, payment method bar, audit flag filter, CSV export |
| **7. Data Quality** | `dashboard/pages/6_Data_Quality.py` | M1 & M3 KPI cards, 4-dimension quality heatmap, quarantine rejection reasons bar, batch comparison table, full scorecard, ETL run log, watermark freshness |
| **8. Department Performance** | `dashboard/pages/7_Department_Performance.py` | 10-dept summary KPIs, revenue, admissions vs discharges, completion %, wait time bars, full scorecard table, department monthly trend selector, daily dept CSV export |
