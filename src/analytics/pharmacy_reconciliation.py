"""
Mission G – Pharmacy Dispensing Reconciliation.

Compares prescribed quantities (`prescriptions`) against aggregated valid
dispensing quantities (`pharmacy_dispensing`).

Rules:
  - Pre-aggregate dispensing transactions by `prescription_id` before joining
    to avoid duplicate-row inflation when multiple dispenses occur.
  - Exclude Cancelled dispensing rows (`status == 'CANCELLED'`) from valid
    dispensed quantities while retaining counts for audit visibility.
  - Flag negative/invalid quantities explicitly instead of masking them.
  - Capture UNMATCHED DISPENSING records (orphan dispensing with no valid
    corresponding prescription).
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd


def build_pharmacy_reconciliation(
    prescriptions: pd.DataFrame,
    dispensing: pd.DataFrame,
    departments: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Produce prescription-level reconciliation plus unmatched dispensing rows."""
    rx = prescriptions.copy() if prescriptions is not None else pd.DataFrame()
    dsp = dispensing.copy() if dispensing is not None else pd.DataFrame()

    if rx.empty and dsp.empty:
        return pd.DataFrame(
            columns=[
                "prescription_id",
                "visit_id",
                "patient_id",
                "canonical_patient_id",
                "department_id",
                "department_name",
                "prescribed_medication",
                "dispensed_medication",
                "prescribed_date",
                "prescription_status",
                "quantity_prescribed",
                "dispensed_quantity",
                "quantity_variance",
                "dispense_txn_count",
                "cancelled_txn_count",
                "dispensed_cost",
                "reconciliation_status",
                "reconciliation_note",
            ]
        )

    if not dsp.empty:
        dsp["_qty"] = pd.to_numeric(dsp["quantity_dispensed"], errors="coerce")
        dsp["_cost"] = pd.to_numeric(dsp["total_cost"], errors="coerce").fillna(0.0) if "total_cost" in dsp.columns else 0.0
        dsp["_is_cancelled"] = dsp["status"].astype(str).str.strip().str.upper() == "CANCELLED"
        dsp["_is_invalid_qty"] = dsp["_qty"].isna() | (dsp["_qty"] < 0)
        dsp["_valid_qty"] = np.where((~dsp["_is_cancelled"]) & (~dsp["_is_invalid_qty"]), dsp["_qty"], 0.0)
        dsp["_valid_txn"] = (~dsp["_is_cancelled"]).astype(int)
        dsp["_cancel_txn"] = dsp["_is_cancelled"].astype(int)
        dsp["_invalid_txn"] = dsp["_is_invalid_qty"].astype(int)
        dsp["_valid_cost"] = np.where(~dsp["_is_cancelled"], dsp["_cost"], 0.0)

        dsp_agg = (
            dsp.groupby("prescription_id", as_index=False)
            .agg(
                dispensed_medication=("medication_name", lambda s: ", ".join(sorted(set(s.dropna().astype(str))))),
                dispense_txn_count=("dispense_id", "count"),
                valid_txn_count=("_valid_txn", "sum"),
                cancelled_txn_count=("_cancel_txn", "sum"),
                invalid_qty_count=("_invalid_txn", "sum"),
                dispensed_quantity=("_valid_qty", "sum"),
                dispensed_cost=("_valid_cost", "sum"),
                last_dispensed_datetime=("dispensed_datetime", "max") if "dispensed_datetime" in dsp.columns else ("dispense_id", "count"),
                dsp_patient_id=("patient_id", "first"),
                dsp_canonical_patient_id=("canonical_patient_id", "first") if "canonical_patient_id" in dsp.columns else ("patient_id", "first"),
            )
        )
    else:
        dsp_agg = pd.DataFrame(
            columns=[
                "prescription_id",
                "dispensed_medication",
                "dispense_txn_count",
                "valid_txn_count",
                "cancelled_txn_count",
                "invalid_qty_count",
                "dispensed_quantity",
                "dispensed_cost",
                "dsp_patient_id",
                "dsp_canonical_patient_id",
            ]
        )

    rows: list[pd.DataFrame] = []
    rx_ids: set[str] = set()

    if not rx.empty:
        rx_ids = set(rx["prescription_id"].dropna().astype(str))
        rx["_rx_qty"] = pd.to_numeric(rx["quantity_prescribed"], errors="coerce")
        merged = rx.merge(dsp_agg, on="prescription_id", how="left")

        if departments is not None and not departments.empty and "department_id" in merged.columns:
            dm = departments[["department_id", "department_name"]].drop_duplicates(subset=["department_id"])
            merged = merged.merge(dm, on="department_id", how="left")
            merged["department_name"] = merged["department_name"].fillna(merged["department_id"])
        else:
            merged["department_name"] = merged.get("department_id", None)

        merged["dispense_txn_count"] = merged["dispense_txn_count"].fillna(0).astype(int)
        merged["valid_txn_count"] = merged["valid_txn_count"].fillna(0).astype(int)
        merged["cancelled_txn_count"] = merged["cancelled_txn_count"].fillna(0).astype(int)
        merged["invalid_qty_count"] = merged["invalid_qty_count"].fillna(0).astype(int)
        merged["dispensed_quantity"] = merged["dispensed_quantity"].fillna(0.0)
        merged["dispensed_cost"] = merged["dispensed_cost"].fillna(0.0).round(2)

        def _classify(r: pd.Series) -> tuple[str, str]:
            rx_q = r["_rx_qty"]
            dsp_q = r["dispensed_quantity"]
            if pd.isna(rx_q) or rx_q <= 0 or r["invalid_qty_count"] > 0:
                return "INVALID QUANTITY", "NEGATIVE_OR_MISSING_QTY"
            if r["valid_txn_count"] == 0 or dsp_q == 0:
                if r["dispense_txn_count"] == 0:
                    return "NOT DISPENSED", "NO_DISPENSING_RECORD"
                if r["cancelled_txn_count"] > 0 and r["valid_txn_count"] == 0:
                    return "NOT DISPENSED", "CANCELLED_DISPENSING_ONLY"
                return "NOT DISPENSED", "ZERO_VALID_QTY_DISPENSED"

            # Determine status
            if abs(dsp_q - rx_q) < 1e-9:
                status = "FULLY DISPENSED"
            elif dsp_q < rx_q:
                status = "PARTIALLY DISPENSED"
            else:
                status = "EXCESS DISPENSED"

            notes: list[str] = []
            pm = str(r.get("medication_name", "")).strip().upper()
            dm_val = str(r.get("dispensed_medication", "")).strip().upper()
            if pm and dm_val and dm_val != pm:
                notes.append("MEDICATION_MISMATCH")
            if r["cancelled_txn_count"] > 0:
                notes.append("HAS_CANCELLED_TXN")
            return status, "; ".join(notes) if notes else "OK"

        classified = merged.apply(_classify, axis=1)
        merged["reconciliation_status"] = [c[0] for c in classified]
        merged["reconciliation_note"] = [c[1] for c in classified]
        merged["quantity_variance"] = merged["dispensed_quantity"] - merged["_rx_qty"].fillna(0.0)
        merged["prescribed_medication"] = merged["medication_name"]
        merged["prescription_status"] = merged["status"]
        merged["canonical_patient_id"] = (
            merged["canonical_patient_id"].fillna(merged["patient_id"])
            if "canonical_patient_id" in merged.columns
            else merged["patient_id"]
        )

        out_cols = [
            "prescription_id",
            "visit_id",
            "patient_id",
            "canonical_patient_id",
            "department_id",
            "department_name",
            "prescribed_medication",
            "dispensed_medication",
            "prescribed_date",
            "prescription_status",
            "quantity_prescribed",
            "dispensed_quantity",
            "quantity_variance",
            "dispense_txn_count",
            "cancelled_txn_count",
            "dispensed_cost",
            "reconciliation_status",
            "reconciliation_note",
        ]
        for c in out_cols:
            if c not in merged.columns:
                merged[c] = None
        rows.append(merged[out_cols])

    # Capture UNMATCHED DISPENSING records (orphan dispensing without valid prescription)
    if not dsp.empty:
        orphans = dsp[~dsp["prescription_id"].astype(str).isin(rx_ids)].copy()
        if not orphans.empty:
            orphan_df = pd.DataFrame(
                {
                    "prescription_id": orphans["prescription_id"],
                    "visit_id": None,
                    "patient_id": orphans["patient_id"],
                    "canonical_patient_id": orphans["canonical_patient_id"] if "canonical_patient_id" in orphans.columns else orphans["patient_id"],
                    "department_id": None,
                    "department_name": None,
                    "prescribed_medication": None,
                    "dispensed_medication": orphans["medication_name"],
                    "prescribed_date": None,
                    "prescription_status": None,
                    "quantity_prescribed": 0,
                    "dispensed_quantity": pd.to_numeric(orphans["quantity_dispensed"], errors="coerce").fillna(0.0),
                    "quantity_variance": pd.to_numeric(orphans["quantity_dispensed"], errors="coerce").fillna(0.0),
                    "dispense_txn_count": 1,
                    "cancelled_txn_count": orphans["_cancel_txn"].astype(int),
                    "dispensed_cost": orphans["_cost"].round(2),
                    "reconciliation_status": "UNMATCHED DISPENSING",
                    "reconciliation_note": "ORPHAN_DISPENSE_RECORD",
                }
            )
            rows.append(orphan_df)

    result = pd.concat(rows, ignore_index=True)
    result["quantity_prescribed"] = pd.to_numeric(result["quantity_prescribed"], errors="coerce").fillna(0).astype(int)
    result["dispensed_quantity"] = pd.to_numeric(result["dispensed_quantity"], errors="coerce").fillna(0)
    result["quantity_variance"] = pd.to_numeric(result["quantity_variance"], errors="coerce").fillna(0)
    return result


