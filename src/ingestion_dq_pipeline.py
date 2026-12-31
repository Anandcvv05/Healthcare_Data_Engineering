"""
Mission A & B: Healthcare Data Ingestion, Profiling & Data Quality Pipeline
Member 1 – Data Ingestion & Data Quality Engineer (Foundation)

Capabilities:
  1. Read all 10 raw CSV datasets using Python & Pandas
  2. Inspect columns, data types, and sample records
  3. Profile null values, exact duplicates, invalid IDs, statuses, and dates
  4. Standardise column names (snake_case) and dates/timestamps (ISO 8601)
  5. Resolve duplicate patient identities using deterministic matching rules
  6. Create canonical patient cross-reference table (patient_identity_xref.csv)
  7. Validate foreign-key integrity across all 10 datasets
  8. Separate Clean, Corrected, and Quarantined records (with rejection_reason)
  9. Emit source-to-target mapping (CSV + Markdown)
 10. Emit data-quality profiling report (Markdown + JSON + CSV summary)
"""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent
RAW_DIR = BASE_DIR / "data" / "raw"
CLEAN_DIR = BASE_DIR / "data" / "clean"
CORRECTED_DIR = BASE_DIR / "data" / "corrected"
QUARANTINE_DIR = BASE_DIR / "data" / "quarantine"
MAPPING_DIR = BASE_DIR / "data" / "mapping"
REPORTS_DIR = BASE_DIR / "reports"
DOCS_DIR = BASE_DIR / "docs"

RAW_FILES = [
    "department_master.csv",
    "patient_master.csv",
    "appointments.csv",
    "visits.csv",
    "lab_orders.csv",
    "prescriptions.csv",
    "pharmacy_dispensing.csv",
    "bills.csv",
    "payments.csv",
    "admissions_discharge.csv",
]

# Explicit raw-to-standard column mappings for clarity and source-to-target lineage
COLUMN_RENAME_MAP: dict[str, dict[str, str]] = {
    "department_master": {
        "Department ID": "department_id",
        "Dept Name": "department_name",
        "Building Block": "building_block",
        "Head of Dept": "head_of_department",
        "Bed Capacity": "bed_capacity",
        "Status ": "status",
        "Created Date": "created_date",
    },
    "patient_master": {
        "Patient ID": "patient_id",
        "First Name ": "first_name",
        "Last Name": "last_name",
        "Date of Birth": "date_of_birth",
        "Gender": "gender",
        "Phone Number": "phone_number",
        "Email Address": "email",
        "National ID": "national_id",
        "City": "city",
        "State": "state",
        "Blood Group": "blood_group",
        "Insurance Provider": "insurance_provider",
        "Status": "status",
        "Registered Date": "registered_date",
    },
    "appointments": {
        "Appointment ID": "appointment_id",
        "Patient_ID": "patient_id",
        "Department ID": "department_id",
        "Doctor ID": "doctor_id",
        "Appt DateTime": "appointment_datetime",
        "Appointment Type": "appointment_type",
        "Status": "status",
        "Reason for Visit": "reason_for_visit",
    },
    "visits": {
        "Visit ID": "visit_id",
        "Appointment ID": "appointment_id",
        "Patient ID": "patient_id",
        "Dept ID": "department_id",
        "Doctor ID": "doctor_id",
        "Visit DateTime": "visit_datetime",
        "Visit Type": "visit_type",
        "Diagnosis": "diagnosis",
        "ICD10 Code": "icd10_code",
        "Consultation Minutes": "consultation_minutes",
        "Chief Complaint": "chief_complaint",
    },
    "lab_orders": {
        "Lab Order ID": "lab_order_id",
        "Visit ID": "visit_id",
        "Patient ID": "patient_id",
        "Ordering Dept ID": "department_id",
        "Test Name": "test_name",
        "Test Category": "test_category",
        "Order DateTime": "order_datetime",
        "Result DateTime": "result_datetime",
        "Result Value": "result_value",
        "Status": "status",
    },
    "prescriptions": {
        "Prescription ID": "prescription_id",
        "Visit ID": "visit_id",
        "Patient ID": "patient_id",
        "Department ID": "department_id",
        "Medication Name": "medication_name",
        "Dosage Form": "dosage_form",
        "Dosage Instructions": "dosage_instructions",
        "Quantity Prescribed": "quantity_prescribed",
        "Duration Days": "duration_days",
        "Prescribed Date": "prescribed_date",
        "Status": "status",
    },
    "pharmacy_dispensing": {
        "Dispense ID": "dispense_id",
        "Prescription ID": "prescription_id",
        "Patient ID": "patient_id",
        "Medication Name": "medication_name",
        "Dispensed DateTime": "dispensed_datetime",
        "Quantity Dispensed": "quantity_dispensed",
        "Unit Price": "unit_price",
        "Total Cost": "total_cost",
        "Pharmacist ID": "pharmacist_id",
        "Status": "status",
    },
    "bills": {
        "Bill ID": "bill_id",
        "Visit ID": "visit_id",
        "Patient ID": "patient_id",
        "Department ID": "department_id",
        "Bill Date": "bill_date",
        "Consultation Fee": "consultation_fee",
        "Lab Fee": "lab_fee",
        "Pharmacy Fee": "pharmacy_fee",
        "Room Fee": "room_fee",
        "Total Amount": "total_amount",
        "Discount Amount": "discount_amount",
        "Net Amount": "net_amount",
        "Status": "status",
    },
    "payments": {
        "Payment ID": "payment_id",
        "Bill ID": "bill_id",
        "Patient ID": "patient_id",
        "Payment DateTime": "payment_datetime",
        "Amount Paid": "amount_paid",
        "Payment Method": "payment_method",
        "Transaction Ref": "transaction_ref",
        "Status": "status",
    },
    "admissions_discharge": {
        "Admission ID": "admission_id",
        "Visit ID": "visit_id",
        "Patient ID": "patient_id",
        "Department ID": "department_id",
        "Ward": "ward",
        "Bed Number": "bed_number",
        "Admission Type": "admission_type",
        "Admission DateTime": "admission_datetime",
        "Discharge DateTime": "discharge_datetime",
        "Discharge Summary": "discharge_summary",
        "Status": "status",
    },
}

