"""Page 4 – Laboratory Analytics & Turnaround Time (Mission F)."""

from __future__ import annotations

import sys
from pathlib import Path

import plotly.graph_objects as go
import streamlit as st

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from dashboard.components.charts import PALETTE, _apply_theme, department_bar_chart, status_donut_chart
from dashboard.components.kpi_cards import format_num, format_pct, render_kpi_grid
from dashboard.components.sidebar import (
    apply_global_filters,
    get_cached_bundle,
    inject_theme,
    render_page_header,
    render_sidebar_and_filters,
)
from dashboard.components.tables import render_table_with_download
from src.analytics.laboratory_analytics import (
    analyze_laboratory,
    build_lab_tat_by_department,
    build_lab_tat_by_test,
    find_delayed_lab_orders,
    find_unmatched_lab_orders,
)

st.set_page_config(page_title="Laboratory Analytics", page_icon="🧪", layout="wide")
inject_theme()

bundle = get_cached_bundle()
filters = render_sidebar_and_filters(bundle)
filtered = apply_global_filters(bundle, filters)

render_page_header(
    "LABORATORY ANALYTICS & TURNAROUND TIME",
    "Order Volumes · Completion Rate · Test & Department TAT · SLA Breaches · Pending Aging Backlog",
)

sla_hours = st.slider("SLA Turnaround Threshold (hours)", min_value=6, max_value=72, value=24, step=6)

lab_m = analyze_laboratory(
    filtered["lab_orders"],
    filtered["department_master"],
    filtered["visits"],
    filtered["patient_master"],
    sla_hours=float(sla_hours),
)
tat_test = build_lab_tat_by_test(filtered["lab_orders"], filtered["department_master"], sla_hours=float(sla_hours))
tat_dept = build_lab_tat_by_department(filtered["lab_orders"], filtered["department_master"], sla_hours=float(sla_hours))
delayed_comp, pending_aged, snap_dt = find_delayed_lab_orders(lab_m["data"], sla_hours=float(sla_hours))
unmatched_df = find_unmatched_lab_orders(filtered["lab_orders"], filtered["visits"], filtered["patient_master"])

render_kpi_grid(
    [
        {
            "label": "Total Lab Orders",
            "value": format_num(lab_m["total_orders"]),
            "subtitle": f"Completion: {format_pct(lab_m['completion_rate_pct'])}",
            "accent": PALETTE["blue"],
        },
        {
            "label": "Completed Orders",
            "value": format_num(lab_m["completed_orders"]),
            "subtitle": f"Cancelled: {lab_m['cancelled_orders']}",
            "accent": PALETTE["emerald"],
        },
        {
            "label": "Pending Orders",
            "value": format_num(lab_m["pending_orders"]),
            "subtitle": f"Ordered {lab_m['ordered_pending']} · In-Progress {lab_m['in_progress_pending']}",
            "accent": PALETTE["amber"],
        },
        {
            "label": "Avg Turnaround Time",
            "value": f"{lab_m['avg_tat_hours']:.1f} hrs" if lab_m["avg_tat_hours"] is not None else "N/A",
            "subtitle": f"Median {lab_m['median_tat_hours']}h · P90 {lab_m['p90_tat_hours']}h",
            "accent": PALETTE["teal"],
        },
        {
            "label": f"SLA Breaches (>{sla_hours}h)",
            "value": format_num(lab_m["delayed_completed_count"]),
            "subtitle": f"Unmatched orders: {lab_m['unmatched_orders_count']}",
            "accent": PALETTE["crimson"],
        },
    ],
    columns_per_row=5,
)

c1, c2 = st.columns([1.25, 1])
with c1:
    st.plotly_chart(
        department_bar_chart(
            tat_dept,
            "total_orders",
            "Department-Wise Laboratory Workload",
            color=PALETTE["blue"],
            x_label="Lab Orders",
        ),
        width="stretch",
    )
with c2:
    st.plotly_chart(
        status_donut_chart(
            filtered["lab_orders"]["status"] if not filtered["lab_orders"].empty else None,
            "Lab Order Status Distribution",
            height=360,
        ),
        width="stretch",
    )

# TAT by Test bar chart
if not tat_test.empty:
    fig_test = go.Figure(
        go.Bar(
            x=tat_test["test_name"],
            y=tat_test["avg_tat_hours"],
            marker_color=[
                PALETTE["crimson"] if (v is not None and v > sla_hours) else PALETTE["teal"]
                for v in tat_test["avg_tat_hours"]
            ],
            text=tat_test["avg_tat_hours"].round(1),
            textposition="outside",
        )
    )
    fig_test.add_hline(y=sla_hours, line_dash="dash", line_color=PALETTE["crimson"], annotation_text=f"SLA {sla_hours}h")
    fig_test = _apply_theme(fig_test, "Average Turnaround Time by Lab Test (Hours)", height=380)
    fig_test.update_layout(xaxis_tickangle=-25, yaxis_title="Avg TAT (Hours)")
    st.plotly_chart(fig_test, width="stretch")

st.caption(f"Pending aging calculated against dataset snapshot timestamp: `{snap_dt}` (max order/result datetime in selection).")

t1, t2, t3, t4 = st.tabs(
    [
        f"Delayed Completed ({len(delayed_comp)})",
        f"Pending Aged >{sla_hours}h ({len(pending_aged)})",
        f"By Test Summary ({len(tat_test)})",
        f"Unmatched Orders ({len(unmatched_df)})",
    ]
)
with t1:
    render_table_with_download(delayed_comp, f"Completed Lab Orders Exceeding {sla_hours}h SLA", "lab_delayed_completed.csv", "lab_del", 300)
with t2:
    render_table_with_download(pending_aged, f"Pending Orders Aged > {sla_hours}h at Snapshot", "lab_pending_aged.csv", "lab_pend", 300)
with t3:
    render_table_with_download(tat_test, "Turnaround Time Metrics by Test & Category", "lab_tat_by_test.csv", "lab_test", 300)
with t4:
    render_table_with_download(unmatched_df, "Unmatched Lab Orders (Missing Visit / Patient FK)", "lab_unmatched.csv", "lab_unm", 250)
