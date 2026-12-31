"""
Mission F & H – Department Performance Scorecard & Daily Department Metrics.

Pre-aggregates every operational and financial table by `department_id`
(or `metric_date`, `department_id`) before joining so no metric or monetary
value is ever duplicated.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from src.analytics.billing_reconciliation import SUCCESSFUL_PAYMENT_STATUSES
from src.analytics.laboratory_analytics import build_lab_tat_by_department
from src.analytics.operational_metrics import (
    _to_naive_datetime,
    compute_consultation_duration_metrics,
    compute_inpatient_los_metrics,
    compute_waiting_time_metrics,
)


def build_department_scorecard(tables: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Build department-level operational, clinical, lab, billing, and inpatient scorecard."""
    depts = tables.get("department_master", pd.DataFrame()).copy()
    apt = tables.get("appointments", pd.DataFrame())
    vis = tables.get("visits", pd.DataFrame())
    lab = tables.get("lab_orders", pd.DataFrame())
    rx = tables.get("prescriptions", pd.DataFrame())
    bill = tables.get("bills", pd.DataFrame())
    pay = tables.get("payments", pd.DataFrame())
    adm = tables.get("admissions_discharge", pd.DataFrame())

    if depts.empty:
        # Derive department IDs if department_master is absent
        dept_ids = set()
        for df in (apt, vis, lab, rx, bill, adm):
            if not df.empty and "department_id" in df.columns:
                dept_ids.update(df["department_id"].dropna().astype(str))
        if not dept_ids:
            return pd.DataFrame()
        depts = pd.DataFrame({"department_id": sorted(dept_ids), "department_name": sorted(dept_ids)})

    base_cols = [
        c
        for c in ["department_id", "department_name", "building_block", "head_of_department", "bed_capacity", "status"]
        if c in depts.columns
    ]
    score = depts[base_cols].drop_duplicates(subset=["department_id"]).copy()

    # Appointments
    if not apt.empty:
        a = apt.copy()
        st = a["status"].astype(str).str.strip().str.upper()
        a["_comp"] = (st == "COMPLETED").astype(int)
        a["_canc"] = (st == "CANCELLED").astype(int)
        a["_ns"] = st.isin(["NO-SHOW", "NO SHOW", "MISSED"]).astype(int)
        a["_sched"] = st.isin(["SCHEDULED", "PENDING"]).astype(int)
        a_agg = a.groupby("department_id", as_index=False).agg(
            total_appointments=("appointment_id", "count"),
            completed_appointments=("_comp", "sum"),
            cancelled_appointments=("_canc", "sum"),
            no_show_appointments=("_ns", "sum"),
            scheduled_appointments=("_sched", "sum"),
        )
        score = score.merge(a_agg, on="department_id", how="left")

    # Visits + wait time + consultation duration
    if not vis.empty:
        _, vw = compute_waiting_time_metrics(vis, apt)
        _, vc = compute_consultation_duration_metrics(vw)
        pat_col = "canonical_patient_id" if "canonical_patient_id" in vc.columns else "patient_id"
        vc["_pid"] = vc[pat_col].fillna(vc["patient_id"])
        if not apt.empty and "status" in apt.columns:
            ast = apt[["appointment_id", "status"]].drop_duplicates(subset=["appointment_id"]).rename(columns={"status": "_apt_status"})
            vc = vc.merge(ast, on="appointment_id", how="left")
            vc["_vis_comp_apt"] = (vc["_apt_status"].astype(str).str.upper() == "COMPLETED").astype(int)
        else:
            vc["_vis_comp_apt"] = 0

        v_agg = vc.groupby("department_id", as_index=False).agg(
            total_visits=("visit_id", "count"),
            unique_patients=("_pid", "nunique"),
            visits_from_completed_appts=("_vis_comp_apt", "sum"),
            avg_wait_minutes=("wait_minutes", "mean"),
            avg_consultation_minutes=("valid_consultation_minutes", "mean"),
        )
        v_agg["avg_wait_minutes"] = v_agg["avg_wait_minutes"].round(2)
        v_agg["avg_consultation_minutes"] = v_agg["avg_consultation_minutes"].round(2)
        score = score.merge(v_agg, on="department_id", how="left")

    # Lab
    if not lab.empty:
        lab_d = build_lab_tat_by_department(lab, depts)[
            ["department_id", "total_orders", "completed_orders", "pending_orders", "avg_tat_hours"]
        ].rename(
            columns={
                "total_orders": "total_lab_orders",
                "completed_orders": "completed_lab_orders",
                "pending_orders": "pending_lab_orders",
                "avg_tat_hours": "avg_lab_tat_hours",
            }
        )
        score = score.merge(lab_d, on="department_id", how="left")

    # Prescriptions
    if not rx.empty:
        rx_agg = rx.groupby("department_id", as_index=False).agg(total_prescriptions=("prescription_id", "count"))
        score = score.merge(rx_agg, on="department_id", how="left")

    # Billing
    if not bill.empty:
        b = bill.copy()
        b["net_amount"] = pd.to_numeric(b["net_amount"], errors="coerce").fillna(0.0)
        b_agg = b.groupby("department_id", as_index=False).agg(
            total_bills=("bill_id", "count"),
            total_billed_net=("net_amount", "sum"),
        )
        b_agg["total_billed_net"] = b_agg["total_billed_net"].round(2)
        score = score.merge(b_agg, on="department_id", how="left")

    # Collections (join payment -> bill only to get bill.department_id, one-to-one on bill_id)
    if not pay.empty and not bill.empty:
        p = pay.copy()
        p["_amt"] = pd.to_numeric(p["amount_paid"], errors="coerce").fillna(0.0)
        p["_ok"] = p["status"].astype(str).str.strip().str.upper().isin(SUCCESSFUL_PAYMENT_STATUSES)
        p_ok = p[p["_ok"]].merge(
            bill[["bill_id", "department_id"]].drop_duplicates(subset=["bill_id"]),
            on="bill_id",
            how="inner",
        )
        p_agg = p_ok.groupby("department_id", as_index=False).agg(collected_amount=("_amt", "sum"))
        p_agg["collected_amount"] = p_agg["collected_amount"].round(2)
        score = score.merge(p_agg, on="department_id", how="left")

    # Admissions & discharges
    if not adm.empty:
        _, ad = compute_inpatient_los_metrics(adm)
        st = ad["status"].astype(str).str.strip().str.upper()
        ad["_disch"] = ad["discharge_datetime"].notna().astype(int)
        ad["_active"] = (st == "ADMITTED").astype(int)
        ad_agg = ad.groupby("department_id", as_index=False).agg(
            total_admissions=("admission_id", "count"),
            total_discharges=("_disch", "sum"),
            active_inpatients=("_active", "sum"),
            avg_los_days=("los_days", "mean"),
        )
        ad_agg["avg_los_days"] = ad_agg["avg_los_days"].round(2)
        score = score.merge(ad_agg, on="department_id", how="left")

    # Fill counts with 0, leave averages as NaN when unavailable
    int_cols = [
        "total_appointments",
        "completed_appointments",
        "cancelled_appointments",
        "no_show_appointments",
        "scheduled_appointments",
        "total_visits",
        "unique_patients",
        "visits_from_completed_appts",
        "total_lab_orders",
        "completed_lab_orders",
        "pending_lab_orders",
        "total_prescriptions",
        "total_bills",
        "total_admissions",
        "total_discharges",
        "active_inpatients",
    ]
    for c in int_cols:
        score[c] = score[c].fillna(0).astype(int) if c in score.columns else 0

    for c in ["total_billed_net", "collected_amount"]:
        score[c] = score[c].fillna(0.0).round(2) if c in score.columns else 0.0

    for c in ["avg_wait_minutes", "avg_consultation_minutes", "avg_lab_tat_hours", "avg_los_days"]:
        if c not in score.columns:
            score[c] = np.nan

    score["appointment_completion_pct"] = np.where(
        score["total_appointments"] > 0,
        (score["completed_appointments"] / score["total_appointments"] * 100.0).round(2),
        np.nan,
    )
    score["no_show_rate_pct"] = np.where(
        score["total_appointments"] > 0,
        (score["no_show_appointments"] / score["total_appointments"] * 100.0).round(2),
        np.nan,
    )
    score["collection_rate_pct"] = np.where(
        score["total_billed_net"] > 0,
        (score["collected_amount"] / score["total_billed_net"] * 100.0).round(2),
        np.nan,
    )

    return score.sort_values("total_visits", ascending=False).reset_index(drop=True)


