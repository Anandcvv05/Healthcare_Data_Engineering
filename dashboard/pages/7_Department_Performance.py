"""Page 8 – Department Performance & Daily Metrics (Mission F & H)."""

from __future__ import annotations

import sys
from pathlib import Path

import plotly.graph_objects as go
import streamlit as st

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from dashboard.components.charts import PALETTE, _apply_theme, department_bar_chart
from dashboard.components.kpi_cards import format_inr, format_num, render_kpi_grid
from dashboard.components.sidebar import (
    apply_global_filters,
    get_cached_bundle,
    inject_theme,
    render_page_header,
    render_sidebar_and_filters,
)
from dashboard.components.tables import render_table_with_download
from src.analytics.department_analytics import (
    build_department_daily_metrics,
    build_department_scorecard,
)

st.set_page_config(page_title="Department Performance", page_icon="🏢", layout="wide")
inject_theme()

bundle = get_cached_bundle()
filters = render_sidebar_and_filters(bundle)
filtered = apply_global_filters(bundle, filters)

render_page_header(
    "DEPARTMENT PERFORMANCE & DAILY METRICS",
    "Department-Wise Operational Throughput · Wait Time · Consultation · Admissions/Discharges · Revenue",
)

scorecard = build_department_scorecard(filtered)
daily_dept = build_department_daily_metrics(filtered)
clinical = scorecard[scorecard["total_appointments"] + scorecard["total_visits"] > 0] if not scorecard.empty else scorecard

total_beds = int(scorecard["bed_capacity"].fillna(0).sum()) if not scorecard.empty and "bed_capacity" in scorecard.columns else 0
total_adm = int(scorecard["total_admissions"].sum()) if not scorecard.empty else 0
total_dis = int(scorecard["total_discharges"].sum()) if not scorecard.empty else 0
total_rev = float(scorecard["total_billed_net"].sum()) if not scorecard.empty else 0.0

render_kpi_grid(
    [
        {
            "label": "Active Departments",
            "value": format_num(len(scorecard)),
            "subtitle": f"{len(clinical)} clinical · {len(scorecard) - len(clinical)} support units",
            "accent": PALETTE["teal"],
        },
        {
            "label": "Total Bed Capacity",
            "value": format_num(total_beds),
            "subtitle": "Across hospital departments",
            "accent": PALETTE["blue"],
        },
        {
            "label": "Admissions / Discharges",
            "value": f"{total_adm} / {total_dis}",
            "subtitle": f"Active inpatients: {int(scorecard['active_inpatients'].sum()) if not scorecard.empty else 0}",
            "accent": PALETTE["violet"],
        },
        {
            "label": "Total Net Billing",
            "value": format_inr(total_rev),
            "subtitle": f"Collected: {format_inr(float(scorecard['collected_amount'].sum()) if not scorecard.empty else 0.0)}",
            "accent": PALETTE["emerald"],
        },
    ],
    columns_per_row=4,
)

c1, c2 = st.columns(2)
with c1:
    st.plotly_chart(
        department_bar_chart(
            clinical,
            "total_billed_net",
            "Net Billed Revenue by Department (INR)",
            color=PALETTE["navy"],
            x_label="Amount (₹)",
        ),
        width="stretch",
    )
with c2:
    if not clinical.empty:
        fig_ad = go.Figure()
        fig_ad.add_trace(go.Bar(x=clinical["department_name"], y=clinical["total_admissions"], name="Admissions", marker_color=PALETTE["violet"]))
        fig_ad.add_trace(go.Bar(x=clinical["department_name"], y=clinical["total_discharges"], name="Discharges", marker_color=PALETTE["teal"]))
        fig_ad = _apply_theme(fig_ad, "Admissions vs Discharges by Department", height=360)
        fig_ad.update_layout(barmode="group", xaxis_tickangle=-25)
        st.plotly_chart(fig_ad, width="stretch")

c3, c4 = st.columns(2)
with c3:
    st.plotly_chart(
        department_bar_chart(
            clinical,
            "appointment_completion_pct",
            "Appointment Completion Rate by Department (%)",
            color=PALETTE["emerald"],
            x_label="Completion %",
        ),
        width="stretch",
    )
with c4:
    st.plotly_chart(
        department_bar_chart(
            clinical,
            "avg_wait_minutes",
            "Average Wait Time by Department (min, proxy)",
            color=PALETTE["amber"],
            x_label="Minutes",
        ),
        width="stretch",
    )

st.markdown("### Department Operational Scorecard")
render_table_with_download(
    scorecard,
    "Full Department Performance Summary",
    "department_scorecard.csv",
    "dept_score_tbl",
    height=340,
    caption="Support departments (Pharmacy, Pathology & Labs) show 0 appointments/visits and blank averages (unavailable, not zero).",
)

# Department-wise daily activity drill-down
st.markdown("### Department-Wise Daily Hospital Metrics")
if not daily_dept.empty:
    dept_pick = st.selectbox(
        "Highlight Monthly Trend for Department",
        ["All Departments"] + sorted(daily_dept["department_name"].dropna().unique().tolist()),
    )
    trend_src = daily_dept if dept_pick == "All Departments" else daily_dept[daily_dept["department_name"] == dept_pick]
    tmp = trend_src.copy()
    tmp["month"] = tmp["metric_date"].dt.to_period("M").dt.to_timestamp()
    m_agg = tmp.groupby("month", as_index=False).agg(
        appointments=("appointments", "sum"),
        visits=("visits", "sum"),
        admissions=("admissions", "sum"),
        discharges=("discharges", "sum"),
    )
    fig_m = go.Figure()
    fig_m.add_trace(go.Scatter(x=m_agg["month"], y=m_agg["appointments"], name="Appointments", mode="lines+markers", line=dict(color=PALETTE["blue"])))
    fig_m.add_trace(go.Scatter(x=m_agg["month"], y=m_agg["visits"], name="Visits", mode="lines+markers", line=dict(color=PALETTE["teal"])))
    fig_m.add_trace(go.Bar(x=m_agg["month"], y=m_agg["admissions"], name="Admissions", marker_color="rgba(109,40,217,0.35)"))
    fig_m = _apply_theme(fig_m, f"Monthly Activity Trend – {dept_pick}", height=340)
    st.plotly_chart(fig_m, width="stretch")

render_table_with_download(
    daily_dept,
    "Department × Date Granular Hospital Metrics",
    "department_metrics.csv",
    "dept_daily_tbl",
    height=340,
)
