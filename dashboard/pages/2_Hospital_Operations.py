"""Page 3 – Hospital Operations Analytics (Mission F)."""

from __future__ import annotations

import sys
from pathlib import Path

import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from dashboard.components.charts import (
    PALETTE,
    _apply_theme,
    daily_volume_trend_chart,
    department_bar_chart,
    stacked_status_by_dept,
)
from dashboard.components.kpi_cards import format_num, format_pct, render_kpi_grid
from dashboard.components.sidebar import (
    apply_global_filters,
    get_cached_bundle,
    inject_theme,
    render_page_header,
    render_sidebar_and_filters,
)
from dashboard.components.tables import render_table_with_download
from src.analytics.department_analytics import build_department_scorecard
from src.analytics.operational_metrics import (
    compute_appointment_metrics,
    compute_consultation_duration_metrics,
    compute_daily_hospital_metrics,
    compute_inpatient_los_metrics,
    compute_waiting_time_metrics,
)

st.set_page_config(page_title="Hospital Operations", page_icon="⏱️", layout="wide")
inject_theme()

bundle = get_cached_bundle()
filters = render_sidebar_and_filters(bundle)
filtered = apply_global_filters(bundle, filters)

render_page_header(
    "HOSPITAL OPERATIONS ANALYTICS",
    "Appointment Efficiency · Waiting Time · Consultation Duration · Inpatient Length of Stay · Daily Activity",
)

apt_m = compute_appointment_metrics(filtered["appointments"], filtered["visits"])
wait_m, _ = compute_waiting_time_metrics(filtered["visits"], filtered["appointments"])
cons_m, vc = compute_consultation_duration_metrics(filtered["visits"])
los_m, adm_enriched = compute_inpatient_los_metrics(filtered["admissions_discharge"])
dept_score = build_department_scorecard(filtered)
dept_active = dept_score[dept_score["total_appointments"] + dept_score["total_visits"] > 0] if not dept_score.empty else dept_score
daily_df = compute_daily_hospital_metrics(filtered)

st.markdown(
    '<div class="hc-note-box">'
    "<strong>Schema Transparency:</strong> Waiting time is calculated as "
    "<code>visit_datetime - appointment_datetime</code> (<em>appointment-to-visit proxy</em>) "
    "and consultation duration uses <code>stg_visit.consultation_minutes</code>, because Member 3's "
    "<code>stg_visit</code> schema does not carry separate <code>checkin_time</code>, "
    "<code>consultation_start</code>, or <code>consultation_end</code> columns."
    "</div>",
    unsafe_allow_html=True,
)

render_kpi_grid(
    [
        {
            "label": "Completion Rate",
            "value": format_pct(apt_m["completion_rate_pct"]),
            "subtitle": f"{apt_m['completed_appointments']}/{apt_m['total_appointments']} appointments",
            "accent": PALETTE["emerald"],
        },
        {
            "label": "No-Show Rate",
            "value": format_pct(apt_m["no_show_rate_pct"]),
            "subtitle": f"{apt_m['missed_appointments']} missed · {apt_m['cancelled_appointments']} cancelled",
            "accent": PALETTE["crimson"],
        },
        {
            "label": "Avg Wait Time (Proxy)",
            "value": f"{wait_m['avg_wait_minutes']:.1f} min" if wait_m["avg_wait_minutes"] is not None else "N/A",
            "subtitle": f"Median {wait_m['median_wait_minutes']} min · P90 {wait_m['p90_wait_minutes']} min",
            "accent": PALETTE["amber"],
        },
        {
            "label": "Avg Consultation",
            "value": f"{cons_m['avg_consultation_minutes']:.1f} min" if cons_m["avg_consultation_minutes"] is not None else "N/A",
            "subtitle": f"Range {cons_m['min_consultation_minutes']}–{cons_m['max_consultation_minutes']} min",
            "accent": PALETTE["teal"],
        },
        {
            "label": "Avg Inpatient LOS",
            "value": f"{los_m['avg_los_days']:.2f} days" if los_m["avg_los_days"] is not None else "N/A",
            "subtitle": f"{los_m['avg_los_hours']} hrs · {los_m['active_admitted_count']} active",
            "accent": PALETTE["violet"],
        },
    ],
    columns_per_row=5,
)

c1, c2 = st.columns(2)
with c1:
    st.plotly_chart(
        department_bar_chart(
            dept_active,
            "avg_wait_minutes",
            "Average Waiting Time by Department (min, proxy)",
            color=PALETTE["amber"],
            x_label="Minutes",
        ),
        width="stretch",
    )
with c2:
    st.plotly_chart(
        department_bar_chart(
            dept_active,
            "avg_consultation_minutes",
            "Average Consultation Duration by Department (min)",
            color=PALETTE["teal"],
            x_label="Minutes",
        ),
        width="stretch",
    )

# Appointment status by department + LOS histogram
apt_with_dept = filtered["appointments"].copy()
if not apt_with_dept.empty and not filtered["department_master"].empty:
    apt_with_dept = apt_with_dept.merge(
        filtered["department_master"][["department_id", "department_name"]].drop_duplicates("department_id"),
        on="department_id",
        how="left",
    )
    apt_with_dept["department_name"] = apt_with_dept["department_name"].fillna(apt_with_dept["department_id"])

c3, c4 = st.columns([1.25, 1])
with c3:
    st.plotly_chart(
        stacked_status_by_dept(apt_with_dept, "status", "Appointment Status Mix by Department"),
        width="stretch",
    )
with c4:
    if not adm_enriched.empty and adm_enriched["los_days"].notna().any():
        fig_los = px.histogram(
            adm_enriched.dropna(subset=["los_days"]),
            x="los_days",
            nbins=12,
            color_discrete_sequence=[PALETTE["violet"]],
        )
        fig_los = _apply_theme(fig_los, "Inpatient Length of Stay Distribution (Days)", height=370)
        fig_los.update_layout(xaxis_title="Length of Stay (Days)", yaxis_title="Admissions")
        st.plotly_chart(fig_los, width="stretch")
    else:
        st.info("No discharged admissions available to plot LOS distribution.")

# Monthly/daily hospital trends
st.plotly_chart(daily_volume_trend_chart(daily_df), width="stretch")

# Consultation duration by visit type
if not vc.empty and "visit_type" in vc.columns:
    vt = (
        vc.groupby("visit_type", as_index=False)
        .agg(
            visit_count=("visit_id", "count"),
            avg_consultation_minutes=("valid_consultation_minutes", "mean"),
            min_consultation_minutes=("valid_consultation_minutes", "min"),
            max_consultation_minutes=("valid_consultation_minutes", "max"),
        )
        .round(2)
    )
    c5, c6 = st.columns([1, 1.4])
    with c5:
        fig_vt = go.Figure(
            go.Bar(x=vt["visit_type"], y=vt["avg_consultation_minutes"], marker_color=PALETTE["blue"], text=vt["avg_consultation_minutes"], textposition="outside")
        )
        fig_vt = _apply_theme(fig_vt, "Avg Consultation Duration by Visit Type", height=320)
        st.plotly_chart(fig_vt, width="stretch")
    with c6:
        render_table_with_download(
            daily_df,
            "Daily Hospital Activity Metrics",
            "daily_hospital_metrics.csv",
            "ops_daily",
            height=300,
        )
