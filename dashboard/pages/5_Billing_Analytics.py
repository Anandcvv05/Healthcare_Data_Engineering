"""Page 6 – Billing & Payment Reconciliation (Mission G)."""

from __future__ import annotations

import sys
from pathlib import Path

import plotly.graph_objects as go
import streamlit as st

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from dashboard.components.charts import (
    PALETTE,
    _apply_theme,
    revenue_collection_trend_chart,
    status_donut_chart,
)
from dashboard.components.kpi_cards import format_inr, format_num, format_pct, render_kpi_grid
from dashboard.components.sidebar import (
    apply_global_filters,
    get_cached_bundle,
    inject_theme,
    render_page_header,
    render_sidebar_and_filters,
)
from dashboard.components.tables import render_table_with_download
from src.analytics.billing_reconciliation import (
    build_billing_reconciliation,
    summarize_billing_reconciliation,
)
from src.analytics.operational_metrics import compute_daily_hospital_metrics

st.set_page_config(page_title="Billing & Payments", page_icon="💳", layout="wide")
inject_theme()

bundle = get_cached_bundle()
filters = render_sidebar_and_filters(bundle)
filtered = apply_global_filters(bundle, filters)

render_page_header(
    "BILLING & PAYMENT RECONCILIATION",
    "Hospital Revenue · Successful Collections Only · Outstanding Balances · Failed & Mismatched Audit",
)

recon_df = build_billing_reconciliation(
    filtered["bills"],
    filtered["payments"],
    filtered["department_master"],
)
bm = summarize_billing_reconciliation(recon_df, filtered["payments"])
daily_df = compute_daily_hospital_metrics(filtered)

st.markdown(
    '<div class="hc-note-box">'
    "<strong>Accounting Rule:</strong> Only successful payment transactions "
    "(<code>Completed</code> / <code>Success</code> / <code>Successful</code>) count toward "
    "<strong>Successful Collections</strong>. Failed, Pending, and Refunded transactions are "
    "tracked separately and never inflated into collections. Currency assumed INR (₹)."
    "</div>",
    unsafe_allow_html=True,
)

render_kpi_grid(
    [
        {
            "label": "Total Billed Revenue",
            "value": format_inr(bm["total_billed_amount"]),
            "subtitle": f"{bm['total_bills']} bills ({bm['cancelled_bills']} cancelled)",
            "accent": PALETTE["navy"],
        },
        {
            "label": "Successful Collections",
            "value": format_inr(bm["total_successful_payments"]),
            "subtitle": f"Collection rate: {format_pct(bm['collection_rate_pct'])}",
            "accent": PALETTE["emerald"],
        },
        {
            "label": "Outstanding Balance",
            "value": format_inr(bm["outstanding_balance"]),
            "subtitle": f"Active (excl. cancelled): {format_inr(bm['active_outstanding_balance'])}",
            "accent": PALETTE["amber"],
        },
        {
            "label": "Fully / Partially Paid",
            "value": f"{bm['fully_paid_bills']} / {bm['partially_paid_bills']}",
            "subtitle": f"Overpaid: {bm['overpaid_bills']} · Unmatched: {bm['unmatched_payments']}",
            "accent": PALETTE["teal"],
        },
        {
            "label": "Unpaid Bills / Failed Txns",
            "value": f"{bm['unpaid_bills']} / {bm['failed_payment_txns']}",
            "subtitle": f"Failed amt: {format_inr(bm['failed_payment_amount'])}",
            "accent": PALETTE["crimson"],
        },
    ],
    columns_per_row=5,
)

# Audit alert if bill_status contradicts payment reconciliation
if bm["status_mismatch_bills"] > 0:
    st.warning(
        f"**Audit Finding:** {bm['status_mismatch_bills']} bills are operationally marked "
        "`Paid` or `Partially Paid` in `bills.csv` even though their payment attempt is "
        "**Failed**, **Pending**, or **Refunded** (not Completed). Filter `reconciliation_note` "
        "below for `BILL_STATUS_MISMATCH` to inspect every flagged bill."
    )

c1, c2 = st.columns([1.3, 1])
with c1:
    st.plotly_chart(revenue_collection_trend_chart(daily_df), width="stretch")