ID_PATTERNS: dict[str, tuple[str, str]] = {
    "department_master": ("department_id", r"^DEPT-\d{3}$"),
    "patient_master": ("patient_id", r"^PAT-\d{4}$"),
    "appointments": ("appointment_id", r"^APT-\d{5}$"),
    "visits": ("visit_id", r"^VIS-\d{5}$"),
    "lab_orders": ("lab_order_id", r"^LAB-\d{5}$"),
    "prescriptions": ("prescription_id", r"^RX-\d{5}$"),
    "pharmacy_dispensing": ("dispense_id", r"^DSP-\d{5}$"),
    "bills": ("bill_id", r"^BIL-\d{5}$"),
    "payments": ("payment_id", r"^PAY-\d{5}$"),
    "admissions_discharge": ("admission_id", r"^ADM-\d{5}$"),
}

VALID_STATUSES: dict[str, dict[str, str]] = {
    "department_master": {"active": "Active", "inactive": "Inactive"},
    "patient_master": {"active": "Active", "inactive": "Inactive"},
    "appointments": {
        "scheduled": "Scheduled",
        "completed": "Completed",
        "cancelled": "Cancelled",
        "no-show": "No-Show",
    },
    "lab_orders": {
        "ordered": "Ordered",
        "in-progress": "In-Progress",
        "completed": "Completed",
        "cancelled": "Cancelled",
    },
    "prescriptions": {
        "active": "Active",
        "dispensed": "Dispensed",
        "cancelled": "Cancelled",
        "expired": "Expired",
    },
    "pharmacy_dispensing": {
        "dispensed": "Dispensed",
        "partial": "Partial",
        "cancelled": "Cancelled",
    },
    "bills": {
        "pending": "Pending",
        "paid": "Paid",
        "partially paid": "Partially Paid",
        "cancelled": "Cancelled",
    },
    "payments": {
        "completed": "Completed",
        "pending": "Pending",
        "failed": "Failed",
        "refunded": "Refunded",
    },
    "admissions_discharge": {
        "admitted": "Admitted",
        "discharged": "Discharged",
        "transferred": "Transferred",
        "cancelled": "Cancelled",
    },
}

VALID_VISIT_TYPES = {
    "outpatient": "Outpatient",
    "emergency": "Emergency",
    "follow-up": "Follow-Up",
    "teleconsult": "Teleconsult",
}

GENDER_MAP = {
    "male": "Male",
    "m": "Male",
    "female": "Female",
    "f": "Female",
    "other": "Other",
}

DATE_FORMATS = ["%Y-%m-%d", "%d/%m/%Y", "%Y/%m/%d", "%d-%b-%Y"]
TS_FORMATS = [
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%dT%H:%M:%S",
    "%d/%m/%Y %H:%M",
    "%Y/%m/%d %H:%M:%S",
    "%Y-%m-%d",
]


def to_snake_case(col: str) -> str:
    col = col.strip()
    col = re.sub(r"[\s\-]+", "_", col)
    col = re.sub(r"[^0-9a-zA-Z_]", "", col)
    return col.lower()


def parse_date_value(val: Any, is_timestamp: bool = False) -> tuple[str | None, bool, bool]:
    """
    Returns (standardized_value, was_corrected, is_invalid).
    Null/empty values return (None, False, False).
    """
    if pd.isna(val) or str(val).strip() == "":
        return None, False, False
    raw = str(val).strip()
    target_fmt = "%Y-%m-%d %H:%M:%S" if is_timestamp else "%Y-%m-%d"
    fmts = TS_FORMATS if is_timestamp else DATE_FORMATS
    for fmt in fmts:
        try:
            dt = datetime.strptime(raw, fmt)
            std = dt.strftime(target_fmt)
            return std, (std != raw), False
        except ValueError:
            continue
    return raw, False, True


