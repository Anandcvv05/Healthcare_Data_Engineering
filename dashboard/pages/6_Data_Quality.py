"""Page 7 – Data Quality Scorecards & ETL Monitoring (Mission G)."""

from __future__ import annotations

import sys
from pathlib import Path

import plotly.graph_objects as go
import streamlit as st

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from dashboard.components.charts import PALETTE, _apply_theme, dq_dimension_heatmap
from dashboard.components.kpi_cards import format_num, format_pct, render_kpi_grid
from dashboard.components.sidebar import (
    get_cached_bundle,
    inject_theme,
    render_page_header,
    render_sidebar_and_filters,
)
from dashboard.components.tables import render_table_with_download
from src.analytics.data_quality import (
    build_data_quality_scorecard,
    extract_rejection_reasons,
    summarize_data_quality,
)

st.set_page_config(page_title="Data Quality", page_icon="✅", layout="wide")
inject_theme()

bundle = get_cached_bundle()
filters = render_sidebar_and_filters(bundle)
fresh = filters["freshness"]

render_page_header(
    "DATA QUALITY SCORECARDS & ETL MONITORING",
    "Batch-Level Quality Dimensions · Member 1 Quarantine Analysis · Member 3 ETL Run History & Freshness",
)

scorecard = build_data_quality_scorecard(
    clean_tables=bundle.tables,
    raw_tables=bundle.raw_tables,
    dq_summary=bundle.dq_summary,
    etl_runs=bundle.etl_runs,
    dq_profiling_json=bundle.dq_profiling_json,
    base_dir=REPO_ROOT,
)
dq_m = summarize_data_quality(scorecard, bundle.quarantine_tables)
rej_reasons = extract_rejection_reasons(bundle.quarantine_tables)

st.markdown(
    '<div class="hc-note-box">'
    "<strong>Scoring Formula:</strong> Weighted average across measurable dimensions: "
    "Completeness (<strong>25%</strong>), Validity (<strong>35%</strong>), Uniqueness "
    "(<strong>20%</strong>), Referential Integrity (<strong>20%</strong>). Root tables "
    "(<code>department_master</code>, <code>patient_master</code>) have no foreign keys, so "
    "RI is marked <code>N/A</code> and weights are re-normalized rather than assumed 100%."
    "</div>",
    unsafe_allow_html=True,
)

render_kpi_grid(
    [
        {
            "label": "M1 Quality Score",
            "value": f"{dq_m['m1_overall_score']:.2f}" if dq_m["m1_overall_score"] is not None else "N/A",
            "subtitle": f"Pass rate: {format_pct(dq_m['m1_pass_rate_pct'])}",
            "accent": PALETTE["emerald"],
        },
        {
            "label": "Accepted / Source (M1)",
            "value": f"{dq_m['m1_accepted_records']:,} / {dq_m['m1_source_records']:,}",
            "subtitle": f"Auto-corrected: {dq_m['m1_corrected_records']:,}",
            "accent": PALETTE["teal"],
        },
        {
            "label": "Rejected / Duplicates (M1)",
            "value": f"{dq_m['m1_rejected_records']} / {dq_m['m1_duplicate_records']}",
            "subtitle": f"Quarantine CSV total: {dq_m['quarantine_rows_total']}",
            "accent": PALETTE["crimson"],
        },
        {
            "label": "M3 ETL Batches",
            "value": format_num(dq_m["m3_batches_count"]),
            "subtitle": f"Latest: {dq_m['m3_latest_batch_status'] or 'N/A'}",
            "accent": PALETTE["blue"],
        },
        {
            "label": "Latest ETL Loaded",
            "value": format_num(dq_m["m3_latest_loaded_records"]),
            "subtitle": f"Batch {dq_m['m3_latest_batch_id'] or 'N/A'}",
            "accent": PALETTE["navy"],
        },
    ],
    columns_per_row=5,
)

m1_df = scorecard[scorecard["source_stage"] == "M1_INGESTION_DQ"].copy()
m3_df = scorecard[scorecard["source_stage"] == "M3_ETL_LOAD"].copy()

c1, c2 = st.columns([1.25, 1])
with c1:
    st.plotly_chart(dq_dimension_heatmap(m1_df), width="stretch")
with c2:
    if not rej_reasons.empty:
        top_rej = (
            rej_reasons.groupby("category", as_index=False)["count"]
            .sum()
            .sort_values("count", ascending=False)
            .head(12)
            .sort_values("count", ascending=True)
        )
        max_r = int(top_rej["count"].max()) if not top_rej.empty else 1
        fig_rej = go.Figure(
            go.Bar(
                x=top_rej["count"],
                y=top_rej["category"],
                orientation="h",
                marker_color=PALETTE["crimson"],
                text=top_rej["count"],
                textposition="outside",
                cliponaxis=False,
            )
        )
        fig_rej = _apply_theme(fig_rej, "Top 12 Quarantine Rejection Reasons (M1)", height=420)
        fig_rej.update_layout(hovermode="y unified", xaxis_title="Occurrences", margin=dict(l=20, r=36, t=54, b=46))
        fig_rej.update_xaxes(range=[0, max_r + 2])
        st.plotly_chart(fig_rej, width="stretch")
    else:
        st.info("No quarantine rejection reasons found.")

# Batch-level comparison chart (M1 vs M3 batches)
if not scorecard.empty:
    batch_agg = (
        scorecard.groupby(["source_stage", "batch_id"], as_index=False)
        .agg(
            datasets=("dataset_name", "count"),
            source_records=("source_count", "sum"),
            accepted_records=("accepted_count", "sum"),
            rejected_records=("rejected_count", "sum"),
            loaded_records=("loaded_count", "sum"),
            avg_quality_score=("overall_quality_score", "mean"),
        )
    )
    batch_agg["avg_quality_score"] = batch_agg["avg_quality_score"].round(2)
    render_table_with_download(
        batch_agg,
        "Batch-Level Quality Comparison (Member 1 & Member 3)",
        "batch_quality_comparison.csv",
        "dq_batch_cmp",
        height=230,
    )

t1, t2, t3 = st.tabs(["Full Scorecard CSV", "ETL Run Control Log", "Watermark Freshness"])
with t1:
    render_table_with_download(
        scorecard,
        "Complete Dataset × Batch Data Quality Scorecard",
        "data_quality_scorecard.csv",
        "dq_full",
        height=380,
    )
with t2:
    render_table_with_download(
        bundle.etl_runs,
        "Member 3 ETL Execution History",
        "etl_run_control_history.csv",
        "dq_etl_runs",
        height=340,
        caption=f"Latest successful load timestamp: {fresh['latest_etl_run_time'] or 'N/A'}",
    )
with t3:
    render_table_with_download(
        bundle.etl_watermarks,
        "Incremental & Full Watermark Freshness",
        "etl_watermarks.csv",
        "dq_watermarks",
        height=300,
    )
