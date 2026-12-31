"""Page 2 – Complete Patient Journey Analytics (Mission E)."""

from __future__ import annotations

import sys
from pathlib import Path

import plotly.graph_objects as go
import streamlit as st

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from dashboard.components.charts import PALETTE, _apply_theme, journey_funnel_chart, status_donut_chart
from dashboard.components.kpi_cards import format_num, format_pct, render_kpi_grid
from dashboard.components.sidebar import (
    apply_global_filters,
    get_cached_bundle,
    inject_theme,
    render_page_header,
    render_sidebar_and_filters,
)
from dashboard.components.tables import render_table_with_download
from src.analytics.patient_journey import (
    build_journey_gaps,
    build_journey_stage_funnel,
    build_patient_journey_detail,
    summarize_patient_journey,
)

st.set_page_config(page_title="Patient Journey Analytics", page_icon="🧭", layout="wide")
inject_theme()

bundle = get_cached_bundle()
filters = render_sidebar_and_filters(bundle)
filtered = apply_global_filters(bundle, filters)

render_page_header(
    "PATIENT JOURNEY ANALYTICS",
    "End-to-End Lifecycle Tracking · Registration → Appointment → Visit → Lab → Rx → Dispensing → Bill → Payment → Admission",
)

journey_df = build_patient_journey_detail(filtered)
pj_sum = summarize_patient_journey(journey_df)
funnel_df = build_journey_stage_funnel(filtered)
gaps = build_journey_gaps(filtered, journey_df)

render_kpi_grid(
    [
        {
            "label": "Canonical Patients",
            "value": format_num(pj_sum["canonical_patients"]),
            "subtitle": f"{pj_sum['raw_patient_records']} raw IDs · {pj_sum['duplicate_identities_merged']} merged",
            "accent": PALETTE["teal"],
        },
        {
            "label": "Complete Journeys",
            "value": format_num(pj_sum["complete_journeys"]),
            "subtitle": f"Completion: {format_pct(pj_sum['completion_rate_pct'])}",
            "accent": PALETTE["emerald"],
        },
        {
            "label": "Incomplete Journeys",
            "value": format_num(pj_sum["incomplete_journeys"]),
            "subtitle": "Includes pending balance / no appt / no visit",
            "accent": PALETTE["amber"],
        },
        {
            "label": "Multi-Appt Patients",
            "value": format_num(pj_sum["multi_appointment_patients"]),
            "subtitle": "Patients with >1 appointment",
            "accent": PALETTE["blue"],
        },
        {
            "label": "Repeat Visit Patients",
            "value": format_num(pj_sum["repeat_visit_patients"]),
            "subtitle": "Patients with >1 hospital visit",
            "accent": PALETTE["violet"],
        },
    ],
    columns_per_row=5,
)

c1, c2 = st.columns([1.3, 1])
with c1:
    st.plotly_chart(journey_funnel_chart(funnel_df), width="stretch")
with c2:
    st.plotly_chart(
        status_donut_chart(
            journey_df["journey_status"] if not journey_df.empty else None,
            "Journey Completion Status Breakdown",
            height=440,
        ),
        width="stretch",
    )

# Gap summary bar chart
st.markdown("### Lifecycle Gaps & Data Consistency Anomalies")
gap_sum_df = gaps["summary_df"]
fig_gaps = go.Figure(
    go.Bar(
        x=gap_sum_df["count"],
        y=gap_sum_df["gap_type"],
        orientation="h",
        marker_color=PALETTE["amber"],
        text=gap_sum_df["count"],
        textposition="outside",
    )
)
fig_gaps = _apply_theme(fig_gaps, "Patient Journey Gap & Exception Counts", height=440)
fig_gaps.update_layout(hovermode="y unified", yaxis=dict(autorange="reversed"), xaxis_title="Record / Patient Count")
st.plotly_chart(fig_gaps, width="stretch")

