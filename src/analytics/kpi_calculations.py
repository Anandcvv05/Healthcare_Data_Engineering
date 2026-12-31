"""
Mission H – Central KPI Registry, Calculation Engine & Data Freshness Tracker.

Every KPI surfaced on the Streamlit dashboard or in Member 4 reports is computed
here from actual source DataFrames (never hardcoded) and linked directly to its
underlying source tables, formula, SQL query reference, and known limitations.
"""

from __future__ import annotations

from typing import Any

import pandas as pd

from src.analytics.billing_reconciliation import (
    build_billing_reconciliation,
    summarize_billing_reconciliation,
)
from src.analytics.data_quality import (
    build_data_quality_scorecard,
    summarize_data_quality,
)
from src.analytics.database import AnalyticsDatasetBundle
from src.analytics.laboratory_analytics import analyze_laboratory
from src.analytics.operational_metrics import (
    compute_appointment_metrics,
    compute_consultation_duration_metrics,
    compute_inpatient_los_metrics,
    compute_waiting_time_metrics,
)
from src.analytics.pharmacy_reconciliation import (
    build_pharmacy_reconciliation,
    summarize_pharmacy_reconciliation,
)

# Traceability registry: every dashboard KPI maps to formula, tables, and SQL.
KPI_REGISTRY: list[dict[str, str]] = [
    {
        "kpi_id": "KPI-01",
        "name": "Total Registered Patients",
        "category": "Patient Base",
        "unit": "patients",
        "business_meaning": "Deduplicated count of unique registered patients using canonical_patient_id.",
        "formula": "COUNT(DISTINCT COALESCE(canonical_patient_id, patient_id))",
        "source_tables": "stg_patient (patient_identity_xref.csv)",
        "sql_reference": "sql/analytics/08_business_analytics.sql (QUERY 1)",
        "refresh_frequency": "Per ETL batch",
        "limitations": "198 raw patient_id rows collapse into 180 canonical patients (18 duplicates merged by Member 1).",
    },
    {
        "kpi_id": "KPI-02",
        "name": "Total Appointments",
        "category": "Operations",
        "unit": "appointments",
        "business_meaning": "Total appointment bookings across all statuses within the selected filter scope.",
        "formula": "COUNT(DISTINCT appointment_id)",
        "source_tables": "stg_appointment",
        "sql_reference": "sql/analytics/02_operational_metrics.sql (#1), 08_business_analytics.sql (QUERY 2, 3)",
        "refresh_frequency": "Incremental / per ETL batch",
        "limitations": "Includes Completed, Scheduled, Cancelled, and No-Show bookings.",
    },
    {
        "kpi_id": "KPI-03",
        "name": "Total Visits (Realized)",
        "category": "Operations",
        "unit": "visits",
        "business_meaning": "Total recorded hospital visits. Also tracks visits linked to Completed appointments.",
        "formula": "COUNT(DISTINCT visit_id)",
        "source_tables": "stg_visit, stg_appointment",
        "sql_reference": "sql/analytics/08_business_analytics.sql (QUERY 8)",
        "refresh_frequency": "Incremental / per ETL batch",
        "limitations": "stg_visit lacks a standalone visit_status column; 'Completed Visits' uses linked appointment status == 'Completed' (documented explicitly).",
    },
    {
        "kpi_id": "KPI-04",
        "name": "Average Patient Waiting Time",
        "category": "Operations",
        "unit": "minutes",
        "business_meaning": "Average elapsed time between scheduled appointment and hospital visit start (proxy for check-in-to-consultation-start).",
        "formula": "AVG(visit_datetime - appointment_datetime) in minutes WHERE >= 0",
        "source_tables": "stg_visit, stg_appointment",
        "sql_reference": "sql/analytics/02_operational_metrics.sql (#2), 08_business_analytics.sql (QUERY 5)",
        "refresh_frequency": "Incremental / per ETL batch",
        "limitations": "Separate checkin_time and consultation_start columns exist only in Member 2's unaligned sql/02_create_tables.sql, not in stg_visit.",
    },
    {
        "kpi_id": "KPI-05",
        "name": "Total Billed Revenue (Net)",
        "category": "Financial",
        "unit": "INR (₹)",
        "business_meaning": "Sum of net billed amounts across all issued hospital bills (also tracks active non-cancelled net billing).",
        "formula": "SUM(net_amount) at bill_id grain",
        "source_tables": "stg_bill",
        "sql_reference": "sql/analytics/05_billing_reconciliation.sql (#2), 08_business_analytics.sql (QUERY 10, 11)",
        "refresh_frequency": "Per ETL batch",
        "limitations": "Currency assumed INR (₹) from Indian dataset context (cities, Aadhaar, UPI, insurers); no explicit currency column exists.",
    },
    {
        "kpi_id": "KPI-06",
        "name": "Successful Payment Collections",
        "category": "Financial",
        "unit": "INR (₹)",
        "business_meaning": "Total money collected strictly from successful payment transactions (Completed/Success/Successful).",
        "formula": "SUM(amount_paid) WHERE UPPER(status) IN ('COMPLETED','SUCCESS','SUCCESSFUL')",
        "source_tables": "stg_payment",
        "sql_reference": "sql/analytics/05_billing_reconciliation.sql (#2), 08_business_analytics.sql (QUERY 10, 11)",
        "refresh_frequency": "Per ETL batch",
        "limitations": "Excludes Failed, Pending, and Refunded transactions to prevent overstated cash collections.",
    },
    {
        "kpi_id": "KPI-07",
        "name": "Lab Average Turnaround Time",
        "category": "Laboratory",
        "unit": "hours",
        "business_meaning": "Average hours elapsed between laboratory order placement and result completion.",
        "formula": "AVG(result_datetime - order_datetime) in hours WHERE result_datetime >= order_datetime",
        "source_tables": "stg_lab_order",
        "sql_reference": "sql/analytics/03_laboratory_analytics.sql (#1), 08_business_analytics.sql (QUERY 7)",
        "refresh_frequency": "Per ETL batch",
        "limitations": "Excludes Ordered, In-Progress, and Cancelled orders without result_datetime.",
    },
    {
        "kpi_id": "KPI-08",
        "name": "Average Inpatient Length of Stay",
        "category": "Inpatient",
        "unit": "days",
        "business_meaning": "Average inpatient stay duration across discharged and transferred admissions.",
        "formula": "AVG(discharge_datetime - admission_datetime) in days WHERE >= 0",
        "source_tables": "stg_admission",
        "sql_reference": "sql/analytics/02_operational_metrics.sql (#4), 08_business_analytics.sql (QUERY 12)",
        "refresh_frequency": "Per ETL batch",
        "limitations": "Excludes currently Admitted and Cancelled admissions lacking discharge_datetime.",
    },
    {
        "kpi_id": "KPI-09",
        "name": "Pharmacy Dispensing Completion Rate",
        "category": "Pharmacy",
        "unit": "%",
        "business_meaning": "Percentage of prescriptions whose valid (non-cancelled) dispensed quantity exactly fulfills prescribed quantity.",
        "formula": "(Fully Dispensed Prescriptions / Total Prescriptions) * 100",
        "source_tables": "stg_prescription, stg_pharmacy_dispensing",
        "sql_reference": "sql/analytics/04_pharmacy_reconciliation.sql (#2), 08_business_analytics.sql (QUERY 9)",
        "refresh_frequency": "Per ETL batch",
        "limitations": "Cancelled 0-qty dispensing transactions are excluded from valid dispensed quantities.",
    },
    {
        "kpi_id": "KPI-10",
        "name": "Overall Data Quality Score",
        "category": "Data Quality",
        "unit": "score (0-100)",
        "business_meaning": "Weighted average quality score across Member 1 raw-to-clean ingestion datasets (Completeness 25%, Validity 35%, Uniqueness 20%, Referential Integrity 20%).",
        "formula": "Weighted mean over measurable dimensions (re-normalized for root tables lacking FKs)",
        "source_tables": "data/raw/*.csv, data/clean/*.csv, reports/dataset_inspection_summary.csv, etl_run_control",
        "sql_reference": "sql/analytics/06_data_quality.sql (#1, #5, #6)",
        "refresh_frequency": "Per ingestion / ETL batch",
        "limitations": "Root tables (department_master, patient_master) lack FKs so RI is marked N/A rather than assumed 100%.",
    },
]