with c2:
    st.plotly_chart(
        status_donut_chart(
            recon_df["reconciliation_status"] if not recon_df.empty else None,
            "Bill Reconciliation Status",
            height=360,
        ),
        width="stretch",
    )

# Non-collected payment breakdown & payment methods
c3, c4 = st.columns(2)
with c3:
    if not filtered["payments"].empty:
        pm_agg = (
            filtered["payments"]
            .groupby("status", as_index=False)["amount_paid"]
            .sum()
            .sort_values("amount_paid", ascending=False)
        )
        fig_pm = go.Figure(
            go.Bar(
                x=pm_agg["status"],
                y=pm_agg["amount_paid"],
                marker_color=[
                    PALETTE["emerald"] if s == "Completed"
                    else PALETTE["crimson"] if s == "Failed"
                    else PALETTE["amber"] if s == "Pending"
                    else PALETTE["slate"]
                    for s in pm_agg["status"]
                ],
                text=[f"₹{v:,.0f}" for v in pm_agg["amount_paid"]],
                textposition="outside",
            )
        )
        fig_pm = _apply_theme(fig_pm, "Payment Transaction Totals by Status (INR)", height=340)
        st.plotly_chart(fig_pm, width="stretch")
with c4:
    if not filtered["payments"].empty and "payment_method" in filtered["payments"].columns:
        ok_pay = filtered["payments"][filtered["payments"]["status"].astype(str).str.upper().isin(["COMPLETED", "SUCCESS", "SUCCESSFUL"])]
        if not ok_pay.empty:
            m_agg = ok_pay.groupby("payment_method", as_index=False)["amount_paid"].sum().sort_values("amount_paid", ascending=True)
            max_m = float(m_agg["amount_paid"].max()) if not m_agg.empty else 1.0
            fig_m = go.Figure(
                go.Bar(
                    x=m_agg["amount_paid"],
                    y=m_agg["payment_method"],
                    orientation="h",
                    marker_color=PALETTE["blue"],
                    text=[f"₹{v:,.0f}" for v in m_agg["amount_paid"]],
                    textposition="outside",
                    cliponaxis=False,
                )
            )
            fig_m = _apply_theme(fig_m, "Successful Collections by Payment Method (INR)", height=340)
            fig_m.update_layout(hovermode="y unified", margin=dict(l=20, r=48, t=54, b=40))
            fig_m.update_xaxes(range=[0, max(max_m * 1.25, 1)])
            st.plotly_chart(fig_m, width="stretch")

fc1, fc2, fc3 = st.columns([1, 1, 1.5])
with fc1:
    st_opts = ["All"] + sorted(recon_df["reconciliation_status"].dropna().unique().tolist()) if not recon_df.empty else ["All"]
    sel_st = st.selectbox("Reconciliation Status", st_opts)
with fc2:
    note_filter = st.selectbox(
        "Audit Flag Filter",
        ["All", "BILL_STATUS_MISMATCH only", "NO_PAYMENT_RECORD", "FAILED_PAYMENT_ONLY", "PENDING_PAYMENT_ONLY", "REFUNDED_PAYMENT_ONLY", "CANCELLED_BILL_NO_PAYMENT"],
    )
with fc3:
    q_bill = st.text_input("Search Bill ID or Patient ID", "")

view_df = recon_df.copy()
if not view_df.empty:
    if sel_st != "All":
        view_df = view_df[view_df["reconciliation_status"] == sel_st]
    if note_filter == "BILL_STATUS_MISMATCH only":
        view_df = view_df[view_df["reconciliation_note"].astype(str).str.contains("BILL_STATUS_MISMATCH", na=False)]
    elif note_filter != "All":
        view_df = view_df[view_df["reconciliation_note"].astype(str).str.contains(note_filter, na=False)]
    if q_bill.strip():
        q = q_bill.strip().lower()
        view_df = view_df[
            view_df["bill_id"].astype(str).str.lower().str.contains(q, na=False)
            | view_df["patient_id"].astype(str).str.lower().str.contains(q, na=False)
        ]

render_table_with_download(
    view_df,
    "Bill-Level Reconciliation & Payment Audit Table",
    "billing_reconciliation_report.csv",
    "bill_recon",
    height=380,
)
