"""
Mission F – Healthcare Operational Metrics.

Handles missing timestamps, invalid negative durations, timezone-naive
normalization, and division-by-zero safely.

Schema transparency:
  - Member 3's `stg_visit` table (matching Member 1's clean CSVs) contains
    `visit_datetime` and `consultation_minutes`, NOT separate `checkin_time`,
    `consultation_start`, `consultation_end` (those exist only in Member 2's
    unaligned `sql/02_create_tables.sql`).
  - When `checkin_time` & `consultation_start` are present, true waiting time
    is computed. Otherwise, Appointment-to-Visit Waiting Time proxy
    (`visit_datetime - appointment_datetime`) is computed and explicitly tagged.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd


def _safe_pct(num: float, denom: float) -> float | None:
    if denom is None or denom == 0 or pd.isna(denom):
        return None
    return round((float(num) / float(denom)) * 100.0, 2)


def _to_naive_datetime(series: pd.Series) -> pd.Series:
    dt = pd.to_datetime(series, errors="coerce")
    if getattr(dt.dt, "tz", None) is not None:
        dt = dt.dt.tz_convert("UTC").dt.tz_localize(None)
    return dt


def compute_appointment_metrics(
    appointments: pd.DataFrame,
    visits: pd.DataFrame | None = None,
) -> dict[str, Any]:
    """Compute appointment volume, status counts, completion, no-show, and conversion rates."""
    if appointments is None or appointments.empty:
        return {
            "total_appointments": 0,
            "completed_appointments": 0,
            "cancelled_appointments": 0,
            "missed_appointments": 0,
            "pending_appointments": 0,
            "completion_rate_pct": None,
            "no_show_rate_pct": None,
            "cancellation_rate_pct": None,
            "converted_to_visit_count": 0 if visits is not None else None,
            "conversion_rate_pct": None,
        }

    statuses = appointments["status"].astype(str).str.strip().str.upper()
    total = int(len(appointments))
    completed = int((statuses == "COMPLETED").sum())
    cancelled = int((statuses == "CANCELLED").sum())
    no_show = int(statuses.isin(["NO-SHOW", "NO SHOW", "MISSED"]).sum())
    pending = int(statuses.isin(["SCHEDULED", "PENDING"]).sum())

    converted_count: int | None = None
    conversion_pct: float | None = None
    if visits is not None and not visits.empty and "appointment_id" in visits.columns:
        valid_vis_apts = set(visits["appointment_id"].dropna().astype(str))
        converted_count = int(appointments["appointment_id"].astype(str).isin(valid_vis_apts).sum())
        conversion_pct = _safe_pct(converted_count, total)
    elif visits is not None:
        converted_count = 0
        conversion_pct = _safe_pct(0, total)

    return {
        "total_appointments": total,
        "completed_appointments": completed,
        "cancelled_appointments": cancelled,
        "missed_appointments": no_show,
        "pending_appointments": pending,
        "completion_rate_pct": _safe_pct(completed, total),
        "no_show_rate_pct": _safe_pct(no_show, total),
        "cancellation_rate_pct": _safe_pct(cancelled, total),
        "converted_to_visit_count": converted_count,
        "conversion_rate_pct": conversion_pct,
    }


def compute_waiting_time_metrics(
    visits: pd.DataFrame,
    appointments: pd.DataFrame | None = None,
) -> tuple[dict[str, Any], pd.DataFrame]:
    """
    Calculate patient waiting time (minutes), excluding NULL & negative durations.
    Uses `consultation_start - checkin_time` if available; otherwise uses
    `visit_datetime - appointment_datetime` proxy and labels `metric_basis`.
    """
    if visits is None or visits.empty:
        return (
            {
                "available": False,
                "metric_basis": "unavailable",
                "unit": "minutes",
                "valid_count": 0,
                "missing_count": 0,
                "excluded_negative_count": 0,
                "avg_wait_minutes": None,
                "median_wait_minutes": None,
                "p90_wait_minutes": None,
                "min_wait_minutes": None,
                "max_wait_minutes": None,
            },
            pd.DataFrame(),
        )

    v = visits.copy()
    if {"checkin_time", "consultation_start"}.issubset(v.columns):
        start_col = _to_naive_datetime(v["checkin_time"])
        end_col = _to_naive_datetime(v["consultation_start"])
        metric_basis = "checkin_to_consultation_start"
    elif appointments is not None and not appointments.empty and "appointment_id" in appointments.columns and "appointment_datetime" in appointments.columns:
        apt_sub = appointments[["appointment_id", "appointment_datetime"]].drop_duplicates(subset=["appointment_id"])
        v = v.merge(apt_sub, on="appointment_id", how="left", suffixes=("", "_apt"))
        start_col = _to_naive_datetime(v["appointment_datetime"])
        end_col = _to_naive_datetime(v["visit_datetime"])
        metric_basis = "appointment_to_visit_proxy"
    else:
        return (
            {
                "available": False,
                "metric_basis": "missing_required_timestamps",
                "unit": "minutes",
                "valid_count": 0,
                "missing_count": int(len(v)),
                "excluded_negative_count": 0,
                "avg_wait_minutes": None,
                "median_wait_minutes": None,
                "p90_wait_minutes": None,
                "min_wait_minutes": None,
                "max_wait_minutes": None,
            },
            v,
        )

    raw_wait = (end_col - start_col).dt.total_seconds() / 60.0
    missing_count = int(raw_wait.isna().sum())
    neg_count = int((raw_wait < 0).sum())
    valid_wait = raw_wait.where(raw_wait >= 0, np.nan)
    v["wait_minutes"] = valid_wait
    v["wait_metric_basis"] = metric_basis
    clean_vals = valid_wait.dropna()

    summary = {
        "available": not clean_vals.empty,
        "metric_basis": metric_basis,
        "unit": "minutes",
        "valid_count": int(len(clean_vals)),
        "missing_count": missing_count,
        "excluded_negative_count": neg_count,
        "avg_wait_minutes": round(float(clean_vals.mean()), 2) if not clean_vals.empty else None,
        "median_wait_minutes": round(float(clean_vals.median()), 2) if not clean_vals.empty else None,
        "p90_wait_minutes": round(float(clean_vals.quantile(0.90)), 2) if not clean_vals.empty else None,
        "min_wait_minutes": round(float(clean_vals.min()), 2) if not clean_vals.empty else None,
        "max_wait_minutes": round(float(clean_vals.max()), 2) if not clean_vals.empty else None,
    }
    return summary, v


def compute_consultation_duration_metrics(visits: pd.DataFrame) -> tuple[dict[str, Any], pd.DataFrame]:
    """
    Calculate consultation duration (minutes), excluding NULL & non-positive values.
    Uses `consultation_end - consultation_start` if present, else `consultation_minutes`.
    """
    if visits is None or visits.empty:
        return (
            {
                "available": False,
                "metric_basis": "unavailable",
                "unit": "minutes",
                "valid_count": 0,
                "missing_count": 0,
                "excluded_invalid_count": 0,
                "avg_consultation_minutes": None,
                "median_consultation_minutes": None,
                "min_consultation_minutes": None,
                "max_consultation_minutes": None,
            },
            pd.DataFrame(),
        )

    v = visits.copy()
    if {"consultation_start", "consultation_end"}.issubset(v.columns):
        raw = (_to_naive_datetime(v["consultation_end"]) - _to_naive_datetime(v["consultation_start"])).dt.total_seconds() / 60.0
        basis = "consultation_end_minus_start"
    elif "consultation_minutes" in v.columns:
        raw = pd.to_numeric(v["consultation_minutes"], errors="coerce")
        basis = "consultation_minutes_column"
    else:
        return (
            {
                "available": False,
                "metric_basis": "missing_duration_columns",
                "unit": "minutes",
                "valid_count": 0,
                "missing_count": int(len(v)),
                "excluded_invalid_count": 0,
                "avg_consultation_minutes": None,
                "median_consultation_minutes": None,
                "min_consultation_minutes": None,
                "max_consultation_minutes": None,
            },
            v,
        )

    missing_count = int(raw.isna().sum())
    invalid_count = int((raw <= 0).sum())
    valid = raw.where(raw > 0, np.nan)
    v["valid_consultation_minutes"] = valid
    clean_vals = valid.dropna()

    return (
        {
            "available": not clean_vals.empty,
            "metric_basis": basis,
            "unit": "minutes",
            "valid_count": int(len(clean_vals)),
            "missing_count": missing_count,
            "excluded_invalid_count": invalid_count,
            "avg_consultation_minutes": round(float(clean_vals.mean()), 2) if not clean_vals.empty else None,
            "median_consultation_minutes": round(float(clean_vals.median()), 2) if not clean_vals.empty else None,
            "min_consultation_minutes": round(float(clean_vals.min()), 2) if not clean_vals.empty else None,
            "max_consultation_minutes": round(float(clean_vals.max()), 2) if not clean_vals.empty else None,
        },
        v,
    )


def compute_inpatient_los_metrics(admissions: pd.DataFrame) -> tuple[dict[str, Any], pd.DataFrame]:
    """Calculate inpatient Length of Stay (hours and days), excluding NULL & negative durations."""
    if admissions is None or admissions.empty:
        return (
            {
                "available": False,
                "total_admissions": 0,
                "discharged_count": 0,
                "transferred_count": 0,
                "active_admitted_count": 0,
                "cancelled_count": 0,
                "valid_los_count": 0,
                "excluded_negative_count": 0,
                "avg_los_hours": None,
                "avg_los_days": None,
                "median_los_days": None,
                "min_los_days": None,
                "max_los_days": None,
            },
            pd.DataFrame(),
        )

    adm = admissions.copy()
    admit_col = "admission_datetime" if "admission_datetime" in adm.columns else "admitted_at"
    disch_col = "discharge_datetime" if "discharge_datetime" in adm.columns else "discharged_at"
    statuses = adm["status"].astype(str).str.strip().str.upper() if "status" in adm.columns else pd.Series([""] * len(adm))

    raw_hours = (_to_naive_datetime(adm[disch_col]) - _to_naive_datetime(adm[admit_col])).dt.total_seconds() / 3600.0
    neg_count = int((raw_hours < 0).sum())
    valid_hours = raw_hours.where(raw_hours >= 0, np.nan)
    adm["los_hours"] = valid_hours
    adm["los_days"] = valid_hours / 24.0
    clean = valid_hours.dropna()

    summary = {
        "available": not clean.empty,
        "total_admissions": int(len(adm)),
        "discharged_count": int((statuses == "DISCHARGED").sum()),
        "transferred_count": int((statuses == "TRANSFERRED").sum()),
        "active_admitted_count": int((statuses == "ADMITTED").sum()),
        "cancelled_count": int((statuses == "CANCELLED").sum()),
        "valid_los_count": int(len(clean)),
        "excluded_negative_count": neg_count,
        "avg_los_hours": round(float(clean.mean()), 2) if not clean.empty else None,
        "avg_los_days": round(float(clean.mean() / 24.0), 2) if not clean.empty else None,
        "median_los_days": round(float(clean.median() / 24.0), 2) if not clean.empty else None,
        "min_los_days": round(float(clean.min() / 24.0), 2) if not clean.empty else None,
        "max_los_days": round(float(clean.max() / 24.0), 2) if not clean.empty else None,
    }
    return summary, adm


def compute_daily_hospital_metrics(tables: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Build a unified daily operational time series across all event dates."""
    apt = tables.get("appointments", pd.DataFrame())
    vis = tables.get("visits", pd.DataFrame())
    lab = tables.get("lab_orders", pd.DataFrame())
    bill = tables.get("bills", pd.DataFrame())
    pay = tables.get("payments", pd.DataFrame())
    adm = tables.get("admissions_discharge", pd.DataFrame())

    date_sets: list[pd.Series] = []
    frames: dict[str, pd.DataFrame] = {}

    if not apt.empty and "appointment_datetime" in apt.columns:
        a = apt.copy()
        a["metric_date"] = _to_naive_datetime(a["appointment_datetime"]).dt.normalize()
        a = a.dropna(subset=["metric_date"])
        date_sets.append(a["metric_date"])
        st = a["status"].astype(str).str.upper()
        a["_comp"] = (st == "COMPLETED").astype(int)
        a["_noshow"] = st.isin(["NO-SHOW", "NO SHOW", "MISSED"]).astype(int)
        a["_cancel"] = (st == "CANCELLED").astype(int)
        frames["apt"] = a.groupby("metric_date", as_index=False).agg(
            appointments=("appointment_id", "count"),
            completed_appointments=("_comp", "sum"),
            no_show_appointments=("_noshow", "sum"),
            cancelled_appointments=("_cancel", "sum"),
        )

    if not vis.empty and "visit_datetime" in vis.columns:
        _, vw = compute_waiting_time_metrics(vis, apt)
        _, vc = compute_consultation_duration_metrics(vw)
        vc["metric_date"] = _to_naive_datetime(vc["visit_datetime"]).dt.normalize()
        vc = vc.dropna(subset=["metric_date"])
        pat_col = "canonical_patient_id" if "canonical_patient_id" in vc.columns else "patient_id"
        vc["_pid"] = vc[pat_col].fillna(vc["patient_id"])
        date_sets.append(vc["metric_date"])
        frames["vis"] = vc.groupby("metric_date", as_index=False).agg(
            visits=("visit_id", "count"),
            unique_patients=("_pid", "nunique"),
            avg_wait_minutes=("wait_minutes", "mean"),
            avg_consultation_minutes=("valid_consultation_minutes", "mean"),
        )

    if not lab.empty and "order_datetime" in lab.columns:
        l = lab.copy()
        l["metric_date"] = _to_naive_datetime(l["order_datetime"]).dt.normalize()
        l = l.dropna(subset=["metric_date"])
        date_sets.append(l["metric_date"])
        frames["lab"] = l.groupby("metric_date", as_index=False).agg(lab_orders=("lab_order_id", "count"))

    if not adm.empty:
        ad = adm.copy()
        if "admission_datetime" in ad.columns:
            ad["metric_date"] = _to_naive_datetime(ad["admission_datetime"]).dt.normalize()
            ad_in = ad.dropna(subset=["metric_date"])
            date_sets.append(ad_in["metric_date"])
            frames["adm"] = ad_in.groupby("metric_date", as_index=False).agg(admissions=("admission_id", "count"))
        if "discharge_datetime" in ad.columns:
            ad["dis_date"] = _to_naive_datetime(ad["discharge_datetime"]).dt.normalize()
            ad_out = ad.dropna(subset=["dis_date"])
            date_sets.append(ad_out["dis_date"])
            frames["dis"] = ad_out.groupby("dis_date", as_index=False).agg(discharges=("admission_id", "count")).rename(columns={"dis_date": "metric_date"})

    if not bill.empty and "bill_date" in bill.columns:
        b = bill.copy()
        b["metric_date"] = _to_naive_datetime(b["bill_date"]).dt.normalize()
        b["net_amount"] = pd.to_numeric(b["net_amount"], errors="coerce").fillna(0.0)
        b = b.dropna(subset=["metric_date"])
        date_sets.append(b["metric_date"])
        frames["bill"] = b.groupby("metric_date", as_index=False).agg(
            bills_issued=("bill_id", "count"),
            billed_net_amount=("net_amount", "sum"),
        )

    if not pay.empty and "payment_datetime" in pay.columns:
        p = pay.copy()
        p["metric_date"] = _to_naive_datetime(p["payment_datetime"]).dt.normalize()
        p = p.dropna(subset=["metric_date"])
        p["amount_paid"] = pd.to_numeric(p["amount_paid"], errors="coerce").fillna(0.0)
        st = p["status"].astype(str).str.upper()
        p["_collected"] = np.where(st.isin(["COMPLETED", "SUCCESS", "SUCCESSFUL"]), p["amount_paid"], 0.0)
        p["_failed"] = np.where(st == "FAILED", p["amount_paid"], 0.0)
        date_sets.append(p["metric_date"])
        frames["pay"] = p.groupby("metric_date", as_index=False).agg(
            collected_amount=("_collected", "sum"),
            failed_payment_amount=("_failed", "sum"),
        )

    if not date_sets:
        return pd.DataFrame(
            columns=[
                "metric_date",
                "appointments",
                "completed_appointments",
                "no_show_appointments",
                "cancelled_appointments",
                "visits",
                "unique_patients",
                "avg_wait_minutes",
                "avg_consultation_minutes",
                "lab_orders",
                "admissions",
                "discharges",
                "bills_issued",
                "billed_net_amount",
                "collected_amount",
                "failed_payment_amount",
            ]
        )

    spine = pd.DataFrame({"metric_date": sorted(pd.concat(date_sets).unique())})
    for df_part in frames.values():
        spine = spine.merge(df_part, on="metric_date", how="left")

    count_cols = [
        "appointments",
        "completed_appointments",
        "no_show_appointments",
        "cancelled_appointments",
        "visits",
        "unique_patients",
        "lab_orders",
        "admissions",
        "discharges",
        "bills_issued",
    ]
    for col in count_cols:
        if col in spine.columns:
            spine[col] = spine[col].fillna(0).astype(int)
        else:
            spine[col] = 0

    money_cols = ["billed_net_amount", "collected_amount", "failed_payment_amount"]
    for col in money_cols:
        if col in spine.columns:
            spine[col] = spine[col].fillna(0.0).round(2)
        else:
            spine[col] = 0.0

    for col in ["avg_wait_minutes", "avg_consultation_minutes"]:
        if col in spine.columns:
            spine[col] = spine[col].round(2)
        else:
            spine[col] = np.nan

    return spine.sort_values("metric_date").reset_index(drop=True)
