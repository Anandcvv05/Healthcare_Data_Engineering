"""Page 5 – Pharmacy Dispensing Reconciliation (Mission G)."""

from __future__ import annotations

import sys
from pathlib import Path

import plotly.graph_objects as go
import streamlit as st

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from dashboard.components.charts import PALETTE, _apply_theme, status_donut_chart
from dashboard.components.kpi_cards import format_inr, format_num, format_pct, render_kpi_grid
from dashboard.components.sidebar import (
    apply_global_filters,
    get_cached_bundle,
    inject_theme,
    render_page_header,
    render_sidebar_and_filters,
)
from dashboard.components.tables import render_table_with_download
from src.analytics.pharmacy_reconciliation import (
    build_pharmacy_reconciliation,
    summarize_pharmacy_reconciliation,
)

st.set_page_config(page_title="Pharmacy Reconciliation", page_icon="💊", layout="wide")
inject_theme()

bundle = get_cached_bundle()
filters = render_sidebar_and_filters(bundle)
filtered = apply_global_filters(bundle, filters)

render_page_header(
    "PHARMACY DISPENSING RECONCILIATION",
    "Prescribed vs Valid Dispensed Quantities · Partial, Excess & Unmatched Dispensing Audit",
)

recon_df = build_pharmacy_reconciliation(
    filtered["prescriptions"],
    filtered["pharmacy_dispensing"],
    filtered["department_master"],
)
pm = summarize_pharmacy_reconciliation(recon_df)

st.markdown(
    '<div class="hc-note-box">'
    "<strong>Reconciliation Rule:</strong> Dispensing records are pre-aggregated by "
    "<code>prescription_id</code> prior to joining. Cancelled dispensing rows "
    "(<code>status = 'Cancelled'</code>, 0 qty) are excluded from valid dispensed quantities "
    "and separately flagged as <code>CANCELLED_DISPENSING_ONLY</code>."
    "</div>",
    unsafe_allow_html=True,
)

render_kpi_grid(
    [
        {
            "label": "Total Prescribed Qty",
            "value": format_num(pm["total_prescribed_qty"]),
            "subtitle": f"{pm['total_prescriptions']} prescriptions",
            "accent": PALETTE["blue"],
        },
        {
            "label": "Valid Dispensed Qty",
            "value": format_num(pm["total_dispensed_qty"]),
            "subtitle": f"Unit fulfillment: {format_pct(pm['unit_fulfillment_rate_pct'])}",
            "accent": PALETTE["teal"],
        },
        {
            "label": "Fully Dispensed Rx",
            "value": format_num(pm["fully_dispensed"]),
            "subtitle": f"Completion: {format_pct(pm['dispensing_completion_rate_pct'])}",
            "accent": PALETTE["emerald"],
        },
        {
            "label": "Partial / Excess Rx",
            "value": f"{pm['partially_dispensed']} / {pm['excess_dispensed']}",
            "subtitle": "Partially / Excess dispensed",
            "accent": PALETTE["amber"],
        },
        {
            "label": "Not Dispensed / Unmatched",
            "value": f"{pm['not_dispensed']} / {pm['unmatched_dispensing']}",
            "subtitle": f"{pm['no_dispensing_record']} no row · {pm['cancelled_dispensing_only']} cancelled",
            "accent": PALETTE["crimson"],
        },
    ],
    columns_per_row=5,
)

c1, c2 = st.columns([1.2, 1])
with c1:
    if not recon_df.empty:
        med_agg = (
            recon_df[recon_df["reconciliation_status"] != "UNMATCHED DISPENSING"]
            .groupby("prescribed_medication", as_index=False)
            .agg(prescribed=("quantity_prescribed", "sum"), dispensed=("dispensed_quantity", "sum"))
            .sort_values("prescribed", ascending=False)
            .head(12)
        )
        fig = go.Figure()
        fig.add_trace(go.Bar(x=med_agg["prescribed_medication"], y=med_agg["prescribed"], name="Prescribed Qty", marker_color=PALETTE["blue_light"]))
        fig.add_trace(go.Bar(x=med_agg["prescribed_medication"], y=med_agg["dispensed"], name="Valid Dispensed Qty", marker_color=PALETTE["teal"]))
        fig = _apply_theme(fig, "Prescribed vs Valid Dispensed Quantity (Top Medications)", height=390)
        fig.update_layout(barmode="group", xaxis_tickangle=-25, yaxis_title="Units")
        st.plotly_chart(fig, width="stretch")
    else:
        st.info("No prescription records available for current filters.")
with c2:
    st.plotly_chart(
        status_donut_chart(
            recon_df["reconciliation_status"] if not recon_df.empty else None,
            "Prescription Reconciliation Breakdown",
            height=390,
        ),
        width="stretch",
    )

st.caption(f"Total valid pharmacy dispensing value: **{format_inr(pm['total_dispensed_cost'])}**")

fc1, fc2 = st.columns([1, 2])
with fc1:
    opts = ["All"] + sorted(recon_df["reconciliation_status"].dropna().unique().tolist()) if not recon_df.empty else ["All"]
    sel_st = st.selectbox("Filter Reconciliation Status", opts)
with fc2:
    search_med = st.text_input("Search Prescription ID, Patient ID, or Medication", "")

view_df = recon_df.copy()
if not view_df.empty:
    if sel_st != "All":
        view_df = view_df[view_df["reconciliation_status"] == sel_st]
    if search_med.strip():
        q = search_med.strip().lower()
        mask = (
            view_df["prescription_id"].astype(str).str.lower().str.contains(q, na=False)
            | view_df["patient_id"].astype(str).str.lower().str.contains(q, na=False)
            | view_df["prescribed_medication"].astype(str).str.lower().str.contains(q, na=False)
        )
        view_df = view_df[mask]

render_table_with_download(
    view_df,
    "Prescription-Level Pharmacy Reconciliation Detail",
    "pharmacy_reconciliation_report.csv",
    "pharm_recon",
    height=380,
)