# Drill-down tabs for gaps
tab1, tab2, tab3, tab4, tab5 = st.tabs(
    [
        f"Appts w/o Visits ({len(gaps['appointments_without_visits'])})",
        f"Visits w/o Appts ({len(gaps['visits_without_appointments'])})",
        f"Status Anomalies ({len(gaps['visits_cancelled_or_noshow_appt'])})",
        f"No-Appt Patients ({len(gaps['patients_no_appointments'])})",
        f"Repeat Visitors ({len(gaps['repeat_visit_patients'])})",
    ]
)
with tab1:
    render_table_with_download(
        gaps["appointments_without_visits"],
        "Appointments Without Corresponding Visits",
        "appointments_without_visits.csv",
        "pj_apt_no_vis",
        height=280,
        caption="Includes appointments marked 'Completed' without a linked visit record (operational anomaly).",
    )
with tab2:
    render_table_with_download(
        gaps["visits_without_appointments"],
        "Visits Without Matching Appointments",
        "visits_without_appointments.csv",
        "pj_vis_no_apt",
        height=280,
    )
with tab3:
    render_table_with_download(
        gaps["visits_cancelled_or_noshow_appt"],
        "Visits Linked to Cancelled / No-Show Appointments",
        "visits_status_anomalies.csv",
        "pj_vis_anom",
        height=280,
    )
with tab4:
    render_table_with_download(
        gaps["patients_no_appointments"][
            [c for c in ["canonical_patient_id", "raw_patient_ids", "patient_name", "city", "state", "registration_date", "patient_status"] if c in gaps["patients_no_appointments"].columns]
        ],
        "Canonical Patients With Zero Appointments",
        "patients_no_appointments.csv",
        "pj_no_apt",
        height=280,
    )
with tab5:
    render_table_with_download(
        gaps["repeat_visit_patients"][
            [c for c in ["canonical_patient_id", "patient_name", "visit_count", "appointment_count", "departments_visited", "total_billed_net", "outstanding_balance", "journey_status"] if c in gaps["repeat_visit_patients"].columns]
        ],
        "Patients With Repeated Hospital Visits",
        "repeat_visit_patients.csv",
        "pj_repeat",
        height=280,
    )

# Searchable full patient journey table
st.markdown("### Searchable Canonical Patient Journey Explorer")
sc1, sc2 = st.columns([2, 1])
with sc1:
    search_q = st.text_input("Search by Canonical ID, Raw Patient ID, Name, or City", "")
with sc2:
    status_opts = ["All"] + sorted(journey_df["journey_status"].dropna().unique().tolist()) if not journey_df.empty else ["All"]
    sel_status = st.selectbox("Filter Journey Status", status_opts)

view_df = journey_df.copy()
if not view_df.empty:
    if sel_status != "All":
        view_df = view_df[view_df["journey_status"] == sel_status]
    if search_q.strip():
        q = search_q.strip().lower()
        mask = (
            view_df["canonical_patient_id"].astype(str).str.lower().str.contains(q, na=False)
            | view_df["raw_patient_ids"].astype(str).str.lower().str.contains(q, na=False)
            | view_df["patient_name"].astype(str).str.lower().str.contains(q, na=False)
            | view_df["city"].astype(str).str.lower().str.contains(q, na=False)
        )
        view_df = view_df[mask]

display_cols = [
    c
    for c in [
        "canonical_patient_id",
        "raw_patient_ids",
        "patient_name",
        "city",
        "appointment_count",
        "visit_count",
        "lab_order_count",
        "prescription_count",
        "dispensed_rx_count",
        "bill_count",
        "total_billed_net",
        "total_collected_payment",
        "outstanding_balance",
        "admission_count",
        "discharge_count",
        "furthest_journey_stage",
        "journey_status",
        "gap_flags",
    ]
    if c in view_df.columns
]
render_table_with_download(
    view_df[display_cols] if not view_df.empty else view_df,
    "Patient-Level Integrated Journey Table",
    "patient_journey_report.csv",
    "pj_full_table",
    height=380,
)
