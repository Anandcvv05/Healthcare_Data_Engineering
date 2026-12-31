"""
Mission G – Billing and Payment Reconciliation.

Compares hospital bills (`bills.net_amount`) against aggregated successful
payment transactions (`payments` where status in {'COMPLETED', 'SUCCESS', 'SUCCESSFUL'}).

Rules:
  - Pre-aggregate payments by `bill_id` BEFORE joining to bills to prevent
    inflated billed amounts when multiple payment rows exist.
  - Failed, Pending, and Refunded transactions are NEVER counted as collected
    payments; they are reported in separate audit columns so no double-subtraction occurs.
  - Rounding tolerance of 0.01 guards against floating-point cent drift.
  - Captures UNMATCHED PAYMENT records (orphan payments without a valid bill).
  - Flags mismatches where operational `bill_status` contradicts actual payment status
    (e.g., bill marked 'Paid' while its payment attempt 'Failed' or was 'Refunded').
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

SUCCESSFUL_PAYMENT_STATUSES = frozenset({"COMPLETED", "SUCCESS", "SUCCESSFUL"})
TOLERANCE = 0.01


def build_billing_reconciliation(
    bills: pd.DataFrame,
    payments: pd.DataFrame,
    departments: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Produce bill-level reconciliation plus unmatched payment records."""
    b = bills.copy() if bills is not None else pd.DataFrame()
    p = payments.copy() if payments is not None else pd.DataFrame()

    out_cols = [
        "bill_id",
        "visit_id",
        "patient_id",
        "canonical_patient_id",
        "department_id",
        "department_name",
        "bill_date",
        "bill_status",
        "gross_billed_amount",
        "discount_amount",
        "billed_amount",
        "successful_payment_amount",
        "failed_payment_amount",
        "pending_payment_amount",
        "refunded_payment_amount",
        "outstanding_amount",
        "payment_txn_count",
        "successful_txn_count",
        "failed_txn_count",
        "reconciliation_status",
        "reconciliation_note",
    ]
    if b.empty and p.empty:
        return pd.DataFrame(columns=out_cols)

    if not p.empty:
        amt_col = "amount_paid" if "amount_paid" in p.columns else "amount"
        p["_amt"] = pd.to_numeric(p[amt_col], errors="coerce")
        p["_st"] = p["status"].astype(str).str.strip().str.upper() if "status" in p.columns else ""
        p["_is_invalid"] = p["_amt"].isna() | (p["_amt"] < 0)
        p["_is_ok"] = p["_st"].isin(SUCCESSFUL_PAYMENT_STATUSES) & (~p["_is_invalid"])
        p["_is_fail"] = (p["_st"] == "FAILED") & (~p["_is_invalid"])
        p["_is_pend"] = (p["_st"] == "PENDING") & (~p["_is_invalid"])
        p["_is_ref"] = (p["_st"] == "REFUNDED") & (~p["_is_invalid"])

        p["_ok_amt"] = np.where(p["_is_ok"], p["_amt"], 0.0)
        p["_fail_amt"] = np.where(p["_is_fail"], p["_amt"], 0.0)
        p["_pend_amt"] = np.where(p["_is_pend"], p["_amt"], 0.0)
        p["_ref_amt"] = np.where(p["_is_ref"], p["_amt"], 0.0)
        p["_ok_cnt"] = p["_is_ok"].astype(int)
        p["_fail_cnt"] = p["_is_fail"].astype(int)
        p["_pend_cnt"] = p["_is_pend"].astype(int)
        p["_ref_cnt"] = p["_is_ref"].astype(int)
        p["_inv_cnt"] = p["_is_invalid"].astype(int)

        pay_agg = (
            p.groupby("bill_id", as_index=False)
            .agg(
                payment_txn_count=("payment_id", "count"),
                successful_txn_count=("_ok_cnt", "sum"),
                failed_txn_count=("_fail_cnt", "sum"),
                pending_txn_count=("_pend_cnt", "sum"),
                refunded_txn_count=("_ref_cnt", "sum"),
                invalid_amt_count=("_inv_cnt", "sum"),
                successful_payment_amount=("_ok_amt", "sum"),
                failed_payment_amount=("_fail_amt", "sum"),
                pending_payment_amount=("_pend_amt", "sum"),
                refunded_payment_amount=("_ref_amt", "sum"),
            )
        )
    else:
        pay_agg = pd.DataFrame(
            columns=[
                "bill_id",
                "payment_txn_count",
                "successful_txn_count",
                "failed_txn_count",
                "pending_txn_count",
                "refunded_txn_count",
                "invalid_amt_count",
                "successful_payment_amount",
                "failed_payment_amount",
                "pending_payment_amount",
                "refunded_payment_amount",
            ]
        )

    parts: list[pd.DataFrame] = []
    bill_ids: set[str] = set()

    if not b.empty:
        bill_ids = set(b["bill_id"].dropna().astype(str))
        b["_net"] = pd.to_numeric(b["net_amount"], errors="coerce")
        b["_gross"] = pd.to_numeric(b["total_amount"], errors="coerce") if "total_amount" in b.columns else b["_net"]
        b["_disc"] = pd.to_numeric(b["discount_amount"], errors="coerce").fillna(0.0) if "discount_amount" in b.columns else 0.0
        merged = b.merge(pay_agg, on="bill_id", how="left")

        if departments is not None and not departments.empty and "department_id" in merged.columns:
            dm = departments[["department_id", "department_name"]].drop_duplicates(subset=["department_id"])
            merged = merged.merge(dm, on="department_id", how="left")
            merged["department_name"] = merged["department_name"].fillna(merged["department_id"])
        else:
            merged["department_name"] = merged.get("department_id", None)

        for col in [
            "payment_txn_count",
            "successful_txn_count",
            "failed_txn_count",
            "pending_txn_count",
            "refunded_txn_count",
            "invalid_amt_count",
        ]:
            merged[col] = merged[col].fillna(0).astype(int)

        for col in [
            "successful_payment_amount",
            "failed_payment_amount",
            "pending_payment_amount",
            "refunded_payment_amount",
        ]:
            merged[col] = merged[col].fillna(0.0).round(2)

        def _classify(r: pd.Series) -> tuple[str, str]:
            net = r["_net"]
            paid = r["successful_payment_amount"]
            bst = str(r.get("status", "")).strip().upper()

            if pd.isna(net) or net < 0 or r["invalid_amt_count"] > 0:
                return "INVALID AMOUNT", "NEGATIVE_OR_MISSING_AMOUNT"

            if paid <= 0.0:
                status = "UNPAID"
            elif abs(net - paid) <= TOLERANCE:
                status = "FULLY PAID"
            elif paid < net - TOLERANCE:
                status = "PARTIALLY PAID"
            else:
                status = "OVERPAID"

            notes: list[str] = []
            if bst == "CANCELLED" and paid <= 0.0:
                notes.append("CANCELLED_BILL_NO_PAYMENT")
            elif r["payment_txn_count"] == 0:
                notes.append("NO_PAYMENT_RECORD")
            elif r["successful_txn_count"] == 0:
                if r["failed_txn_count"] > 0:
                    notes.append("FAILED_PAYMENT_ONLY")
                elif r["pending_txn_count"] > 0:
                    notes.append("PENDING_PAYMENT_ONLY")
                elif r["refunded_txn_count"] > 0:
                    notes.append("REFUNDED_PAYMENT_ONLY")
            if bst == "PAID" and status != "FULLY PAID":
                notes.append("BILL_STATUS_MISMATCH_MARKED_PAID")
            elif bst == "PARTIALLY PAID" and status != "PARTIALLY PAID":
                notes.append("BILL_STATUS_MISMATCH_MARKED_PARTIAL")
            return status, "; ".join(notes) if notes else "OK"

        classified = merged.apply(_classify, axis=1)
        merged["reconciliation_status"] = [c[0] for c in classified]
        merged["reconciliation_note"] = [c[1] for c in classified]
        merged["bill_status"] = merged.get("status")
        merged["gross_billed_amount"] = merged["_gross"].round(2)
        merged["discount_amount"] = merged["_disc"].round(2)
        merged["billed_amount"] = merged["_net"].round(2)
        merged["outstanding_amount"] = (merged["_net"].fillna(0.0) - merged["successful_payment_amount"]).round(2)
        merged["canonical_patient_id"] = (
            merged["canonical_patient_id"].fillna(merged["patient_id"])
            if "canonical_patient_id" in merged.columns
            else merged["patient_id"]
        )

        for c in out_cols:
            if c not in merged.columns:
                merged[c] = None
        parts.append(merged[out_cols])

    if not p.empty:
        orphans = p[~p["bill_id"].astype(str).isin(bill_ids)].copy()
        if not orphans.empty:
            orphan_df = pd.DataFrame(
                {
                    "bill_id": orphans["bill_id"],
                    "visit_id": None,
                    "patient_id": orphans["patient_id"],
                    "canonical_patient_id": orphans["canonical_patient_id"] if "canonical_patient_id" in orphans.columns else orphans["patient_id"],
                    "department_id": None,
                    "department_name": None,
                    "bill_date": None,
                    "bill_status": None,
                    "gross_billed_amount": 0.0,
                    "discount_amount": 0.0,
                    "billed_amount": 0.0,
                    "successful_payment_amount": orphans["_ok_amt"].round(2),
                    "failed_payment_amount": orphans["_fail_amt"].round(2),
                    "pending_payment_amount": orphans["_pend_amt"].round(2),
                    "refunded_payment_amount": orphans["_ref_amt"].round(2),
                    "outstanding_amount": (-orphans["_ok_amt"]).round(2),
                    "payment_txn_count": 1,
                    "successful_txn_count": orphans["_ok_cnt"].astype(int),
                    "failed_txn_count": orphans["_fail_cnt"].astype(int),
                    "reconciliation_status": "UNMATCHED PAYMENT",
                    "reconciliation_note": "ORPHAN_PAYMENT_RECORD",
                }
            )
            parts.append(orphan_df)

    return pd.concat(parts, ignore_index=True)


