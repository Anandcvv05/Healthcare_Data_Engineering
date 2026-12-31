"""
HEALTHCARE OPERATIONS & PATIENT JOURNEY INTELLIGENCE PLATFORM
Page 1 – Executive Overview (Member 4 – Mission H)

Run command:
    streamlit run dashboard/app.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import streamlit as st

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from dashboard.components.charts import (
    PALETTE,
    daily_volume_trend_chart,
    department_bar_chart,
    revenue_collection_trend_chart,
    status_donut_chart,
)
from dashboard.components.kpi_cards import (
    format_inr,
    format_num,
    format_pct,
    render_kpi_grid,
)
from dashboard.components.sidebar import (
    apply_global_filters,
    get_cached_bundle,
    inject_theme,
    render_page_header,
    render_sidebar_and_filters,
)
from dashboard.components.tables import render_table_with_download
from src.analytics.department_analytics import build_department_scorecard
from src.analytics.kpi_calculations import (
    compute_executive_kpis,
    get_kpi_definitions_dataframe,
)
from src.analytics.operational_metrics import compute_daily_hospital_metrics

st.set_page_config(
    page_title="Healthcare Operations & Patient Journey Intelligence",
    page_icon="🏥",
    layout="wide",
    initial_sidebar_state="expanded",
)

inject_theme()

try:
    bundle = get_cached_bundle()
except Exception as exc:
    st.error(f"Failed to load analytics data: {exc}")
    st.stop()

filters = render_sidebar_and_filters(bundle)
filtered = apply_global_filters(bundle, filters)

render_page_header(
    "HEALTHCARE OPERATIONS & PATIENT JOURNEY INTELLIGENCE PLATFORM",
    "Executive Overview · Integrated Patient Lifecycle, Operations, Reconciliation & Data Quality",
)

if not filters["freshness"]["is_live_db"]:
    st.markdown(
        '<div class="hc-note-box">'
        '<strong>Source Mode:</strong> Offline Repository Datasets '
        '(actual <code>data/clean/*.csv</code>, <code>data/raw/*.csv</code>, '
        '<code>data/quarantine/*.csv</code>, and Member 3 ETL batch reports in <code>reports/etl/</code>). '
        'Configure <code>.env</code> with MySQL credentials (see <code>.env.example</code>) for live '
        '<code>healthcare_dwh</code> connection. Zero fabricated metrics.'
        "</div>",
        unsafe_allow_html=True,
    )

kpis = compute_executive_kpis(bundle, tables_override=filtered)
apt_m = kpis["appointments"]
wait_m = kpis["waiting_time"]
lab_m = kpis["laboratory"]
los_m = kpis["inpatient_los"]
pharm_m = kpis["pharmacy"]
bill_m = kpis["billing"]
dq_m = kpis["data_quality"]
fresh = kpis["freshness"]

# 10 genuine KPI cards (2 clean rows of 5)
kpi_cards = [
    {
        "label": "Total Registered Patients",
        "value": format_num(kpis["canonical_patients"]),
        "subtitle": f"{kpis['raw_patient_records']} raw IDs · {kpis['duplicate_identities_merged']} merged",
        "accent": PALETTE["teal"],
        "help": "Canonical deduplicated patients from stg_patient (KPI-01).",
    },
    {
        "label": "Total Appointments",
        "value": format_num(apt_m["total_appointments"]),
        "subtitle": f"{format_pct(apt_m['completion_rate_pct'])} completed · {format_pct(apt_m['no_show_rate_pct'])} no-show",
        "accent": PALETTE["blue"],
        "help": "All appointments across selected departments & dates (KPI-02).",
    },
    {
        "label": "Hospital Visits",
        "value": format_num(kpis["total_visits"]),
        "subtitle": f"{kpis['completed_visits_from_completed_appts']} linked to Completed appts",
        "accent": PALETTE["teal_light"],
        "help": "Realized visits from stg_visit (KPI-03).",
    },
    {
        "label": "Avg Patient Wait Time*",
        "value": f"{wait_m['avg_wait_minutes']:.1f} min" if wait_m["avg_wait_minutes"] is not None else "N/A",
        "subtitle": "Appt → Visit proxy (n=" + str(wait_m["valid_count"]) + ")",
        "accent": PALETTE["amber"],
        "help": "Proxy wait time: visit_datetime - appointment_datetime (KPI-04).",
    },
    {
        "label": "Total Billed Revenue (Net)",
        "value": format_inr(bill_m["total_billed_amount"]),
        "subtitle": f"Active (non-cancelled): {format_inr(bill_m['active_billed_amount'])}",
        "accent": PALETTE["navy"],
        "help": "Net billed revenue from stg_bill (KPI-05).",
    },
    {
        "label": "Successful Collections",
        "value": format_inr(bill_m["total_successful_payments"]),
        "subtitle": f"Collection rate: {format_pct(bill_m['collection_rate_pct'])}",
        "accent": PALETTE["emerald"],
        "help": "Completed/Success/Successful payments only (KPI-06).",
    },
    {
        "label": "Lab Avg Turnaround",
        "value": f"{lab_m['avg_tat_hours']:.1f} hrs" if lab_m["avg_tat_hours"] is not None else "N/A",
        "subtitle": f"{lab_m['completed_orders']} completed · {lab_m['pending_orders']} pending",
        "accent": PALETTE["blue_light"],
        "help": "Mean result_datetime - order_datetime in hours (KPI-07).",
    },
    {
        "label": "Avg Inpatient LOS",
        "value": f"{los_m['avg_los_days']:.2f} days" if los_m["avg_los_days"] is not None else "N/A",
        "subtitle": f"{los_m['valid_los_count']} discharged/xfer · {los_m['active_admitted_count']} active",
        "accent": PALETTE["violet"],
        "help": "Mean discharge_datetime - admission_datetime in days (KPI-08).",
    },
    {
        "label": "Pharmacy Fulfillment",
        "value": format_pct(pharm_m["dispensing_completion_rate_pct"]),
        "subtitle": f"{pharm_m['fully_dispensed']}/{pharm_m['total_prescriptions']} Rx full · {format_pct(pharm_m['unit_fulfillment_rate_pct'])} qty",
        "accent": PALETTE["teal"],
        "help": "Fully dispensed prescriptions / total prescriptions (KPI-09).",
    },
    {
        "label": "Data Quality Score",
        "value": f"{dq_m['overall_quality_score']:.2f}" if dq_m["overall_quality_score"] is not None else "N/A",
        "subtitle": f"M1 pass {format_pct(dq_m['m1_pass_rate_pct'])} · {dq_m['m1_rejected_records']} quarantined",
        "accent": PALETTE["emerald"],
        "help": "Weighted score across Completeness/Validity/Uniqueness/RI (KPI-10).",
    },
]
render_kpi_grid(kpi_cards, columns_per_row=5)

daily_df = compute_daily_hospital_metrics(filtered)
dept_score = build_department_scorecard(filtered)

# Row 1: Volume trend + Appointment status donut
c1, c2 = st.columns([2, 1])
with c1:
    st.plotly_chart(daily_volume_trend_chart(daily_df), width="stretch")
with c2:
    apt_status = filtered["appointments"]["status"] if not filtered["appointments"].empty else pd.Series(dtype=str)
    st.plotly_chart(status_donut_chart(apt_status, "Appointment Status Distribution"), width="stretch")

# Row 2: Department visits + Revenue vs Collections
c3, c4 = st.columns([1, 1.35])
with c3:
    st.plotly_chart(
        department_bar_chart(
            dept_score[dept_score["total_visits"] > 0] if not dept_score.empty else dept_score,
            "total_visits",
            "Department-Wise Patient Visits",
            color=PALETTE["teal"],
            x_label="Total Visits",
        ),
        width="stretch",
    )
with c4:
    st.plotly_chart(revenue_collection_trend_chart(daily_df), width="stretch")

# Freshness & DQ Status Strip
st.markdown("### Data Freshness & Warehouse Quality Status")
f1, f2, f3, f4 = st.columns(4)
f1.metric("Latest ETL Batch", fresh["latest_batch_id"] or "N/A", fresh["latest_load_type"] or "")
f2.metric("ETL Status", fresh["latest_etl_status"] or "N/A", f"{fresh['total_etl_batches']} batches tracked")
f3.metric(
    "Member 1 Ingestion DQ",
    f"{dq_m['m1_accepted_records']:,} / {dq_m['m1_source_records']:,}",
    f"{dq_m['m1_rejected_records']} quarantined · {dq_m['m1_corrected_records']} corrected",
)
f4.metric(
    "Data Window",
    fresh["data_max_date"][:10] if fresh["data_max_date"] else "N/A",
    f"From {fresh['data_min_date'] or 'N/A'}",
)

with st.expander("KPI-to-SQL Traceability & Schema Notes", expanded=False):
    st.caption(
        "*Waiting time uses `visit_datetime - appointment_datetime` because Member 3's `stg_visit` "
        "table (aligned with Member 1 clean CSVs) does not carry separate `checkin_time` / "
        "`consultation_start` columns (those exist only in Member 2's unaligned `sql/02_create_tables.sql`)."
    )
    render_table_with_download(
        get_kpi_definitions_dataframe(),
        "KPI Definitions & SQL Traceability Registry",
        "kpi_definitions.csv",
        "exec_kpi_registry",
        height=300,
    )
