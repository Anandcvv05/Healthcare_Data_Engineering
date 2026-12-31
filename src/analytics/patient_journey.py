"""
Mission E – Complete Patient Journey Analytics & Member 4 Report Generator.

Connects all 9 healthcare lifecycle stages using actual business keys and
canonical patient deduplication (`canonical_patient_id` from Member 1's
patient_identity_xref.csv / stg_* tables):

  Patient Registration -> Appointment Booking -> Hospital Visit ->
  Laboratory Orders -> Prescriptions -> Pharmacy Dispensing ->
  Billing -> Payment -> Admission & Discharge

Pre-aggregates every 1-to-many child table at the canonical patient grain
before joining so record counts and monetary amounts are never inflated.

CLI usage (generates all 5 Member 4 CSV reports in `reports/`):
  python -m src.analytics.patient_journey
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from src.analytics.billing_reconciliation import (
    SUCCESSFUL_PAYMENT_STATUSES,
    build_billing_reconciliation,
    summarize_billing_reconciliation,
)
from src.analytics.data_quality import (
    build_data_quality_scorecard,
    summarize_data_quality,
)
from src.analytics.database import BASE_DIR, load_analytics_bundle
from src.analytics.department_analytics import (
    build_department_daily_metrics,
    build_department_scorecard,
)
from src.analytics.pharmacy_reconciliation import (
    build_pharmacy_reconciliation,
    summarize_pharmacy_reconciliation,
)


def _canon_series(df: pd.DataFrame) -> pd.Series:
    if "canonical_patient_id" in df.columns:
        return df["canonical_patient_id"].fillna(df["patient_id"]).astype(str)
    return df["patient_id"].astype(str)


def build_patient_journey_detail(tables: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Build integrated canonical patient-level journey table (1 row per canonical patient)."""
    pat = tables.get("patient_master", pd.DataFrame()).copy()
    if pat.empty:
        return pd.DataFrame()

    pat["_cid"] = _canon_series(pat)
    pat["_is_primary"] = pat["_cid"].str.replace("CAN-", "", regex=False) == pat["patient_id"].astype(str)
    pat["_reg_dt"] = pd.to_datetime(pat["registered_date"], errors="coerce") if "registered_date" in pat.columns else pd.NaT

    pat_sorted = pat.sort_values(["_cid", "_is_primary", "_reg_dt"], ascending=[True, False, True])
    pat_agg = pat_sorted.groupby("_cid", as_index=False).agg(
        raw_patient_ids=("patient_id", lambda s: ", ".join(sorted(set(s.astype(str))))),
        raw_record_count=("patient_id", "nunique"),
        first_name=("first_name", "first"),
        last_name=("last_name", "first"),
        gender=("gender", "first"),
        date_of_birth=("date_of_birth", "first"),
        city=("city", "first"),
        state=("state", "first"),
        blood_group=("blood_group", "first"),
        insurance_provider=("insurance_provider", "first"),
        patient_status=("status", "first"),
        registration_date=("_reg_dt", "min"),
    ).rename(columns={"_cid": "canonical_patient_id"})
    pat_agg["patient_name"] = (
        pat_agg["first_name"].fillna("") + " " + pat_agg["last_name"].fillna("")
    ).str.strip()

    journey = pat_agg.copy()

    # Appointments
    apt = tables.get("appointments", pd.DataFrame())
    if not apt.empty:
        a = apt.copy()
        a["_cid"] = _canon_series(a)
        st = a["status"].astype(str).str.strip().str.upper()
        a["_comp"] = (st == "COMPLETED").astype(int)
        a["_canc"] = (st == "CANCELLED").astype(int)
        a["_ns"] = st.isin(["NO-SHOW", "NO SHOW", "MISSED"]).astype(int)
        a["_sched"] = st.isin(["SCHEDULED", "PENDING"]).astype(int)
        a_agg = a.groupby("_cid", as_index=False).agg(
            appointment_count=("appointment_id", "nunique"),
            completed_appointments=("_comp", "sum"),
            cancelled_appointments=("_canc", "sum"),
            no_show_appointments=("_ns", "sum"),
            scheduled_appointments=("_sched", "sum"),
            first_appointment_dt=("appointment_datetime", "min"),
            last_appointment_dt=("appointment_datetime", "max"),
        ).rename(columns={"_cid": "canonical_patient_id"})
        journey = journey.merge(a_agg, on="canonical_patient_id", how="left")

    # Visits
    vis = tables.get("visits", pd.DataFrame())
    if not vis.empty:
        v = vis.copy()
        v["_cid"] = _canon_series(v)
        v["_cm"] = pd.to_numeric(v["consultation_minutes"], errors="coerce").where(lambda s: s > 0, np.nan) if "consultation_minutes" in v.columns else np.nan
        v_agg = v.groupby("_cid", as_index=False).agg(
            visit_count=("visit_id", "nunique"),
            departments_visited=("department_id", "nunique"),
            avg_consultation_minutes=("_cm", "mean"),
            first_visit_dt=("visit_datetime", "min"),
            last_visit_dt=("visit_datetime", "max"),
        ).rename(columns={"_cid": "canonical_patient_id"})
        v_agg["avg_consultation_minutes"] = v_agg["avg_consultation_minutes"].round(2)
        journey = journey.merge(v_agg, on="canonical_patient_id", how="left")

    # Lab Orders
    lab = tables.get("lab_orders", pd.DataFrame())
    if not lab.empty:
        l = lab.copy()
        l["_cid"] = _canon_series(l)
        st = l["status"].astype(str).str.strip().str.upper()
        l["_comp"] = (st == "COMPLETED").astype(int)
        l["_pend"] = st.isin(["ORDERED", "IN-PROGRESS"]).astype(int)
        l_agg = l.groupby("_cid", as_index=False).agg(
            lab_order_count=("lab_order_id", "nunique"),
            completed_lab_count=("_comp", "sum"),
            pending_lab_count=("_pend", "sum"),
        ).rename(columns={"_cid": "canonical_patient_id"})
        journey = journey.merge(l_agg, on="canonical_patient_id", how="left")

    # Prescriptions
    rx = tables.get("prescriptions", pd.DataFrame())
    if not rx.empty:
        r = rx.copy()
        r["_cid"] = _canon_series(r)
        r["_qty"] = pd.to_numeric(r["quantity_prescribed"], errors="coerce").clip(lower=0).fillna(0)
        r_agg = r.groupby("_cid", as_index=False).agg(
            prescription_count=("prescription_id", "nunique"),
            total_prescribed_qty=("_qty", "sum"),
        ).rename(columns={"_cid": "canonical_patient_id"})
        journey = journey.merge(r_agg, on="canonical_patient_id", how="left")

    # Pharmacy Dispensing
    dsp = tables.get("pharmacy_dispensing", pd.DataFrame())
    if not dsp.empty:
        d = dsp.copy()
        d["_cid"] = _canon_series(d)
        is_valid = (d["status"].astype(str).str.strip().str.upper() != "CANCELLED") & (
            pd.to_numeric(d["quantity_dispensed"], errors="coerce").fillna(0) > 0
        )
        d["_valid_rx"] = np.where(is_valid, d["prescription_id"].astype(str), None)
        d["_valid_qty"] = np.where(is_valid, pd.to_numeric(d["quantity_dispensed"], errors="coerce").fillna(0), 0)
        d_agg = d.groupby("_cid", as_index=False).agg(
            dispense_record_count=("dispense_id", "nunique"),
            dispensed_rx_count=("_valid_rx", lambda s: s.dropna().nunique()),
            total_valid_dispensed_qty=("_valid_qty", "sum"),
        ).rename(columns={"_cid": "canonical_patient_id"})
        journey = journey.merge(d_agg, on="canonical_patient_id", how="left")

    # Bills
    bill = tables.get("bills", pd.DataFrame())
    if not bill.empty:
        b = bill.copy()
        b["_cid"] = _canon_series(b)
        b["_net"] = pd.to_numeric(b["net_amount"], errors="coerce").fillna(0.0)
        b["_active_net"] = np.where(b["status"].astype(str).str.upper() != "CANCELLED", b["_net"], 0.0)
        b_agg = b.groupby("_cid", as_index=False).agg(
            bill_count=("bill_id", "nunique"),
            total_billed_net=("_net", "sum"),
            active_billed_net=("_active_net", "sum"),
        ).rename(columns={"_cid": "canonical_patient_id"})
        journey = journey.merge(b_agg, on="canonical_patient_id", how="left")

    # Payments (successful only for collected total)
    pay = tables.get("payments", pd.DataFrame())
    if not pay.empty:
        p = pay.copy()
        p["_cid"] = _canon_series(p)
        is_ok = p["status"].astype(str).str.strip().str.upper().isin(SUCCESSFUL_PAYMENT_STATUSES)
        p["_ok_id"] = np.where(is_ok, p["payment_id"].astype(str), None)
        p["_ok_amt"] = np.where(is_ok, pd.to_numeric(p["amount_paid"], errors="coerce").fillna(0.0), 0.0)
        p_agg = p.groupby("_cid", as_index=False).agg(
            payment_attempt_count=("payment_id", "nunique"),
            successful_payment_count=("_ok_id", lambda s: s.dropna().nunique()),
            total_collected_payment=("_ok_amt", "sum"),
        ).rename(columns={"_cid": "canonical_patient_id"})
        journey = journey.merge(p_agg, on="canonical_patient_id", how="left")

    # Admissions & Discharges
    adm = tables.get("admissions_discharge", pd.DataFrame())
    if not adm.empty:
        ad = adm.copy()
        ad["_cid"] = _canon_series(ad)
        ad["_disch"] = ad["discharge_datetime"].notna().astype(int)
        ad["_active"] = (ad["status"].astype(str).str.strip().str.upper() == "ADMITTED").astype(int)
        ad_agg = ad.groupby("_cid", as_index=False).agg(
            admission_count=("admission_id", "nunique"),
            discharge_count=("_disch", "sum"),
            active_admission_count=("_active", "sum"),
        ).rename(columns={"_cid": "canonical_patient_id"})
        journey = journey.merge(ad_agg, on="canonical_patient_id", how="left")

    int_cols = [
        "appointment_count",
        "completed_appointments",
        "cancelled_appointments",
        "no_show_appointments",
        "scheduled_appointments",
        "visit_count",
        "departments_visited",
        "lab_order_count",
        "completed_lab_count",
        "pending_lab_count",
        "prescription_count",
        "total_prescribed_qty",
        "dispense_record_count",
        "dispensed_rx_count",
        "total_valid_dispensed_qty",
        "bill_count",
        "payment_attempt_count",
        "successful_payment_count",
        "admission_count",
        "discharge_count",
        "active_admission_count",
    ]
    for c in int_cols:
        journey[c] = journey[c].fillna(0).astype(int) if c in journey.columns else 0

    for c in ["total_billed_net", "active_billed_net", "total_collected_payment"]:
        journey[c] = journey[c].fillna(0.0).round(2) if c in journey.columns else 0.0

    journey["outstanding_balance"] = (journey["total_billed_net"] - journey["total_collected_payment"]).round(2)

    def _furthest_stage(r: pd.Series) -> str:
        if r["discharge_count"] > 0:
            return "Discharged"
        if r["admission_count"] > 0:
            return "Admitted"
        if r["successful_payment_count"] > 0:
            return "Payment Completed"
        if r["bill_count"] > 0:
            return "Billed"
        if r["dispensed_rx_count"] > 0:
            return "Pharmacy Dispensed"
        if r["prescription_count"] > 0:
            return "Prescribed"
        if r["lab_order_count"] > 0:
            return "Lab Ordered"
        if r["visit_count"] > 0:
            return "Visited"
        if r["appointment_count"] > 0:
            return "Appointment Booked"
        return "Registered Only"

    def _journey_status(r: pd.Series) -> tuple[str, str]:
        flags: list[str] = []
        if r["appointment_count"] == 0:
            flags.append("NO_APPOINTMENT")
            return "Incomplete - No Appointment", "; ".join(flags)
        if r["visit_count"] == 0:
            flags.append("APPT_WITHOUT_VISIT")
            return "Incomplete - No Visit", "; ".join(flags)
        if r["bill_count"] == 0:
            flags.append("UNBILLED_VISIT")
        if r["outstanding_balance"] > 0.01:
            flags.append("PENDING_BALANCE")
        if r["prescription_count"] > r["dispensed_rx_count"]:
            flags.append("PENDING_DISPENSING")
        if r["admission_count"] > r["discharge_count"]:
            flags.append("ACTIVE_INPATIENT")

        if "UNBILLED_VISIT" in flags:
            return "Incomplete - Unbilled Visit", "; ".join(flags)
        if "PENDING_BALANCE" in flags:
            return "Incomplete - Balance Pending", "; ".join(flags)
        if "PENDING_DISPENSING" in flags:
            return "Incomplete - Pending Dispensing", "; ".join(flags)
        if "ACTIVE_INPATIENT" in flags:
            return "Active - Inpatient Care", "; ".join(flags)
        return "Complete", "NONE"

    journey["furthest_journey_stage"] = journey.apply(_furthest_stage, axis=1)
    st_flags = journey.apply(_journey_status, axis=1)
    journey["journey_status"] = [s[0] for s in st_flags]
    journey["gap_flags"] = [s[1] for s in st_flags]
    journey["is_complete_journey"] = journey["journey_status"] == "Complete"
    journey["has_multiple_appointments"] = journey["appointment_count"] > 1
    journey["has_repeat_visits"] = journey["visit_count"] > 1

    return journey.sort_values("canonical_patient_id").reset_index(drop=True)