def summarize_billing_reconciliation(
    recon_df: pd.DataFrame,
    payments: pd.DataFrame | None = None,
) -> dict[str, Any]:
    """Compute billing & collection summary KPIs strictly from reconciliation output."""
    if recon_df is None or recon_df.empty:
        return {
            "total_bills": 0,
            "active_bills": 0,
            "cancelled_bills": 0,
            "total_billed_amount": 0.0,
            "active_billed_amount": 0.0,
            "cancelled_billed_amount": 0.0,
            "total_successful_payments": 0.0,
            "outstanding_balance": 0.0,
            "active_outstanding_balance": 0.0,
            "fully_paid_bills": 0,
            "partially_paid_bills": 0,
            "unpaid_bills": 0,
            "overpaid_bills": 0,
            "invalid_amount_bills": 0,
            "failed_payment_txns": 0,
            "failed_payment_amount": 0.0,
            "pending_payment_amount": 0.0,
            "refunded_payment_amount": 0.0,
            "unmatched_payments": 0,
            "status_mismatch_bills": 0,
            "collection_rate_pct": None,
            "active_collection_rate_pct": None,
        }

    st = recon_df["reconciliation_status"]
    bills_only = recon_df[st != "UNMATCHED PAYMENT"].copy()
    is_cancelled = bills_only["bill_status"].astype(str).str.strip().str.upper() == "CANCELLED"
    active_only = bills_only[~is_cancelled]

    total_billed = round(float(bills_only["billed_amount"].fillna(0.0).sum()), 2)
    active_billed = round(float(active_only["billed_amount"].fillna(0.0).sum()), 2)
    cancelled_billed = round(float(bills_only.loc[is_cancelled, "billed_amount"].fillna(0.0).sum()), 2)
    total_paid = round(float(bills_only["successful_payment_amount"].fillna(0.0).sum()), 2)

    failed_txns = int(recon_df["failed_txn_count"].sum())
    if payments is not None and not payments.empty and "status" in payments.columns:
        failed_txns = int((payments["status"].astype(str).str.strip().str.upper() == "FAILED").sum())

    return {
        "total_bills": int(len(bills_only)),
        "active_bills": int(len(active_only)),
        "cancelled_bills": int(is_cancelled.sum()),
        "total_billed_amount": total_billed,
        "active_billed_amount": active_billed,
        "cancelled_billed_amount": cancelled_billed,
        "total_successful_payments": total_paid,
        "outstanding_balance": round(total_billed - total_paid, 2),
        "active_outstanding_balance": round(active_billed - total_paid, 2),
        "fully_paid_bills": int((st == "FULLY PAID").sum()),
        "partially_paid_bills": int((st == "PARTIALLY PAID").sum()),
        "unpaid_bills": int((st == "UNPAID").sum()),
        "overpaid_bills": int((st == "OVERPAID").sum()),
        "invalid_amount_bills": int((st == "INVALID AMOUNT").sum()),
        "failed_payment_txns": failed_txns,
        "failed_payment_amount": round(float(recon_df["failed_payment_amount"].sum()), 2),
        "pending_payment_amount": round(float(recon_df["pending_payment_amount"].sum()), 2),
        "refunded_payment_amount": round(float(recon_df["refunded_payment_amount"].sum()), 2),
        "unmatched_payments": int((st == "UNMATCHED PAYMENT").sum()),
        "status_mismatch_bills": int(
            recon_df["reconciliation_note"].fillna("").astype(str).str.contains("BILL_STATUS_MISMATCH").sum()
        ),
        "collection_rate_pct": round((total_paid / total_billed) * 100.0, 2) if total_billed > 0 else None,
        "active_collection_rate_pct": round((total_paid / active_billed) * 100.0, 2) if active_billed > 0 else None,
    }