def build_department_daily_metrics(tables: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Build daily hospital metrics broken down by department (metric_date x department_id)."""
    depts = tables.get("department_master", pd.DataFrame())
    apt = tables.get("appointments", pd.DataFrame())
    vis = tables.get("visits", pd.DataFrame())
    lab = tables.get("lab_orders", pd.DataFrame())
    rx = tables.get("prescriptions", pd.DataFrame())
    bill = tables.get("bills", pd.DataFrame())
    adm = tables.get("admissions_discharge", pd.DataFrame())

    keys: list[pd.DataFrame] = []
    parts: list[pd.DataFrame] = []

    if not apt.empty and "appointment_datetime" in apt.columns:
        a = apt.copy()
        a["metric_date"] = _to_naive_datetime(a["appointment_datetime"]).dt.normalize()
        a = a.dropna(subset=["metric_date", "department_id"])
        st = a["status"].astype(str).str.upper()
        a["_comp"] = (st == "COMPLETED").astype(int)
        a["_ns"] = st.isin(["NO-SHOW", "NO SHOW", "MISSED"]).astype(int)
        ga = a.groupby(["metric_date", "department_id"], as_index=False).agg(
            appointments=("appointment_id", "count"),
            completed_appointments=("_comp", "sum"),
            no_show_appointments=("_ns", "sum"),
        )
        keys.append(ga[["metric_date", "department_id"]])
        parts.append(ga)

    if not vis.empty and "visit_datetime" in vis.columns:
        _, vw = compute_waiting_time_metrics(vis, apt)
        _, vc = compute_consultation_duration_metrics(vw)
        vc["metric_date"] = _to_naive_datetime(vc["visit_datetime"]).dt.normalize()
        vc = vc.dropna(subset=["metric_date", "department_id"])
        pat_col = "canonical_patient_id" if "canonical_patient_id" in vc.columns else "patient_id"
        vc["_pid"] = vc[pat_col].fillna(vc["patient_id"])
        gv = vc.groupby(["metric_date", "department_id"], as_index=False).agg(
            visits=("visit_id", "count"),
            unique_patients=("_pid", "nunique"),
            avg_wait_minutes=("wait_minutes", "mean"),
            avg_consultation_minutes=("valid_consultation_minutes", "mean"),
        )
        gv["avg_wait_minutes"] = gv["avg_wait_minutes"].round(2)
        gv["avg_consultation_minutes"] = gv["avg_consultation_minutes"].round(2)
        keys.append(gv[["metric_date", "department_id"]])
        parts.append(gv)

    if not lab.empty and "order_datetime" in lab.columns:
        l = lab.copy()
        l["metric_date"] = _to_naive_datetime(l["order_datetime"]).dt.normalize()
        l = l.dropna(subset=["metric_date", "department_id"])
        gl = l.groupby(["metric_date", "department_id"], as_index=False).agg(lab_orders=("lab_order_id", "count"))
        keys.append(gl[["metric_date", "department_id"]])
        parts.append(gl)

    if not rx.empty and "prescribed_date" in rx.columns:
        r = rx.copy()
        r["metric_date"] = _to_naive_datetime(r["prescribed_date"]).dt.normalize()
        r = r.dropna(subset=["metric_date", "department_id"])
        gr = r.groupby(["metric_date", "department_id"], as_index=False).agg(prescriptions=("prescription_id", "count"))
        keys.append(gr[["metric_date", "department_id"]])
        parts.append(gr)

    if not adm.empty:
        if "admission_datetime" in adm.columns:
            ai = adm.copy()
            ai["metric_date"] = _to_naive_datetime(ai["admission_datetime"]).dt.normalize()
            ai = ai.dropna(subset=["metric_date", "department_id"])
            gai = ai.groupby(["metric_date", "department_id"], as_index=False).agg(admissions=("admission_id", "count"))
            keys.append(gai[["metric_date", "department_id"]])
            parts.append(gai)
        if "discharge_datetime" in adm.columns:
            ao = adm.copy()
            ao["metric_date"] = _to_naive_datetime(ao["discharge_datetime"]).dt.normalize()
            ao = ao.dropna(subset=["metric_date", "department_id"])
            gao = ao.groupby(["metric_date", "department_id"], as_index=False).agg(discharges=("admission_id", "count"))
            keys.append(gao[["metric_date", "department_id"]])
            parts.append(gao)

    if not bill.empty and "bill_date" in bill.columns:
        b = bill.copy()
        b["metric_date"] = _to_naive_datetime(b["bill_date"]).dt.normalize()
        b["net_amount"] = pd.to_numeric(b["net_amount"], errors="coerce").fillna(0.0)
        b = b.dropna(subset=["metric_date", "department_id"])
        gb = b.groupby(["metric_date", "department_id"], as_index=False).agg(billed_net_amount=("net_amount", "sum"))
        gb["billed_net_amount"] = gb["billed_net_amount"].round(2)
        keys.append(gb[["metric_date", "department_id"]])
        parts.append(gb)

    if not keys:
        return pd.DataFrame()

    spine = pd.concat(keys, ignore_index=True).drop_duplicates().reset_index(drop=True)
    for part in parts:
        spine = spine.merge(part, on=["metric_date", "department_id"], how="left")

    if not depts.empty and "department_name" in depts.columns:
        dm = depts[["department_id", "department_name"]].drop_duplicates(subset=["department_id"])
        spine = spine.merge(dm, on="department_id", how="left")
        spine["department_name"] = spine["department_name"].fillna(spine["department_id"])
    else:
        spine["department_name"] = spine["department_id"]

    count_cols = [
        "appointments",
        "completed_appointments",
        "no_show_appointments",
        "visits",
        "unique_patients",
        "lab_orders",
        "prescriptions",
        "admissions",
        "discharges",
    ]
    for c in count_cols:
        spine[c] = spine[c].fillna(0).astype(int) if c in spine.columns else 0

    spine["billed_net_amount"] = spine["billed_net_amount"].fillna(0.0).round(2) if "billed_net_amount" in spine.columns else 0.0
    for c in ["avg_wait_minutes", "avg_consultation_minutes"]:
        if c not in spine.columns:
            spine[c] = np.nan

    col_order = [
        "metric_date",
        "department_id",
        "department_name",
        "appointments",
        "completed_appointments",
        "no_show_appointments",
        "visits",
        "unique_patients",
        "avg_wait_minutes",
        "avg_consultation_minutes",
        "lab_orders",
        "prescriptions",
        "admissions",
        "discharges",
        "billed_net_amount",
    ]
    return spine[col_order].sort_values(["metric_date", "department_id"]).reset_index(drop=True)