def build_journey_stage_funnel(tables: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Return canonical patient reach and transaction volume at each of the 9 lifecycle stages."""
    stages_def = [
        ("1. Patient Registration", "patient_master", "patient_id"),
        ("2. Appointment Booking", "appointments", "appointment_id"),
        ("3. Hospital Visit", "visits", "visit_id"),
        ("4. Laboratory Orders", "lab_orders", "lab_order_id"),
        ("5. Prescriptions", "prescriptions", "prescription_id"),
        ("6. Pharmacy Dispensing", "pharmacy_dispensing", "dispense_id"),
        ("7. Billing", "bills", "bill_id"),
        ("8. Payment (Successful)", "payments", "payment_id"),
        ("9. Admission / Discharge", "admissions_discharge", "admission_id"),
    ]
    total_pat = 0
    rows: list[dict[str, Any]] = []
    for label, key, pk in stages_def:
        df = tables.get(key, pd.DataFrame())
        if df.empty:
            rows.append({"stage": label, "canonical_patients": 0, "record_count": 0, "pct_of_registered": 0.0})
            continue
        if key == "payments":
            df = df[df["status"].astype(str).str.strip().str.upper().isin(SUCCESSFUL_PAYMENT_STATUSES)]
        elif key == "pharmacy_dispensing":
            df = df[
                (df["status"].astype(str).str.strip().str.upper() != "CANCELLED")
                & (pd.to_numeric(df["quantity_dispensed"], errors="coerce").fillna(0) > 0)
            ]
        c_patients = int(_canon_series(df).nunique()) if not df.empty else 0
        rec_count = int(df[pk].nunique()) if not df.empty and pk in df.columns else int(len(df))
        if key == "patient_master":
            total_pat = c_patients
        pct = round((c_patients / total_pat) * 100.0, 2) if total_pat > 0 else 0.0
        rows.append(
            {
                "stage": label,
                "canonical_patients": c_patients,
                "record_count": rec_count,
                "pct_of_registered": pct,
            }
        )
    return pd.DataFrame(rows)


def build_journey_gaps(
    tables: dict[str, pd.DataFrame],
    journey_df: pd.DataFrame | None = None,
) -> dict[str, Any]:
    """Identify every patient journey gap, anomaly, and unmatched relationship."""
    jdf = journey_df if journey_df is not None else build_patient_journey_detail(tables)
    pat = tables.get("patient_master", pd.DataFrame())
    apt = tables.get("appointments", pd.DataFrame())
    vis = tables.get("visits", pd.DataFrame())
    lab = tables.get("lab_orders", pd.DataFrame())
    rx = tables.get("prescriptions", pd.DataFrame())
    dsp = tables.get("pharmacy_dispensing", pd.DataFrame())
    bill = tables.get("bills", pd.DataFrame())
    pay = tables.get("payments", pd.DataFrame())
    dept = tables.get("department_master", pd.DataFrame())

    # Patients with no appointments
    pat_no_apt_canon = jdf[jdf["appointment_count"] == 0].copy() if not jdf.empty else pd.DataFrame()
    raw_pat_no_apt = 0
    if not pat.empty and not apt.empty:
        raw_pat_no_apt = int((~pat["patient_id"].astype(str).isin(set(apt["patient_id"].astype(str)))).sum())

    # Appointments without visits
    apt_no_vis = pd.DataFrame()
    if not apt.empty:
        vis_apts = set(vis["appointment_id"].dropna().astype(str)) if not vis.empty else set()
        apt_no_vis = apt[~apt["appointment_id"].astype(str).isin(vis_apts)].copy()
        if not dept.empty:
            apt_no_vis = apt_no_vis.merge(
                dept[["department_id", "department_name"]].drop_duplicates("department_id"),
                on="department_id",
                how="left",
            )

    # Visits without appointments & visits with Cancelled/No-Show appointment status
    vis_no_apt = pd.DataFrame()
    vis_status_anomaly = pd.DataFrame()
    if not vis.empty:
        apt_ids = set(apt["appointment_id"].dropna().astype(str)) if not apt.empty else set()
        vis_no_apt = vis[~vis["appointment_id"].astype(str).isin(apt_ids)].copy()
        if not apt.empty:
            va = vis.merge(
                apt[["appointment_id", "status", "appointment_datetime"]].drop_duplicates("appointment_id"),
                on="appointment_id",
                how="inner",
            )
            bad_st = va["status"].astype(str).str.strip().str.upper().isin(["CANCELLED", "NO-SHOW", "NO SHOW"])
            vis_status_anomaly = va[bad_st].copy()

    # Visits without lab / rx / bill
    vis_no_lab = vis[~vis["visit_id"].astype(str).isin(set(lab["visit_id"].dropna().astype(str)))] if not vis.empty and not lab.empty else vis.copy()
    vis_no_rx = vis[~vis["visit_id"].astype(str).isin(set(rx["visit_id"].dropna().astype(str)))] if not vis.empty and not rx.empty else vis.copy()
    vis_no_bill = vis[~vis["visit_id"].astype(str).isin(set(bill["visit_id"].dropna().astype(str)))] if not vis.empty and not bill.empty else vis.copy()

    # Prescriptions without any dispensing row / unmatched dispensing
    rx_no_dsp = rx[~rx["prescription_id"].astype(str).isin(set(dsp["prescription_id"].dropna().astype(str)))] if not rx.empty and not dsp.empty else rx.copy()
    dsp_unmatched = dsp[~dsp["prescription_id"].astype(str).isin(set(rx["prescription_id"].dropna().astype(str)))] if not dsp.empty and not rx.empty else pd.DataFrame()

    # Bills without any payment / unpaid bills (incl non-successful) / unmatched payments
    bill_no_pay = bill[~bill["bill_id"].astype(str).isin(set(pay["bill_id"].dropna().astype(str)))] if not bill.empty and not pay.empty else bill.copy()
    pay_unmatched = pay[~pay["bill_id"].astype(str).isin(set(bill["bill_id"].dropna().astype(str)))] if not pay.empty and not bill.empty else pd.DataFrame()

    repeat_visitors = jdf[jdf["has_repeat_visits"]].copy() if not jdf.empty else pd.DataFrame()
    multi_appt = jdf[jdf["has_multiple_appointments"]].copy() if not jdf.empty else pd.DataFrame()
    incomplete = jdf[~jdf["is_complete_journey"]].copy() if not jdf.empty else pd.DataFrame()

    summary_rows = [
        {"gap_type": "Canonical patients with no appointments", "count": int(len(pat_no_apt_canon))},
        {"gap_type": "Raw patient_id records with no appointments", "count": raw_pat_no_apt},
        {"gap_type": "Appointments without visits", "count": int(len(apt_no_vis))},
        {
            "gap_type": "Completed appointments without visits (anomaly)",
            "count": int((apt_no_vis["status"].astype(str).str.upper() == "COMPLETED").sum()) if not apt_no_vis.empty else 0,
        },
        {"gap_type": "Visits without appointments", "count": int(len(vis_no_apt))},
        {"gap_type": "Visits linked to Cancelled/No-Show appointments", "count": int(len(vis_status_anomaly))},
        {"gap_type": "Visits without laboratory orders", "count": int(len(vis_no_lab))},
        {"gap_type": "Visits without prescriptions", "count": int(len(vis_no_rx))},
        {"gap_type": "Visits without bills", "count": int(len(vis_no_bill))},
        {"gap_type": "Prescriptions without any dispensing row", "count": int(len(rx_no_dsp))},
        {"gap_type": "Unmatched pharmacy dispensing records", "count": int(len(dsp_unmatched))},
        {"gap_type": "Bills without any payment transaction", "count": int(len(bill_no_pay))},
        {"gap_type": "Unmatched payment records", "count": int(len(pay_unmatched))},
        {"gap_type": "Canonical patients with multiple appointments", "count": int(len(multi_appt))},
        {"gap_type": "Canonical patients with repeated visits", "count": int(len(repeat_visitors))},
        {"gap_type": "Incomplete patient journeys", "count": int(len(incomplete))},
    ]

    return {
        "summary_df": pd.DataFrame(summary_rows),
        "patients_no_appointments": pat_no_apt_canon,
        "appointments_without_visits": apt_no_vis,
        "visits_without_appointments": vis_no_apt,
        "visits_cancelled_or_noshow_appt": vis_status_anomaly,
        "visits_without_labs": vis_no_lab,
        "visits_without_prescriptions": vis_no_rx,
        "visits_without_bills": vis_no_bill,
        "prescriptions_without_dispensing": rx_no_dsp,
        "unmatched_dispensing": dsp_unmatched,
        "bills_without_payments": bill_no_pay,
        "unmatched_payments": pay_unmatched,
        "repeat_visit_patients": repeat_visitors,
        "multiple_appointment_patients": multi_appt,
        "incomplete_journeys": incomplete,
    }


def summarize_patient_journey(journey_df: pd.DataFrame) -> dict[str, Any]:
    if journey_df is None or journey_df.empty:
        return {
            "canonical_patients": 0,
            "raw_patient_records": 0,
            "duplicate_identities_merged": 0,
            "complete_journeys": 0,
            "incomplete_journeys": 0,
            "completion_rate_pct": None,
            "repeat_visit_patients": 0,
            "multi_appointment_patients": 0,
        }
    total = int(len(journey_df))
    raw_tot = int(journey_df["raw_record_count"].sum())
    complete = int(journey_df["is_complete_journey"].sum())
    return {
        "canonical_patients": total,
        "raw_patient_records": raw_tot,
        "duplicate_identities_merged": raw_tot - total,
        "complete_journeys": complete,
        "incomplete_journeys": total - complete,
        "completion_rate_pct": round((complete / total) * 100.0, 2) if total else None,
        "repeat_visit_patients": int(journey_df["has_repeat_visits"].sum()),
        "multi_appointment_patients": int(journey_df["has_multiple_appointments"].sum()),
    }


def generate_all_member4_reports(base_dir: Path = BASE_DIR, output_dir: Path | None = None) -> dict[str, Path]:
    """Generate all 5 required Member 4 CSV reports inside `reports/`."""
    out_dir = output_dir or (base_dir / "reports")
    out_dir.mkdir(parents=True, exist_ok=True)

    bundle = load_analytics_bundle(base_dir=base_dir, prefer_live_db=True)
    tables = bundle.tables

    # 1. Patient journey report
    pj_df = build_patient_journey_detail(tables)
    pj_path = out_dir / "patient_journey_report.csv"
    pj_df.to_csv(pj_path, index=False)

    # 2. Pharmacy reconciliation report
    pharm_df = build_pharmacy_reconciliation(
        tables.get("prescriptions", pd.DataFrame()),
        tables.get("pharmacy_dispensing", pd.DataFrame()),
        tables.get("department_master", pd.DataFrame()),
    )
    pharm_path = out_dir / "pharmacy_reconciliation_report.csv"
    pharm_df.to_csv(pharm_path, index=False)

    # 3. Billing reconciliation report
    bill_df = build_billing_reconciliation(
        tables.get("bills", pd.DataFrame()),
        tables.get("payments", pd.DataFrame()),
        tables.get("department_master", pd.DataFrame()),
    )
    bill_path = out_dir / "billing_reconciliation_report.csv"
    bill_df.to_csv(bill_path, index=False)

    # 4. Data quality scorecard
    dq_df = build_data_quality_scorecard(
        clean_tables=tables,
        raw_tables=bundle.raw_tables,
        dq_summary=bundle.dq_summary,
        etl_runs=bundle.etl_runs,
        dq_profiling_json=bundle.dq_profiling_json,
        base_dir=base_dir,
    )
    dq_path = out_dir / "data_quality_scorecard.csv"
    dq_df.to_csv(dq_path, index=False)

    # 5. Department daily metrics report
    dept_daily_df = build_department_daily_metrics(tables)
    dept_path = out_dir / "department_metrics.csv"
    dept_daily_df.to_csv(dept_path, index=False)

    # Also export department scorecard summary CSV for convenience
    dept_score_df = build_department_scorecard(tables)
    dept_score_path = out_dir / "department_scorecard.csv"
    dept_score_df.to_csv(dept_score_path, index=False)

    return {
        "patient_journey_report": pj_path,
        "pharmacy_reconciliation_report": pharm_path,
        "billing_reconciliation_report": bill_path,
        "data_quality_scorecard": dq_path,
        "department_metrics": dept_path,
        "department_scorecard": dept_score_path,
        "_meta": bundle.source_meta,
        "_pj_summary": summarize_patient_journey(pj_df),
        "_pharm_summary": summarize_pharmacy_reconciliation(pharm_df),
        "_bill_summary": summarize_billing_reconciliation(bill_df, tables.get("payments")),
        "_dq_summary": summarize_data_quality(dq_df, bundle.quarantine_tables),
    }


def main() -> None:
    results = generate_all_member4_reports()
    print("=== Member 4 Analytics Report Generation Complete ===")
    print(f"Data Source Mode: {results['_meta']['source_label']}")
    if results["_meta"].get("fallback_reason"):
        print(f"Fallback Reason:  {results['_meta']['fallback_reason']}")
    for key in [
        "patient_journey_report",
        "pharmacy_reconciliation_report",
        "billing_reconciliation_report",
        "data_quality_scorecard",
        "department_metrics",
        "department_scorecard",
    ]:
        p: Path = results[key]
        rows = len(pd.read_csv(p))
        print(f"  - {p.relative_to(BASE_DIR)} ({rows} rows)")
    print("\nHeadline Summaries:")
    print("  Patient Journey: ", results["_pj_summary"])
    print("  Pharmacy Recon:  ", results["_pharm_summary"])
    print("  Billing Recon:   ", results["_bill_summary"])
    print("  Data Quality:    ", results["_dq_summary"])


if __name__ == "__main__":
    main()