def get_kpi_definitions_dataframe() -> pd.DataFrame:
    return pd.DataFrame(KPI_REGISTRY)


def compute_data_freshness(bundle: AnalyticsDatasetBundle) -> dict[str, Any]:
    """Extract genuine ETL freshness & data window metadata from run control and tables."""
    runs = bundle.etl_runs
    latest_batch_id: str | None = None
    latest_run_time: str | None = None
    latest_status: str | None = None
    latest_load_type: str | None = None
    total_batches = 0

    if runs is not None and not runs.empty:
        total_batches = int(runs["batch_id"].nunique()) if "batch_id" in runs.columns else 0
        ok_runs = runs[runs["run_status"].astype(str).str.upper() == "SUCCESS"] if "run_status" in runs.columns else runs
        ref_df = ok_runs if not ok_runs.empty else runs
        top = ref_df.iloc[0]
        latest_batch_id = str(top.get("batch_id")) if pd.notna(top.get("batch_id")) else None
        latest_load_type = str(top.get("load_type")) if pd.notna(top.get("load_type")) else None
        latest_status = str(top.get("run_status")) if pd.notna(top.get("run_status")) else None
        end_val = top.get("end_time") if pd.notna(top.get("end_time")) else top.get("start_time")
        latest_run_time = str(end_val) if pd.notna(end_val) else None

    date_candidates: list[pd.Timestamp] = []
    date_cols = [
        ("patient_master", "registered_date"),
        ("appointments", "appointment_datetime"),
        ("visits", "visit_datetime"),
        ("lab_orders", "result_datetime"),
        ("pharmacy_dispensing", "dispensed_datetime"),
        ("bills", "bill_date"),
        ("payments", "payment_datetime"),
        ("admissions_discharge", "discharge_datetime"),
    ]
    min_dates: list[pd.Timestamp] = []
    for ds, col in date_cols:
        df = bundle.tables.get(ds)
        if df is not None and not df.empty and col in df.columns:
            ser = pd.to_datetime(df[col], errors="coerce").dropna()
            if not ser.empty:
                min_dates.append(ser.min())
                date_candidates.append(ser.max())

    max_data_date = max(date_candidates).strftime("%Y-%m-%d %H:%M") if date_candidates else None
    min_data_date = min(min_dates).strftime("%Y-%m-%d") if min_dates else None

    return {
        "data_mode": bundle.source_meta.get("mode", "csv_offline"),
        "is_live_db": bool(bundle.source_meta.get("is_live_db", False)),
        "source_label": bundle.source_meta.get("source_label", "Offline Clean Datasets"),
        "fallback_reason": bundle.source_meta.get("fallback_reason"),
        "latest_batch_id": latest_batch_id,
        "latest_load_type": latest_load_type,
        "latest_etl_run_time": latest_run_time,
        "latest_etl_status": latest_status,
        "total_etl_batches": total_batches,
        "data_min_date": min_data_date,
        "data_max_date": max_data_date,
    }