def normalize_phone(val: Any) -> tuple[str | None, bool]:
    if pd.isna(val) or str(val).strip() == "":
        return None, False
    raw = str(val).strip()
    digits = re.sub(r"\D", "", raw)
    if digits.startswith("91") and len(digits) == 12:
        digits = digits[2:]
    return digits, (digits != raw)


class UnionFind:
    def __init__(self, items: list[str]) -> None:
        self.parent = {x: x for x in items}

    def find(self, x: str) -> str:
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a: str, b: str) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra == rb:
            return
        # Always attach lexicographically larger ID under smaller ID
        if ra < rb:
            self.parent[rb] = ra
        else:
            self.parent[ra] = rb


def resolve_patient_identities(clean_patients: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    Resolves duplicate patient identities using 3 deterministic matching rules:
      1. EXACT_NAME_DOB_PHONE (confidence 1.00)
      2. EMAIL_DOB            (confidence 0.95)
      3. PHONE_NATIONAL_ID    (confidence 0.92)
    Returns:
      - xref_df (canonical patient cross-reference table)
      - patients_with_canonical (clean patient table enriched with canonical_patient_id)
    """
    df = clean_patients.copy().sort_values(["registered_date", "patient_id"]).reset_index(drop=True)
    pids = df["patient_id"].tolist()
    uf = UnionFind(pids)

    rule_hit: dict[str, tuple[str, float]] = {}

    def record_rule(pid: str, rule: str, conf: float) -> None:
        prev = rule_hit.get(pid)
        if prev is None or conf > prev[1]:
            rule_hit[pid] = (rule, conf)

    # Rule 1: Exact normalized full_name + date_of_birth + phone_number
    df["_key_name_dob_phone"] = (
        df["first_name"].fillna("").str.lower().str.strip()
        + "|" + df["last_name"].fillna("").str.lower().str.strip()
        + "|" + df["date_of_birth"].fillna("")
        + "|" + df["phone_number"].fillna("")
    )
    for _, grp in df.groupby("_key_name_dob_phone"):
        if len(grp) > 1:
            gids = grp["patient_id"].tolist()
            primary = gids[0]
            for other in gids[1:]:
                uf.union(primary, other)
                record_rule(other, "EXACT_NAME_DOB_PHONE", 1.00)

    # Rule 2: Exact normalized email + date_of_birth (ignoring nulls)
    mask_email = df["email"].notna() & df["date_of_birth"].notna()
    df["_key_email_dob"] = (
        df["email"].fillna("").str.lower().str.strip()
        + "|" + df["date_of_birth"].fillna("")
    )
    for _, grp in df[mask_email].groupby("_key_email_dob"):
        if len(grp) > 1:
            gids = grp["patient_id"].tolist()
            primary = gids[0]
            for other in gids[1:]:
                if uf.find(primary) != uf.find(other):
                    uf.union(primary, other)
                    record_rule(other, "EMAIL_DOB", 0.95)

    # Rule 3: Exact phone_number + national_id
    mask_pn = df["phone_number"].notna() & df["national_id"].notna()
    df["_key_phone_natid"] = (
        df["phone_number"].fillna("")
        + "|" + df["national_id"].fillna("").str.upper().str.strip()
    )
    for _, grp in df[mask_pn].groupby("_key_phone_natid"):
        if len(grp) > 1:
            gids = grp["patient_id"].tolist()
            primary = gids[0]
            for other in gids[1:]:
                if uf.find(primary) != uf.find(other):
                    uf.union(primary, other)
                    record_rule(other, "PHONE_NATIONAL_ID", 0.92)

    roots = [uf.find(pid) for pid in pids]
    unique_roots = sorted(set(roots))
    root_to_canonical = {r: f"CAN-PAT-{idx:04d}" for idx, r in enumerate(unique_roots, start=1)}

    df["canonical_patient_id"] = [root_to_canonical[r] for r in roots]
    group_sizes = df.groupby("canonical_patient_id")["patient_id"].transform("count")

    xref_rows = []
    for i, row in df.iterrows():
        pid = row["patient_id"]
        root = uf.find(pid)
        is_primary = pid == root
        rule, conf = ("PRIMARY_RECORD", 1.00) if is_primary else rule_hit.get(pid, ("TRANSITIVE_MATCH", 0.90))
        xref_rows.append({
            "raw_patient_id": pid,
            "canonical_patient_id": row["canonical_patient_id"],
            "is_primary_record": is_primary,
            "duplicate_group_size": int(group_sizes.iloc[i]),
            "match_rule": rule,
            "match_confidence": conf,
            "first_name": row["first_name"],
            "last_name": row["last_name"],
            "date_of_birth": row["date_of_birth"],
            "phone_number": row["phone_number"],
            "email": row["email"],
            "national_id": row["national_id"],
            "registered_date": row["registered_date"],
        })

    xref_df = pd.DataFrame(xref_rows).sort_values(["canonical_patient_id", "raw_patient_id"]).reset_index(drop=True)
    clean_cols = [c for c in df.columns if not c.startswith("_key_")]
    return xref_df, df[clean_cols]


def inspect_raw_dataset(name: str, df: pd.DataFrame) -> dict[str, Any]:
    null_counts = {c: int(df[c].isna().sum()) for c in df.columns if df[c].isna().sum() > 0}
    total_nulls = int(df.isna().sum().sum())
    exact_dups = int(df.duplicated().sum())
    dtypes = {c: str(t) for c, t in df.dtypes.items()}
    sample_records = df.head(3).where(pd.notna(df.head(3)), None).to_dict(orient="records")
    return {
        "dataset": name,
        "raw_rows": int(len(df)),
        "raw_columns": int(len(df.columns)),
        "columns": list(df.columns),
        "dtypes": dtypes,
        "total_null_cells": total_nulls,
        "null_counts_by_column": null_counts,
        "exact_duplicate_rows": exact_dups,
        "sample_records": sample_records,
    }


def standardize_and_validate(
    name: str,
    raw_df: pd.DataFrame,
    valid_refs: dict[str, set[str]],
    lookup_dates: dict[str, dict[str, str]],
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, dict[str, int]]:
    """
    Standardizes schema, trims strings, parses dates/timestamps, normalizes statuses/gender/phone,
    deduplicates exact rows, checks IDs, statuses, dates, numeric rules, and FK integrity.

    Returns (clean_df, corrected_df, quarantined_df, stats).
    """
    df = raw_df.copy()
    rename_map = COLUMN_RENAME_MAP.get(name, {c: to_snake_case(c) for c in df.columns})
    df = df.rename(columns=rename_map)

    pk_col, pk_pattern = ID_PATTERNS[name]
    date_cols = [c for c in df.columns if c.endswith("_date") or c == "date_of_birth"]
    ts_cols = [c for c in df.columns if c.endswith("_datetime")]

    clean_rows = []
    corrected_rows = []
    quarantined_rows = []
    seen_pks: set[str] = set()
    reason_counts: dict[str, int] = {}

    def add_reason(reasons: list[str], msg: str) -> None:
        reasons.append(msg)
        reason_counts[msg] = reason_counts.get(msg, 0) + 1

    for idx, row in df.iterrows():
        rec = row.to_dict()
        reasons: list[str] = []
        corrections: list[str] = []

        # Trim whitespace on all string columns
        for col, val in list(rec.items()):
            if isinstance(val, str):
                trimmed = val.strip()
                if trimmed != val:
                    corrections.append(f"trimmed_whitespace:{col}")
                rec[col] = trimmed if trimmed != "" else None

        # Primary key validation
        pk_val = rec.get(pk_col)
        if pk_val is None or pd.isna(pk_val):
            add_reason(reasons, f"MISSING_{pk_col.upper()}")
        elif not re.match(pk_pattern, str(pk_val)):
            add_reason(reasons, f"INVALID_{pk_col.upper()}_FORMAT")
        elif str(pk_val) in seen_pks:
            add_reason(reasons, f"DUPLICATE_{pk_col.upper()}")

        # Date columns standardization & validation
        for dcol in date_cols:
            std, was_corr, is_inv = parse_date_value(rec.get(dcol), is_timestamp=False)
            if is_inv:
                add_reason(reasons, f"INVALID_DATE_FORMAT:{dcol}")
            elif was_corr:
                corrections.append(f"standardized_date:{dcol}")
            rec[dcol] = std

        # Timestamp columns standardization & validation
        for tcol in ts_cols:
            std, was_corr, is_inv = parse_date_value(rec.get(tcol), is_timestamp=True)
            if is_inv:
                add_reason(reasons, f"INVALID_TIMESTAMP_FORMAT:{tcol}")
            elif was_corr:
                corrections.append(f"standardized_timestamp:{tcol}")
            rec[tcol] = std

        # Status normalization & validation
        if name in VALID_STATUSES and "status" in rec:
            sval = rec.get("status")
            if sval is None or pd.isna(sval):
                add_reason(reasons, "MISSING_STATUS")
            else:
                low = str(sval).lower()
                if low in VALID_STATUSES[name]:
                    canonical_status = VALID_STATUSES[name][low]
                    if canonical_status != str(sval):
                        corrections.append("normalized_status_case")
                    rec["status"] = canonical_status
                else:
                    add_reason(reasons, f"INVALID_STATUS:{sval}")

        # Table-specific standardizations & business rules
        if name == "patient_master":
            if rec.get("first_name") is None or pd.isna(rec.get("first_name")):
                add_reason(reasons, "MISSING_FIRST_NAME")
            if rec.get("last_name") is None or pd.isna(rec.get("last_name")):
                add_reason(reasons, "MISSING_LAST_NAME")
            if rec.get("gender") is not None and pd.notna(rec.get("gender")):
                gkey = str(rec["gender"]).lower()
                if gkey in GENDER_MAP:
                    if GENDER_MAP[gkey] != rec["gender"]:
                        corrections.append("normalized_gender")
                    rec["gender"] = GENDER_MAP[gkey]
                else:
                    add_reason(reasons, f"INVALID_GENDER:{rec['gender']}")
            if rec.get("email") is not None and pd.notna(rec.get("email")):
                lower_email = str(rec["email"]).lower()
                if lower_email != rec["email"]:
                    corrections.append("lowercased_email")
                rec["email"] = lower_email
            phone_std, pcorr = normalize_phone(rec.get("phone_number"))
            if pcorr:
                corrections.append("normalized_phone")
            rec["phone_number"] = phone_std

        elif name == "department_master":
            bed_cap = rec.get("bed_capacity")
            if pd.notna(bed_cap) and float(bed_cap) < 0:
                add_reason(reasons, "NEGATIVE_BED_CAPACITY")

        elif name == "visits":
            vt = rec.get("visit_type")
            if vt is None or pd.isna(vt):
                add_reason(reasons, "MISSING_VISIT_TYPE")
            elif str(vt).lower() in VALID_VISIT_TYPES:
                std_vt = VALID_VISIT_TYPES[str(vt).lower()]
                if std_vt != vt:
                    corrections.append("normalized_visit_type")
                rec["visit_type"] = std_vt
            else:
                add_reason(reasons, f"INVALID_VISIT_TYPE:{vt}")
            cm = rec.get("consultation_minutes")
            if pd.notna(cm) and float(cm) <= 0:
                add_reason(reasons, "INVALID_CONSULTATION_MINUTES")

        elif name == "lab_orders":
            odt, rdt = rec.get("order_datetime"), rec.get("result_datetime")
            if odt and rdt and odt[:10] <= "2099" and rdt[:10] <= "2099":
                try:
                    if datetime.strptime(rdt, "%Y-%m-%d %H:%M:%S") < datetime.strptime(odt, "%Y-%m-%d %H:%M:%S"):
                        add_reason(reasons, "RESULT_BEFORE_ORDER_DATETIME")
                except ValueError:
                    pass

        elif name == "prescriptions":
            q = rec.get("quantity_prescribed")
            if pd.notna(q) and float(q) <= 0:
                add_reason(reasons, "NON_POSITIVE_QUANTITY_PRESCRIBED")

        elif name == "pharmacy_dispensing":
            q = rec.get("quantity_dispensed")
            tc = rec.get("total_cost")
            if pd.notna(q) and float(q) < 0:
                add_reason(reasons, "NEGATIVE_QUANTITY_DISPENSED")
            if pd.notna(tc) and float(tc) < 0:
                add_reason(reasons, "NEGATIVE_TOTAL_COST")

        elif name == "bills":
            tot = rec.get("total_amount")
            net = rec.get("net_amount")
            if pd.notna(tot) and float(tot) < 0:
                add_reason(reasons, "NEGATIVE_TOTAL_AMOUNT")
            if pd.notna(net) and float(net) < 0:
                add_reason(reasons, "NEGATIVE_NET_AMOUNT")

        elif name == "payments":
            amt = rec.get("amount_paid")
            if pd.notna(amt) and float(amt) <= 0:
                add_reason(reasons, "NON_POSITIVE_PAYMENT_AMOUNT")
            bid = rec.get("bill_id")
            pdt = rec.get("payment_datetime")
            bill_date = lookup_dates.get("bill_dates", {}).get(str(bid))
            if bill_date and pdt:
                try:
                    if datetime.strptime(pdt, "%Y-%m-%d %H:%M:%S") < datetime.strptime(bill_date, "%Y-%m-%d"):
                        add_reason(reasons, "PAYMENT_BEFORE_BILL_DATE")
                except ValueError:
                    pass

        elif name == "admissions_discharge":
            adt, ddt = rec.get("admission_datetime"), rec.get("discharge_datetime")
            if adt and ddt:
                try:
                    if datetime.strptime(ddt, "%Y-%m-%d %H:%M:%S") < datetime.strptime(adt, "%Y-%m-%d %H:%M:%S"):
                        add_reason(reasons, "DISCHARGE_BEFORE_ADMISSION_DATETIME")
                except ValueError:
                    pass

        # Foreign-key integrity checks
        fk_checks = {
            "patient_id": "patients",
            "department_id": "departments",
            "appointment_id": "appointments",
            "visit_id": "visits",
            "prescription_id": "prescriptions",
            "bill_id": "bills",
        }
        for fk_col, ref_key in fk_checks.items():
            if fk_col == pk_col or fk_col not in rec:
                continue
            ref_set = valid_refs.get(ref_key)
            if ref_set is None:
                continue
            fk_val = rec.get(fk_col)
            if fk_val is None or pd.isna(fk_val):
                add_reason(reasons, f"MISSING_FK_{fk_col.upper()}")
            elif str(fk_val) not in ref_set:
                add_reason(reasons, f"INVALID_FK_{fk_col.upper()}:{fk_val}")

        if reasons:
            q_rec = rec.copy()
            q_rec["rejection_reason"] = "; ".join(reasons)
            q_rec["source_row_number"] = int(idx) + 2  # CSV line number (1-indexed + header)
            quarantined_rows.append(q_rec)
        else:
            seen_pks.add(str(pk_val))
            clean_rows.append(rec)
            if corrections:
                c_rec = rec.copy()
                c_rec["correction_notes"] = "; ".join(corrections)
                corrected_rows.append(c_rec)

    clean_df = pd.DataFrame(clean_rows)
    corrected_df = pd.DataFrame(corrected_rows)
    quarantined_df = pd.DataFrame(quarantined_rows)
    stats = {
        "raw_rows": int(len(df)),
        "clean_rows": int(len(clean_df)),
        "corrected_rows": int(len(corrected_df)),
        "quarantined_rows": int(len(quarantined_df)),
        "rejection_reason_breakdown": reason_counts,
    }
    return clean_df, corrected_df, quarantined_df, stats


def build_source_to_target_mapping(raw_dfs: dict[str, pd.DataFrame], clean_dfs: dict[str, pd.DataFrame]) -> pd.DataFrame:
    rows = []
    for fname in RAW_FILES:
        name = fname.replace(".csv", "")
        raw_cols = list(raw_dfs[name].columns)
        rename_map = COLUMN_RENAME_MAP[name]
        clean_df = clean_dfs[name]
        for rcol in raw_cols:
            tcol = rename_map.get(rcol, to_snake_case(rcol))
            dtype = str(clean_df[tcol].dtype) if tcol in clean_df.columns else "object"
            transform = "Rename to snake_case; trim whitespace"
            if tcol.endswith("_date") or tcol == "date_of_birth":
                transform = "Rename to snake_case; standardize to ISO YYYY-MM-DD; reject invalid"
            elif tcol.endswith("_datetime"):
                transform = "Rename to snake_case; standardize to ISO YYYY-MM-DD HH:MM:SS; reject invalid"
            elif tcol == "status":
                transform = "Rename to snake_case; normalize case; validate domain list"
            elif tcol == "phone_number":
                transform = "Rename to snake_case; strip formatting to 10 digits"
            elif tcol == "email":
                transform = "Rename to snake_case; trim & lowercase"
            elif tcol == "gender":
                transform = "Rename to snake_case; map M/F/case to Male/Female/Other"
            elif tcol.endswith("_id"):
                transform = "Rename to snake_case; validate ID regex and/or FK integrity"
            rows.append({
                "source_file": f"data/raw/{fname}",
                "source_column": rcol,
                "target_table": f"clean_{name}",
                "target_file": f"data/clean/{fname}",
                "target_column": tcol,
                "target_dtype": dtype,
                "transformation_rule": transform,
            })
        if "canonical_patient_id" in clean_df.columns:
            rows.append({
                "source_file": "data/mapping/patient_identity_xref.csv",
                "source_column": "canonical_patient_id",
                "target_table": f"clean_{name}",
                "target_file": f"data/clean/{fname}",
                "target_column": "canonical_patient_id",
                "target_dtype": "object",
                "transformation_rule": "Joined via patient_id -> canonical_patient_id cross-reference table",
            })
    return pd.DataFrame(rows)


def write_mapping_markdown(mapping_df: pd.DataFrame) -> None:
    lines = [
        "# Source-to-Target Mapping",
        "",
        "Member 1 – Mission B deliverable mapping raw CSV schemas (`data/raw/`) to standardized clean datasets (`data/clean/`).",
        "",
        "| Source File | Source Column | Target Table | Target Column | Target Dtype | Transformation Rule |",
        "| :--- | :--- | :--- | :--- | :--- | :--- |",
    ]
    for _, r in mapping_df.iterrows():
        lines.append(
            f"| `{r['source_file']}` | `{r['source_column']}` | `{r['target_table']}` | "
            f"`{r['target_column']}` | `{r['target_dtype']}` | {r['transformation_rule']} |"
        )
    (DOCS_DIR / "source_to_target_mapping.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_profiling_report(
    inspections: list[dict[str, Any]],
    dq_stats: dict[str, dict[str, Any]],
    xref_df: pd.DataFrame,
) -> None:
    total_raw = sum(s["raw_rows"] for s in dq_stats.values())
    total_clean = sum(s["clean_rows"] for s in dq_stats.values())
    total_corrected = sum(s["corrected_rows"] for s in dq_stats.values())
    total_quarantined = sum(s["quarantined_rows"] for s in dq_stats.values())
    total_patients = len(xref_df)
    canonical_patients = xref_df["canonical_patient_id"].nunique()
    merged_dups = total_patients - canonical_patients

    rule_counts = xref_df["match_rule"].value_counts().to_dict()

    report_json = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "summary": {
            "total_datasets": len(dq_stats),
            "total_raw_records": total_raw,
            "total_clean_records": total_clean,
            "total_corrected_records": total_corrected,
            "total_quarantined_records": total_quarantined,
            "pass_rate_pct": round((total_clean / total_raw) * 100, 2) if total_raw else 0.0,
        },
        "patient_identity_resolution": {
            "clean_patient_records": total_patients,
            "canonical_patients": int(canonical_patients),
            "duplicate_identities_resolved": int(merged_dups),
            "match_rule_breakdown": rule_counts,
        },
        "inspections": inspections,
        "dataset_dq_metrics": dq_stats,
    }
    (REPORTS_DIR / "data_quality_profiling_report.json").write_text(
        json.dumps(report_json, indent=2), encoding="utf-8"
    )

    # CSV summary
    summary_rows = []
    insp_map = {x["dataset"]: x for x in inspections}
    for name, s in dq_stats.items():
        insp = insp_map[name]
        summary_rows.append({
            "dataset": name,
            "raw_rows": s["raw_rows"],
            "raw_columns": insp["raw_columns"],
            "null_cells_raw": insp["total_null_cells"],
            "exact_duplicates_raw": insp["exact_duplicate_rows"],
            "clean_rows": s["clean_rows"],
            "corrected_rows": s["corrected_rows"],
            "quarantined_rows": s["quarantined_rows"],
            "pass_rate_pct": round((s["clean_rows"] / s["raw_rows"]) * 100, 2) if s["raw_rows"] else 0.0,
        })
    pd.DataFrame(summary_rows).to_csv(REPORTS_DIR / "dataset_inspection_summary.csv", index=False)

    # Markdown report
    lines = [
        "# Data Quality & Profiling Report",
        "",
        "**Project:** Healthcare Operations & Patient Journey Intelligence Platform  ",
        "**Owner:** Member 1 – Data Ingestion & Data Quality Engineer (Missions A & B)  ",
        f"**Generated At:** {report_json['generated_at']}",
        "",
        "## 1. Executive Summary",
        "",
        "| Metric | Value |",
        "| :--- | ---: |",
        f"| Datasets Processed | {len(dq_stats)} |",
        f"| Total Raw Records | {total_raw} |",
        f"| Total Clean Records | {total_clean} |",
        f"| Total Corrected Records (subset of Clean) | {total_corrected} |",
        f"| Total Quarantined Records | {total_quarantined} |",
        f"| Overall Quality Pass Rate | {report_json['summary']['pass_rate_pct']}% |",
        "",
        "## 2. Dataset-Level Profiling & DQ Metrics",
        "",
        "| Dataset | Raw Rows | Cols | Null Cells (Raw) | Exact Dups (Raw) | Clean | Corrected | Quarantined | Pass Rate |",
        "| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for r in summary_rows:
        lines.append(
            f"| `{r['dataset']}` | {r['raw_rows']} | {r['raw_columns']} | {r['null_cells_raw']} | "
            f"{r['exact_duplicates_raw']} | {r['clean_rows']} | {r['corrected_rows']} | "
            f"{r['quarantined_rows']} | {r['pass_rate_pct']}% |"
        )

    lines.extend([
        "",
        "## 3. Canonical Patient Identity Resolution",
        "",
        f"- **Valid Patient Records Analyzed:** {total_patients}",
        f"- **Unique Canonical Patients Created:** {canonical_patients}",
        f"- **Duplicate Identities Resolved & Linked:** {merged_dups}",
        "- **Cross-Reference File:** `data/mapping/patient_identity_xref.csv`",
        "",
        "| Match Rule | Confidence | Record Count |",
        "| :--- | :---: | ---: |",
    ])
    conf_map = {
        "PRIMARY_RECORD": "1.00",
        "EXACT_NAME_DOB_PHONE": "1.00",
        "EMAIL_DOB": "0.95",
        "PHONE_NATIONAL_ID": "0.92",
        "TRANSITIVE_MATCH": "0.90",
    }
    for rule, cnt in rule_counts.items():
        lines.append(f"| `{rule}` | {conf_map.get(rule, '0.90')} | {cnt} |")

    lines.extend([
        "",
        "## 4. Quarantine Rejection Reason Breakdown",
        "",
    ])
    for name, s in dq_stats.items():
        rb = s["rejection_reason_breakdown"]
        if not rb:
            continue
        lines.append(f"### `{name}` ({s['quarantined_rows']} quarantined rows)")
        lines.append("")
        lines.append("| Rejection Reason | Count |")
        lines.append("| :--- | ---: |")
        for reason, cnt in sorted(rb.items()):
            lines.append(f"| `{reason}` | {cnt} |")
        lines.append("")

    lines.extend([
        "## 5. Raw Null Value Details",
        "",
    ])
    for insp in inspections:
        if insp["null_counts_by_column"]:
            null_str = ", ".join(f"`{k}`: {v}" for k, v in insp["null_counts_by_column"].items())
            lines.append(f"- **`{insp['dataset']}`**: {null_str}")
        else:
            lines.append(f"- **`{insp['dataset']}`**: No nulls detected")

    (REPORTS_DIR / "data_quality_profiling_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    for d in [CLEAN_DIR, CORRECTED_DIR, QUARANTINE_DIR, MAPPING_DIR, REPORTS_DIR, DOCS_DIR]:
        d.mkdir(parents=True, exist_ok=True)

    # 1. Read & inspect all 10 raw CSV datasets using Pandas
    raw_dfs: dict[str, pd.DataFrame] = {}
    inspections: list[dict[str, Any]] = []
    print("=== Reading & Inspecting 10 Raw Healthcare CSV Datasets ===")
    for fname in RAW_FILES:
        name = fname.replace(".csv", "")
        df = pd.read_csv(RAW_DIR / fname)
        raw_dfs[name] = df
        insp = inspect_raw_dataset(name, df)
        inspections.append(insp)
        print(
            f"  {fname:<28} shape={df.shape}  nulls={insp['total_null_cells']:>3}  "
            f"exact_dups={insp['exact_duplicate_rows']:>2}"
        )

    # 2. Process in dependency order so FK validation uses clean parent keys
    processing_order = [
        "department_master",
        "patient_master",
        "appointments",
        "visits",
        "lab_orders",
        "prescriptions",
        "pharmacy_dispensing",
        "bills",
        "payments",
        "admissions_discharge",
    ]

    valid_refs: dict[str, set[str]] = {}
    lookup_dates: dict[str, dict[str, str]] = {}
    clean_dfs: dict[str, pd.DataFrame] = {}
    dq_stats: dict[str, dict[str, Any]] = {}
    xref_df = pd.DataFrame()
    pid_to_canonical: dict[str, str] = {}

    print("\n=== Running Standardization, Identity Resolution & DQ Validation ===")
    for name in processing_order:
        clean_df, corrected_df, quarantined_df, stats = standardize_and_validate(
            name, raw_dfs[name], valid_refs, lookup_dates
        )

        # Register clean primary keys for downstream FK validation
        if name == "department_master":
            valid_refs["departments"] = set(clean_df["department_id"].astype(str))
        elif name == "patient_master":
            valid_refs["patients"] = set(clean_df["patient_id"].astype(str))
            xref_df, clean_df = resolve_patient_identities(clean_df)
            pid_to_canonical = dict(zip(xref_df["raw_patient_id"], xref_df["canonical_patient_id"]))
            xref_df.to_csv(MAPPING_DIR / "patient_identity_xref.csv", index=False)
            print(
                f"  [Identity Resolution] {len(xref_df)} patients -> "
                f"{xref_df['canonical_patient_id'].nunique()} canonical IDs "
                f"({len(xref_df) - xref_df['canonical_patient_id'].nunique()} duplicates merged)"
            )
        elif name == "appointments":
            valid_refs["appointments"] = set(clean_df["appointment_id"].astype(str))
        elif name == "visits":
            valid_refs["visits"] = set(clean_df["visit_id"].astype(str))
        elif name == "prescriptions":
            valid_refs["prescriptions"] = set(clean_df["prescription_id"].astype(str))
        elif name == "bills":
            valid_refs["bills"] = set(clean_df["bill_id"].astype(str))
            lookup_dates["bill_dates"] = dict(zip(clean_df["bill_id"].astype(str), clean_df["bill_date"].astype(str)))

        # Enrich downstream tables with canonical_patient_id for golden patient journey linkage
        if name != "patient_master" and "patient_id" in clean_df.columns and pid_to_canonical:
            clean_df["canonical_patient_id"] = clean_df["patient_id"].map(pid_to_canonical)

        clean_dfs[name] = clean_df
        dq_stats[name] = stats

        clean_df.to_csv(CLEAN_DIR / f"{name}.csv", index=False)
        if len(corrected_df) > 0:
            corrected_df.to_csv(CORRECTED_DIR / f"{name}_corrected.csv", index=False)
        if len(quarantined_df) > 0:
            quarantined_df.to_csv(QUARANTINE_DIR / f"{name}_quarantined.csv", index=False)

        print(
            f"  {name:<24} raw={stats['raw_rows']:>3}  clean={stats['clean_rows']:>3}  "
            f"corrected={stats['corrected_rows']:>3}  quarantined={stats['quarantined_rows']:>2}"
        )

    # 3. Emit source-to-target mapping
    mapping_df = build_source_to_target_mapping(raw_dfs, clean_dfs)
    mapping_df.to_csv(DOCS_DIR / "source_to_target_mapping.csv", index=False)
    write_mapping_markdown(mapping_df)

    # 4. Emit profiling & DQ reports
    write_profiling_report(inspections, dq_stats, xref_df)

    print("\n=== Pipeline Complete ===")
    print(f"  Clean datasets:       {CLEAN_DIR}")
    print(f"  Corrected datasets:   {CORRECTED_DIR}")
    print(f"  Quarantined datasets: {QUARANTINE_DIR}")
    print(f"  Patient xref mapping: {MAPPING_DIR / 'patient_identity_xref.csv'}")
    print(f"  Source-to-target map: {DOCS_DIR / 'source_to_target_mapping.csv'}")
    print(f"  DQ Profiling report:  {REPORTS_DIR / 'data_quality_profiling_report.md'}")


if __name__ == "__main__":
    main()
