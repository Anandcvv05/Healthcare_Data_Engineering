"""Consistent Plotly visualization helpers for healthcare analytics."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

# Calm, accessible healthcare color palette
PALETTE = {
    "teal": "#0F766E",
    "teal_light": "#14B8A6",
    "blue": "#0369A1",
    "blue_light": "#38BDF8",
    "navy": "#1E3A5F",
    "emerald": "#059669",
    "amber": "#D97706",
    "crimson": "#DC2626",
    "violet": "#6D28D9",
    "slate": "#64748B",
    "grid": "#E2E8F0",
    "bg": "#FFFFFF",
    "text": "#0F172A",
}

STATUS_COLORS = {
    "Completed": PALETTE["emerald"],
    "Scheduled": PALETTE["blue"],
    "Cancelled": PALETTE["slate"],
    "No-Show": PALETTE["crimson"],
    "FULLY DISPENSED": PALETTE["emerald"],
    "PARTIALLY DISPENSED": PALETTE["amber"],
    "NOT DISPENSED": PALETTE["crimson"],
    "EXCESS DISPENSED": PALETTE["violet"],
    "UNMATCHED DISPENSING": "#991B1B",
    "FULLY PAID": PALETTE["emerald"],
    "PARTIALLY PAID": PALETTE["amber"],
    "UNPAID": PALETTE["crimson"],
    "OVERPAID": PALETTE["violet"],
    "UNMATCHED PAYMENT": "#991B1B",
    "Ordered": PALETTE["blue"],
    "In-Progress": PALETTE["amber"],
    "Complete": PALETTE["emerald"],
    "Incomplete - Balance Pending": PALETTE["amber"],
    "Incomplete - No Appointment": PALETTE["crimson"],
    "Incomplete - No Visit": "#EA580C",
    "Incomplete - Unbilled Visit": PALETTE["blue"],
    "Incomplete - Pending Dispensing": PALETTE["violet"],
    "Active - Inpatient Care": PALETTE["teal"],
}


def _apply_theme(fig: go.Figure, title: str = "", height: int = 370) -> go.Figure:
    fig.update_layout(
        title=dict(text=title, font=dict(size=14, color=PALETTE["text"]), x=0.0, xanchor="left", y=0.97),
        height=height,
        margin=dict(l=24, r=32, t=64, b=58),
        paper_bgcolor=PALETTE["bg"],
        plot_bgcolor=PALETTE["bg"],
        font=dict(family="Inter, Segoe UI, sans-serif", size=12, color=PALETTE["text"]),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.01,
            xanchor="right",
            x=1.0,
            title_text="",
            font=dict(size=11),
        ),
        hovermode="x unified",
    )
    fig.update_xaxes(showgrid=False, linecolor=PALETTE["grid"], tickfont=dict(color=PALETTE["slate"], size=11), automargin=True)
    fig.update_yaxes(gridcolor=PALETTE["grid"], zerolinecolor=PALETTE["grid"], tickfont=dict(color=PALETTE["slate"], size=11), automargin=True)
    return fig


def daily_volume_trend_chart(daily_df: pd.DataFrame) -> go.Figure:
    """Monthly trend of appointments, visits, and lab orders."""
    fig = go.Figure()
    if daily_df is None or daily_df.empty:
        return _apply_theme(fig, "Monthly Patient Activity Trend (No Data)")

    tmp = daily_df.copy()
    tmp["period"] = pd.to_datetime(tmp["metric_date"]).dt.to_period("M").dt.to_timestamp()
    agg = tmp.groupby("period", as_index=False).agg(
        appointments=("appointments", "sum"),
        visits=("visits", "sum"),
        lab_orders=("lab_orders", "sum"),
    )

    fig.add_trace(
        go.Scatter(
            x=agg["period"],
            y=agg["appointments"],
            mode="lines+markers",
            name="Appointments",
            line=dict(color=PALETTE["blue"], width=2.5),
            marker=dict(size=6),
        )
    )
    fig.add_trace(
        go.Scatter(
            x=agg["period"],
            y=agg["visits"],
            mode="lines+markers",
            name="Visits",
            line=dict(color=PALETTE["teal"], width=2.5),
            marker=dict(size=6),
        )
    )
    fig.add_trace(
        go.Scatter(
            x=agg["period"],
            y=agg["lab_orders"],
            mode="lines+markers",
            name="Lab Orders",
            line=dict(color=PALETTE["amber"], width=2, dash="dot"),
            marker=dict(size=5),
        )
    )
    return _apply_theme(fig, "Monthly Patient Volume Trend", height=360)


def department_bar_chart(
    df: pd.DataFrame,
    metric_col: str,
    title: str,
    color: str = PALETTE["teal"],
    x_label: str = "",
) -> go.Figure:
    if df is None or df.empty or metric_col not in df.columns:
        return _apply_theme(go.Figure(), f"{title} (No Data)")
    plot_df = df.dropna(subset=[metric_col]).sort_values(metric_col, ascending=True)
    max_val = float(plot_df[metric_col].max()) if not plot_df.empty else 1.0
    is_money = "billed" in metric_col or "revenue" in metric_col or "collected" in metric_col
    text_labels = [f"₹{v:,.0f}" if is_money else f"{v:,.1f}".rstrip("0").rstrip(".") for v in plot_df[metric_col]]
    fig = go.Figure(
        go.Bar(
            x=plot_df[metric_col],
            y=plot_df["department_name"],
            orientation="h",
            marker_color=color,
            text=text_labels,
            textposition="outside",
            cliponaxis=False,
        )
    )
    fig = _apply_theme(fig, title, height=360)
    fig.update_layout(hovermode="y unified", xaxis_title=x_label, yaxis_title="", margin=dict(l=20, r=42, t=54, b=46))
    fig.update_xaxes(showgrid=True, gridcolor=PALETTE["grid"], range=[0, max(max_val * 1.24, 1)])
    fig.update_yaxes(showgrid=False)
    return fig


def status_donut_chart(series: pd.Series, title: str, height: int = 360) -> go.Figure:
    if series is None or series.empty:
        return _apply_theme(go.Figure(), f"{title} (No Data)", height=height)
    vc = series.fillna("Unknown").value_counts().reset_index()
    vc.columns = ["status", "count"]
    colors = [STATUS_COLORS.get(s, PALETTE["slate"]) for s in vc["status"]]
    fig = go.Figure(
        go.Pie(
            labels=vc["status"],
            values=vc["count"],
            hole=0.56,
            marker=dict(colors=colors, line=dict(color="#FFFFFF", width=2)),
            textinfo="percent",
            textfont=dict(size=11, color="#FFFFFF"),
            hovertemplate="%{label}: %{value:,} (%{percent})<extra></extra>",
        )
    )
    fig = _apply_theme(fig, title, height=height)
    fig.update_layout(
        hovermode="closest",
        showlegend=True,
        margin=dict(l=16, r=16, t=52, b=56),
        legend=dict(orientation="h", yanchor="top", y=-0.04, xanchor="center", x=0.5, font=dict(size=11)),
    )
    return fig


def revenue_collection_trend_chart(daily_df: pd.DataFrame) -> go.Figure:
    if daily_df is None or daily_df.empty:
        return _apply_theme(go.Figure(), "Revenue vs Collections Trend (No Data)")
    tmp = daily_df.copy()
    tmp["period"] = pd.to_datetime(tmp["metric_date"]).dt.to_period("M").dt.to_timestamp()
    agg = tmp.groupby("period", as_index=False).agg(
        billed=("billed_net_amount", "sum"),
        collected=("collected_amount", "sum"),
    )
    fig = go.Figure()
    fig.add_trace(
        go.Bar(x=agg["period"], y=agg["billed"], name="Billed Net (₹)", marker_color=PALETTE["blue_light"])
    )
    fig.add_trace(
        go.Bar(x=agg["period"], y=agg["collected"], name="Collections (₹)", marker_color=PALETTE["teal"])
    )
    fig = _apply_theme(fig, "Monthly Billed Revenue vs Collections (INR)", height=360)
    fig.update_layout(barmode="group", yaxis_title="Amount (₹)")
    return fig


def journey_funnel_chart(funnel_df: pd.DataFrame) -> go.Figure:
    if funnel_df is None or funnel_df.empty:
        return _apply_theme(go.Figure(), "Patient Journey Funnel (No Data)")
    fig = go.Figure(
        go.Funnel(
            y=funnel_df["stage"],
            x=funnel_df["canonical_patients"],
            textinfo="value+percent initial",
            marker=dict(
                color=[
                    "#0F766E",
                    "#0D9488",
                    "#14B8A6",
                    "#0369A1",
                    "#0284C7",
                    "#0EA5E9",
                    "#1E40AF",
                    "#059669",
                    "#6D28D9",
                ][: len(funnel_df)]
            ),
        )
    )
    fig = _apply_theme(fig, "Canonical Patient Reach Across All 9 Journey Stages", height=440)
    fig.update_layout(hovermode="closest", margin=dict(l=20, r=24, t=54, b=24))
    return fig


def dq_dimension_heatmap(scorecard_m1: pd.DataFrame) -> go.Figure:
    if scorecard_m1 is None or scorecard_m1.empty:
        return _apply_theme(go.Figure(), "Data Quality Dimensions by Dataset (No Data)")
    dims = ["completeness_pct", "validity_pct", "uniqueness_pct", "referential_integrity_pct", "overall_quality_score"]
    labels = ["Completeness %", "Validity %", "Uniqueness %", "Ref. Integrity %", "Overall Score"]
    z = scorecard_m1[dims].to_numpy(dtype=float)
    text_vals = [
        [f"{val:.1f}%" if pd.notna(val) else "N/A" for val in row]
        for row in z
    ]
    fig = go.Figure(
        go.Heatmap(
            z=z,
            x=labels,
            y=scorecard_m1["dataset_name"],
            text=text_vals,
            texttemplate="%{text}",
            colorscale=[[0.0, "#FEE2E2"], [0.5, "#FEF3C7"], [0.85, "#CCFBF1"], [1.0, "#0F766E"]],
            zmin=80,
            zmax=100,
            colorbar=dict(title="Score"),
        )
    )
    fig = _apply_theme(fig, "Member 1 Ingestion Data Quality Dimensions by Dataset", height=420)
    fig.update_layout(hovermode="closest", margin=dict(l=24, r=20, t=54, b=50))
    return fig


def stacked_status_by_dept(df: pd.DataFrame, status_col: str, title: str) -> go.Figure:
    if df is None or df.empty or status_col not in df.columns:
        return _apply_theme(go.Figure(), f"{title} (No Data)")
    grp = df.groupby(["department_name", status_col], as_index=False).size()
    fig = px.bar(
        grp,
        x="department_name",
        y="size",
        color=status_col,
        color_discrete_map=STATUS_COLORS,
        barmode="stack",
    )
    fig = _apply_theme(fig, title, height=380)
    fig.update_layout(xaxis_title="", yaxis_title="Count", xaxis_tickangle=-25)
    return fig
