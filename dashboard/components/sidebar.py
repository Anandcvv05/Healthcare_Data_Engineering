"""Shared CSS styling, cached bundle loader, connectivity card, and global sidebar filters."""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path
from typing import Any

import pandas as pd
import streamlit as st

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from src.analytics.database import AnalyticsDatasetBundle, load_analytics_bundle
from src.analytics.kpi_calculations import compute_data_freshness


CUSTOM_CSS = """
<style>
    .block-container { padding-top: 1.25rem; padding-bottom: 2rem; }
    .hc-hero {
        background: linear-gradient(120deg, #0F766E 0%, #0369A1 100%);
        color: #FFFFFF;
        padding: 1.15rem 1.5rem;
        border-radius: 12px;
        margin-bottom: 1rem;
        box-shadow: 0 2px 10px rgba(15, 118, 110, 0.16);
    }
    .hc-hero h1 { font-size: 1.45rem; font-weight: 700; margin: 0; letter-spacing: 0.02em; color: #FFFFFF; }
    .hc-hero p { font-size: 0.88rem; margin: 0.3rem 0 0 0; color: #E0F2FE; }
    .hc-kpi-card {
        background: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-radius: 10px;
        padding: 0.85rem 1rem 0.9rem 1rem;
        margin-bottom: 0.75rem;
        box-shadow: 0 1px 4px rgba(15, 23, 42, 0.04);
        min-height: 128px;
        display: flex;
        flex-direction: column;
        justify-content: space-between;
    }
    .hc-kpi-label {
        font-size: 0.74rem;
        font-weight: 600;
        text-transform: uppercase;
        letter-spacing: 0.04em;
        color: #475569;
    }
    .hc-kpi-value {
        font-size: 1.42rem;
        font-weight: 700;
        color: #0F172A;
        margin: 0.25rem 0 0.15rem 0;
        line-height: 1.2;
    }
    .hc-kpi-sub { font-size: 0.74rem; color: #64748B; }
    .hc-status-badge {
        display: inline-block;
        padding: 0.2rem 0.6rem;
        border-radius: 999px;
        font-size: 0.74rem;
        font-weight: 600;
    }
    .hc-badge-live { background: #DCFCE7; color: #166534; }
    .hc-badge-offline { background: #FEF3C7; color: #92400E; }
    .hc-note-box {
        background: #F8FAFC;
        border: 1px solid #CBD5E1;
        border-left: 4px solid #0369A1;
        border-radius: 8px;
        padding: 0.65rem 0.9rem;
        font-size: 0.82rem;
        color: #334155;
        margin-bottom: 0.8rem;
    }
    section[data-testid="stSidebar"] { background-color: #F1F5F9; }
</style>
"""


def inject_theme() -> None:
    st.markdown(CUSTOM_CSS, unsafe_allow_html=True)


