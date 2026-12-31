"""
Mission F – Laboratory Analytics & Turnaround Time (TAT).

Calculates completed/pending/cancelled order counts, turnaround time (hours)
by test and department, SLA breaches (> sla_hours), aging pending orders
against dataset snapshot timestamp (and optional live clock), and unmatched
laboratory orders.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd


def _prepare_labs(lab_orders: pd.DataFrame, departments: pd.DataFrame | None = None) -> pd.DataFrame:
    if lab_orders is None or lab_orders.empty:
        return pd.DataFrame()
    df = lab_orders.copy()
    order_col = "order_datetime" if "order_datetime" in df.columns else "ordered_at"
    res_col = "result_datetime" if "result_datetime" in df.columns else "result_ready_at"
    df["_order_dt"] = pd.to_datetime(df[order_col], errors="coerce")
    df["_result_dt"] = pd.to_datetime(df[res_col], errors="coerce")
    raw_tat = (df["_result_dt"] - df["_order_dt"]).dt.total_seconds() / 3600.0
    df["tat_hours_raw"] = raw_tat
    df["tat_hours"] = raw_tat.where(raw_tat >= 0, np.nan)
    df["_is_negative_tat"] = raw_tat < 0
    if departments is not None and not departments.empty and "department_id" in df.columns:
        dept_map = departments[["department_id", "department_name"]].drop_duplicates(subset=["department_id"])
        df = df.merge(dept_map, on="department_id", how="left")
        df["department_name"] = df["department_name"].fillna(df["department_id"])
    elif "department_name" not in df.columns and "department_id" in df.columns:
        df["department_name"] = df["department_id"]
    return df


def analyze_laboratory(
    lab_orders: pd.DataFrame,
    departments: pd.DataFrame | None = None,
    visits: pd.DataFrame | None = None,
    patients: pd.DataFrame | None = None,
    sla_hours: float = 24.0,
) -> dict[str, Any]:
    """Return overall lab summary KPIs and enriched DataFrame."""
    df = _prepare_labs(lab_orders, departments)
    if df.empty:
        return {
            "total_orders": 0,
            "completed_orders": 0,
            "ordered_pending": 0,
            "in_progress_pending": 0,
            "pending_orders": 0,
            "cancelled_orders": 0,
            "completion_rate_pct": None,
            "avg_tat_hours": None,
            "median_tat_hours": None,
            "p90_tat_hours": None,
            "min_tat_hours": None,
            "max_tat_hours": None,
            "excluded_negative_tat_count": 0,
            "delayed_completed_count": 0,
            "pending_aged_count": 0,
            "unmatched_orders_count": 0,
            "sla_hours": sla_hours,
            "snapshot_reference_dt": None,
            "data": df,
        }

    statuses = df["status"].astype(str).str.strip().str.upper()
    total = int(len(df))
    completed = int((statuses == "COMPLETED").sum())
    ordered = int((statuses == "ORDERED").sum())
    in_prog = int((statuses == "IN-PROGRESS").sum())
    pending = ordered + in_prog
    cancelled = int((statuses == "CANCELLED").sum())

    valid_tat = df["tat_hours"].dropna()
    delayed_df, pending_aged_df, snapshot_dt = find_delayed_lab_orders(df, sla_hours=sla_hours)
    unmatched_df = find_unmatched_lab_orders(df, visits=visits, patients=patients)

    return {
        "total_orders": total,
        "completed_orders": completed,
        "ordered_pending": ordered,
        "in_progress_pending": in_prog,
        "pending_orders": pending,
        "cancelled_orders": cancelled,
        "completion_rate_pct": round((completed / total) * 100.0, 2) if total else None,
        "avg_tat_hours": round(float(valid_tat.mean()), 2) if not valid_tat.empty else None,
        "median_tat_hours": round(float(valid_tat.median()), 2) if not valid_tat.empty else None,
        "p90_tat_hours": round(float(valid_tat.quantile(0.90)), 2) if not valid_tat.empty else None,
        "min_tat_hours": round(float(valid_tat.min()), 2) if not valid_tat.empty else None,
        "max_tat_hours": round(float(valid_tat.max()), 2) if not valid_tat.empty else None,
        "excluded_negative_tat_count": int(df["_is_negative_tat"].sum()),
        "delayed_completed_count": int(len(delayed_df)),
        "pending_aged_count": int(len(pending_aged_df)),
        "unmatched_orders_count": int(len(unmatched_df)),
        "sla_hours": sla_hours,
        "snapshot_reference_dt": str(snapshot_dt) if pd.notna(snapshot_dt) else None,
        "data": df,
    }


def build_lab_tat_by_test(
    lab_orders: pd.DataFrame,
    departments: pd.DataFrame | None = None,
    sla_hours: float = 24.0,
) -> pd.DataFrame:
    df = _prepare_labs(lab_orders, departments)
    if df.empty:
        return pd.DataFrame()
    df["_is_completed"] = (df["status"].astype(str).str.upper() == "COMPLETED").astype(int)
    df["_is_delayed"] = (df["tat_hours"] > sla_hours).astype(int)
    grouped = (
        df.groupby(["test_name", "test_category"], as_index=False, dropna=False)
        .agg(
            total_orders=("lab_order_id", "count"),
            completed_orders=("_is_completed", "sum"),
            avg_tat_hours=("tat_hours", "mean"),
            median_tat_hours=("tat_hours", "median"),
            min_tat_hours=("tat_hours", "min"),
            max_tat_hours=("tat_hours", "max"),
            delayed_over_sla=("_is_delayed", "sum"),
        )
        .sort_values(["avg_tat_hours", "total_orders"], ascending=[False, False], na_position="last")
        .reset_index(drop=True)
    )
    for c in ["avg_tat_hours", "median_tat_hours", "min_tat_hours", "max_tat_hours"]:
        grouped[c] = grouped[c].round(2)
    return grouped


def build_lab_tat_by_department(
    lab_orders: pd.DataFrame,
    departments: pd.DataFrame | None = None,
    sla_hours: float = 24.0,
) -> pd.DataFrame:
    df = _prepare_labs(lab_orders, departments)
    if df.empty:
        return pd.DataFrame()
    st = df["status"].astype(str).str.upper()
    df["_completed"] = (st == "COMPLETED").astype(int)
    df["_pending"] = st.isin(["ORDERED", "IN-PROGRESS"]).astype(int)
    df["_cancelled"] = (st == "CANCELLED").astype(int)
    df["_delayed"] = (df["tat_hours"] > sla_hours).astype(int)
    grouped = (
        df.groupby(["department_id", "department_name"], as_index=False, dropna=False)
        .agg(
            total_orders=("lab_order_id", "count"),
            completed_orders=("_completed", "sum"),
            pending_orders=("_pending", "sum"),
            cancelled_orders=("_cancelled", "sum"),
            avg_tat_hours=("tat_hours", "mean"),
            delayed_over_sla=("_delayed", "sum"),
        )
        .sort_values("total_orders", ascending=False)
        .reset_index(drop=True)
    )
    grouped["avg_tat_hours"] = grouped["avg_tat_hours"].round(2)
    return grouped


def find_delayed_lab_orders(
    lab_orders: pd.DataFrame,
    departments: pd.DataFrame | None = None,
    sla_hours: float = 24.0,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.Timestamp | None]:
    """
    Identify:
      1. Completed orders whose turnaround time exceeded `sla_hours`.
      2. Pending ('Ordered'/'In-Progress') orders aged > `sla_hours` relative to
         the dataset snapshot timestamp (max order/result datetime).
    """
    df = lab_orders.copy() if "tat_hours" in lab_orders.columns else _prepare_labs(lab_orders, departments)
    if df.empty:
        return pd.DataFrame(), pd.DataFrame(), None

    delayed_completed = df[df["tat_hours"].notna() & (df["tat_hours"] > sla_hours)].copy()
    delayed_completed["tat_hours"] = delayed_completed["tat_hours"].round(2)
    delayed_completed = delayed_completed.sort_values("tat_hours", ascending=False).reset_index(drop=True)

    snapshot_candidates = pd.concat([df["_order_dt"], df["_result_dt"]]).dropna()
    snapshot_dt = snapshot_candidates.max() if not snapshot_candidates.empty else pd.NaT

    st = df["status"].astype(str).str.upper()
    pending_mask = st.isin(["ORDERED", "IN-PROGRESS"]) & df["_result_dt"].isna() & df["_order_dt"].notna()
    pending_aged = df[pending_mask].copy()
    if pd.notna(snapshot_dt) and not pending_aged.empty:
        pending_aged["hours_pending_at_snapshot"] = (
            (snapshot_dt - pending_aged["_order_dt"]).dt.total_seconds() / 3600.0
        ).round(2)
        pending_aged = (
            pending_aged[pending_aged["hours_pending_at_snapshot"] > sla_hours]
            .sort_values("hours_pending_at_snapshot", ascending=False)
            .reset_index(drop=True)
        )
    else:
        pending_aged["hours_pending_at_snapshot"] = np.nan

    keep_cols = [
        c
        for c in [
            "lab_order_id",
            "visit_id",
            "patient_id",
            "canonical_patient_id",
            "department_name",
            "test_name",
            "test_category",
            "order_datetime",
            "result_datetime",
            "status",
            "tat_hours",
            "hours_pending_at_snapshot",
        ]
        if c in delayed_completed.columns
    ]
    keep_pend = [
        c
        for c in [
            "lab_order_id",
            "visit_id",
            "patient_id",
            "canonical_patient_id",
            "department_name",
            "test_name",
            "test_category",
            "order_datetime",
            "status",
            "hours_pending_at_snapshot",
        ]
        if c in pending_aged.columns
    ]
    return delayed_completed[keep_cols], pending_aged[keep_pend], snapshot_dt


def find_unmatched_lab_orders(
    lab_orders: pd.DataFrame,
    visits: pd.DataFrame | None = None,
    patients: pd.DataFrame | None = None,
) -> pd.DataFrame:
    if lab_orders is None or lab_orders.empty:
        return pd.DataFrame()
    df = lab_orders.copy()
    bad = pd.Series(False, index=df.index)
    df["visit_fk_status"] = "NOT_CHECKED"
    df["patient_fk_status"] = "NOT_CHECKED"

    if visits is not None and not visits.empty and "visit_id" in df.columns:
        valid_vis = set(visits["visit_id"].dropna().astype(str))
        miss_vis = ~df["visit_id"].astype(str).isin(valid_vis)
        df["visit_fk_status"] = np.where(miss_vis, "MISSING_VISIT", "OK")
        bad |= miss_vis
    if patients is not None and not patients.empty and "patient_id" in df.columns:
        valid_pat = set(patients["patient_id"].dropna().astype(str))
        miss_pat = ~df["patient_id"].astype(str).isin(valid_pat)
        df["patient_fk_status"] = np.where(miss_pat, "MISSING_PATIENT", "OK")
        bad |= miss_pat

    cols = [
        c
        for c in [
            "lab_order_id",
            "visit_id",
            "patient_id",
            "department_id",
            "test_name",
            "order_datetime",
            "status",
            "visit_fk_status",
            "patient_fk_status",
        ]
        if c in df.columns
    ]
    return df.loc[bad, cols].reset_index(drop=True)