def summarize_pharmacy_reconciliation(recon_df: pd.DataFrame) -> dict[str, Any]:
    """Compute summary KPIs from build_pharmacy_reconciliation output."""
    if recon_df is None or recon_df.empty:
        return {
            "total_prescriptions": 0,
            "total_prescribed_qty": 0,
            "total_dispensed_qty": 0,
            "fully_dispensed": 0,
            "partially_dispensed": 0,
            "excess_dispensed": 0,
            "not_dispensed": 0,
            "no_dispensing_record": 0,
            "cancelled_dispensing_only": 0,
            "unmatched_dispensing": 0,
            "invalid_quantity": 0,
            "dispensing_completion_rate_pct": None,
            "unit_fulfillment_rate_pct": None,
            "total_dispensed_cost": 0.0,
        }

    st = recon_df["reconciliation_status"]
    rx_only = recon_df[st != "UNMATCHED DISPENSING"]
    total_rx = int(len(rx_only))
    total_rx_qty = float(rx_only["quantity_prescribed"].sum())
    total_dsp_qty = float(rx_only["dispensed_quantity"].sum())
    fully = int((st == "FULLY DISPENSED").sum())
    partial = int((st == "PARTIALLY DISPENSED").sum())
    excess = int((st == "EXCESS DISPENSED").sum())
    not_dsp = int((st == "NOT DISPENSED").sum())
    no_row = int((recon_df["reconciliation_note"] == "NO_DISPENSING_RECORD").sum())
    cancelled_only = int((recon_df["reconciliation_note"] == "CANCELLED_DISPENSING_ONLY").sum())
    unmatched = int((st == "UNMATCHED DISPENSING").sum())
    invalid = int((st == "INVALID QUANTITY").sum())

    return {
        "total_prescriptions": total_rx,
        "total_prescribed_qty": int(round(total_rx_qty)),
        "total_dispensed_qty": int(round(total_dsp_qty)),
        "fully_dispensed": fully,
        "partially_dispensed": partial,
        "excess_dispensed": excess,
        "not_dispensed": not_dsp,
        "no_dispensing_record": no_row,
        "cancelled_dispensing_only": cancelled_only,
        "unmatched_dispensing": unmatched,
        "invalid_quantity": invalid,
        "dispensing_completion_rate_pct": round((fully / total_rx) * 100.0, 2) if total_rx else None,
        "unit_fulfillment_rate_pct": round((total_dsp_qty / total_rx_qty) * 100.0, 2) if total_rx_qty else None,
        "total_dispensed_cost": round(float(rx_only["dispensed_cost"].sum()), 2),
    }