def compute_executive_kpis(
    bundle: AnalyticsDatasetBundle,
    tables_override: dict[str, pd.DataFrame] | None = None,
) -> dict[str, Any]:
    """Compute all 10 executive KPIs from actual tables (respecting optional sidebar filters)."""
    tables = tables_override if tables_override is not None else bundle.tables
    pat = tables.get("patient_master", pd.DataFrame())
    apt = tables.get("appointments", pd.DataFrame())
    vis = tables.get("visits", pd.DataFrame())
    lab = tables.get("lab_orders", pd.DataFrame())
    rx = tables.get("prescriptions", pd.DataFrame())
    dsp = tables.get("pharmacy_dispensing", pd.DataFrame())
    bill = tables.get("bills", pd.DataFrame())
    pay = tables.get("payments", pd.DataFrame())
    adm = tables.get("admissions_discharge", pd.DataFrame())
    dept = tables.get("department_master", pd.DataFrame())

    # Canonical patients
    if not pat.empty:
        c_col = "canonical_patient_id" if "canonical_patient_id" in pat.columns else "patient_id"
        canon_pat = int(pat[c_col].fillna(pat["patient_id"]).astype(str).nunique())
        raw_pat = int(pat["patient_id"].nunique())
    else:
        canon_pat, raw_pat = 0, 0

    apt_m = compute_appointment_metrics(apt, vis)
    wait_m, _ = compute_waiting_time_metrics(vis, apt)
    cons_m, _ = compute_consultation_duration_metrics(vis)
    los_m, _ = compute_inpatient_los_metrics(adm)
    lab_m = analyze_laboratory(lab, dept, vis, pat)
    pharm_df = build_pharmacy_reconciliation(rx, dsp, dept)
    pharm_m = summarize_pharmacy_reconciliation(pharm_df)
    bill_df = build_billing_reconciliation(bill, pay, dept)
    bill_m = summarize_billing_reconciliation(bill_df, pay)
    dq_df = build_data_quality_scorecard(
        clean_tables=bundle.tables,
        raw_tables=bundle.raw_tables,
        dq_summary=bundle.dq_summary,
        etl_runs=bundle.etl_runs,
        dq_profiling_json=bundle.dq_profiling_json,
    )
    dq_m = summarize_data_quality(dq_df, bundle.quarantine_tables)

    # Completed visits (visits linked to Completed appointments)
    completed_visits_count = 0
    if not vis.empty and not apt.empty:
        completed_apt_ids = set(
            apt.loc[apt["status"].astype(str).str.upper() == "COMPLETED", "appointment_id"].astype(str)
        )
        completed_visits_count = int(vis["appointment_id"].astype(str).isin(completed_apt_ids).sum())

    return {
        "canonical_patients": canon_pat,
        "raw_patient_records": raw_pat,
        "duplicate_identities_merged": max(raw_pat - canon_pat, 0),
        "appointments": apt_m,
        "total_visits": int(len(vis)) if not vis.empty else 0,
        "completed_visits_from_completed_appts": completed_visits_count,
        "waiting_time": wait_m,
        "consultation_duration": cons_m,
        "laboratory": lab_m,
        "inpatient_los": los_m,
        "pharmacy": pharm_m,
        "billing": bill_m,
        "data_quality": dq_m,
        "freshness": compute_data_freshness(bundle),
    }