def render_page_header(title: str, subtitle: str) -> None:
    st.markdown(
        f"""
        <div class="hc-hero">
            <h1>{title}</h1>
            <p>{subtitle}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


@st.cache_data(ttl=300, show_spinner="Loading healthcare warehouse datasets...")
def get_cached_bundle() -> AnalyticsDatasetBundle:
    """Cache data bundle for 5 minutes across multipage navigation."""
    return load_analytics_bundle(base_dir=REPO_ROOT, prefer_live_db=True)


def _date_bounds(bundle: AnalyticsDatasetBundle) -> tuple[date, date]:
    dates: list[pd.Timestamp] = []
    for ds, col in [
        ("appointments", "appointment_datetime"),
        ("visits", "visit_datetime"),
        ("lab_orders", "order_datetime"),
        ("lab_orders", "result_datetime"),
        ("prescriptions", "prescribed_date"),
        ("pharmacy_dispensing", "dispensed_datetime"),
        ("bills", "bill_date"),
        ("payments", "payment_datetime"),
        ("admissions_discharge", "admission_datetime"),
        ("admissions_discharge", "discharge_datetime"),
    ]:
        df = bundle.tables.get(ds)
        if df is not None and not df.empty and col in df.columns:
            ser = pd.to_datetime(df[col], errors="coerce").dropna()
            if not ser.empty:
                dates.extend([ser.min(), ser.max()])
    if not dates:
        today = date.today()
        return today, today
    return min(dates).date(), max(dates).date()


def render_sidebar_and_filters(bundle: AnalyticsDatasetBundle) -> dict[str, Any]:
    """Render sidebar connectivity status, freshness metadata, and interactive global filters."""
    fresh = compute_data_freshness(bundle)
    is_live = fresh["is_live_db"]

    with st.sidebar:
        st.markdown("### Healthcare Analytics")
        badge_cls = "hc-badge-live" if is_live else "hc-badge-offline"
        badge_txt = "LIVE DB CONNECTED" if is_live else "OFFLINE CLEAN CSV MODE"
        st.markdown(f'<span class="hc-status-badge {badge_cls}">{badge_txt}</span>', unsafe_allow_html=True)
        st.caption(fresh["source_label"])
        if not is_live and fresh.get("fallback_reason"):
            with st.expander("Database Connection Info", expanded=False):
                st.caption(
                    f"Fallback active: {fresh['fallback_reason']}\n\n"
                    "Displaying actual repository datasets from `data/clean/*.csv` "
                    "and Member 3 ETL reports from `reports/etl/`."
                )

        st.markdown("---")
        st.markdown("#### Global Filters")

        min_d, max_d = _date_bounds(bundle)
        date_range = st.date_input(
            "Activity Date Range",
            value=(min_d, max_d),
            min_value=min_d,
            max_value=max_d,
            key="global_date_range",
        )
        if isinstance(date_range, tuple) and len(date_range) == 2:
            start_date, end_date = date_range
        elif isinstance(date_range, tuple) and len(date_range) == 1:
            start_date = end_date = date_range[0]
        else:
            start_date = end_date = date_range  # type: ignore[assignment]

        dept_df = bundle.tables.get("department_master", pd.DataFrame())
        dept_options = (
            sorted(dept_df["department_name"].dropna().astype(str).unique().tolist())
            if not dept_df.empty and "department_name" in dept_df.columns
            else []
        )
        selected_depts = st.multiselect(
            "Departments",
            options=dept_options,
            default=dept_options,
            key="global_departments",
        )

        st.markdown("---")
        st.markdown("#### Data Freshness")
        st.caption(
            f"**Latest ETL Batch:** `{fresh['latest_batch_id'] or 'N/A'}`  \n"
            f"**Status:** {fresh['latest_etl_status'] or 'N/A'}  \n"
            f"**Last Run:** {fresh['latest_etl_run_time'] or 'N/A'}  \n"
            f"**Data Window:** {fresh['data_min_date'] or 'N/A'} → {fresh['data_max_date'] or 'N/A'}"
        )

        if st.button("Refresh Data Cache", width="stretch"):
            get_cached_bundle.clear()
            st.rerun()

    return {
        "start_date": pd.Timestamp(start_date),
        "end_date": pd.Timestamp(end_date) + pd.Timedelta(days=1) - pd.Timedelta(seconds=1),
        "selected_departments": selected_depts,
        "all_departments_selected": len(selected_depts) == len(dept_options),
        "freshness": fresh,
    }


def apply_global_filters(
    bundle: AnalyticsDatasetBundle,
    filters: dict[str, Any],
) -> dict[str, pd.DataFrame]:
    """Filter transactional tables by global date range and department selection."""
    tables = bundle.tables
    start_ts: pd.Timestamp = filters["start_date"]
    end_ts: pd.Timestamp = filters["end_date"]
    sel_names: list[str] = filters["selected_departments"]
    all_depts: bool = filters["all_departments_selected"]

    dept_df = tables.get("department_master", pd.DataFrame())
    if not dept_df.empty and not all_depts:
        allowed_dept_ids = set(
            dept_df.loc[dept_df["department_name"].astype(str).isin(sel_names), "department_id"].astype(str)
        )
    elif not dept_df.empty:
        allowed_dept_ids = set(dept_df["department_id"].astype(str))
    else:
        allowed_dept_ids = set()

    def _filter_df(name: str, date_col: str | None, filter_dept: bool = True) -> pd.DataFrame:
        df = tables.get(name, pd.DataFrame())
        if df is None or df.empty:
            return pd.DataFrame()
        out = df.copy()
        if filter_dept and "department_id" in out.columns and not all_depts:
            out = out[out["department_id"].astype(str).isin(allowed_dept_ids)]
        if date_col and date_col in out.columns:
            dt = pd.to_datetime(out[date_col], errors="coerce")
            out = out[(dt >= start_ts) & (dt <= end_ts)]
        return out

    filtered: dict[str, pd.DataFrame] = {
        "department_master": (
            dept_df[dept_df["department_id"].astype(str).isin(allowed_dept_ids)].copy()
            if not dept_df.empty and not all_depts
            else dept_df.copy()
        ),
        "patient_master": tables.get("patient_master", pd.DataFrame()).copy(),
        "appointments": _filter_df("appointments", "appointment_datetime", True),
        "visits": _filter_df("visits", "visit_datetime", True),
        "lab_orders": _filter_df("lab_orders", "order_datetime", True),
        "prescriptions": _filter_df("prescriptions", "prescribed_date", True),
        "bills": _filter_df("bills", "bill_date", True),
        "admissions_discharge": _filter_df("admissions_discharge", "admission_datetime", True),
    }

    # Pharmacy dispensing links to filtered prescriptions (when department filter is active)
    dsp = tables.get("pharmacy_dispensing", pd.DataFrame())
    if not dsp.empty:
        d_out = dsp.copy()
        if not all_depts:
            allowed_rx = set(filtered["prescriptions"]["prescription_id"].astype(str)) if not filtered["prescriptions"].empty else set()
            d_out = d_out[d_out["prescription_id"].astype(str).isin(allowed_rx)]
        dt = pd.to_datetime(d_out["dispensed_datetime"], errors="coerce")
        d_out = d_out[(dt >= start_ts) & (dt <= end_ts)]
        filtered["pharmacy_dispensing"] = d_out
    else:
        filtered["pharmacy_dispensing"] = pd.DataFrame()

    # Payments link to filtered bills (when department filter is active)
    pay = tables.get("payments", pd.DataFrame())
    if not pay.empty:
        p_out = pay.copy()
        if not all_depts:
            allowed_bills = set(filtered["bills"]["bill_id"].astype(str)) if not filtered["bills"].empty else set()
            p_out = p_out[p_out["bill_id"].astype(str).isin(allowed_bills)]
        dt = pd.to_datetime(p_out["payment_datetime"], errors="coerce")
        p_out = p_out[(dt >= start_ts) & (dt <= end_ts)]
        filtered["payments"] = p_out
    else:
        filtered["payments"] = pd.DataFrame()

    return filtered
