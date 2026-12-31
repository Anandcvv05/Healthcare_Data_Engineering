"""
Reusable Pandas transformation module with:
- Column name standardization (explicit aliases + snake_case fallback)
- Whitespace trimming and blank-to-None normalization
- Date & ISO 8601 timestamp conversion
- Status, gender, visit_type, phone, and email normalization
- Optional patient identity cross-reference enrichment (canonical_patient_id)
- Deterministic SHA-256 record_hash generation for change detection & idempotency
- Full validation with separate rejected DataFrame (never silently drops rows)
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pandas as pd

from src.etl.validation import (
    is_blank,
    normalize_phone,
    parse_date,
    validate_dataframe,
)


@dataclass
class TransformationResult:
    dataset_name: str
    valid_df: pd.DataFrame
    rejected_df: pd.DataFrame
    input_count: int
    valid_count: int
    rejected_count: int
    correction_count: int
    duplicate_count: int
    rejection_reasons: dict[str, int] = field(default_factory=dict)
    source_file: str = ""
    warnings: list[str] = field(default_factory=list)


def to_snake_case(name: str) -> str:
    cleaned = name.strip()
    cleaned = re.sub(r"[\s\-]+", "_", cleaned)
    cleaned = re.sub(r"[^0-9a-zA-Z_]", "", cleaned)
    cleaned = re.sub(r"_+", "_", cleaned)
    return cleaned.lower().strip("_")


def standardize_column_names(
    df: pd.DataFrame,
    aliases: dict[str, str] | None = None,
) -> pd.DataFrame:
    """Standardize headers using explicit alias mapping then snake_case fallback."""
    rename_map: dict[str, str] = {}
    alias_lookup = {k.strip().lower(): v for k, v in (aliases or {}).items()}
    internal_cols = {"source_row_number", "_source_file", "_extracted_at", "record_hash"}

    for col in df.columns:
        if col in internal_cols:
            continue
        exact_alias = (aliases or {}).get(col)
        if exact_alias:
            rename_map[col] = exact_alias
        elif col.strip().lower() in alias_lookup:
            rename_map[col] = alias_lookup[col.strip().lower()]
        else:
            rename_map[col] = to_snake_case(col)

    return df.rename(columns=rename_map)


def load_patient_identity_xref(xref_path: str | Path) -> dict[str, str]:
    """Load raw_patient_id -> canonical_patient_id mapping dictionary."""
    path = Path(xref_path)
    if not path.exists():
        return {}
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    if "raw_patient_id" not in df.columns or "canonical_patient_id" not in df.columns:
        return {}
    mapping: dict[str, str] = {}
    for _, row in df.iterrows():
        raw_id = str(row["raw_patient_id"]).strip()
        can_id = str(row["canonical_patient_id"]).strip()
        if raw_id and can_id:
            mapping[raw_id] = can_id
    return mapping


def _canonicalize_value_for_hash(value: Any) -> str:
    """Convert any scalar value to a stable canonical string for SHA-256 hashing."""
    if is_blank(value):
        return ""
    if isinstance(value, float):
        if value.is_integer():
            return str(int(value))
        return f"{value:.2f}"
    if isinstance(value, (int, bool)):
        return str(value)
    return str(value).strip()


def compute_record_hash(row: dict[str, Any], hash_columns: list[str]) -> str:
    """
    Compute deterministic SHA-256 hex digest over business payload columns.
    Guarantees identical business payloads always yield identical hashes regardless
    of column ordering or None vs empty string representation.
    """
    canonical_payload = {
        col: _canonicalize_value_for_hash(row.get(col))
        for col in sorted(hash_columns)
    }
    serialized = json.dumps(canonical_payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def add_record_hashes(
    df: pd.DataFrame,
    business_columns: list[str],
) -> pd.DataFrame:
    """Attach deterministic `record_hash` column to a DataFrame."""
    if df.empty:
        out = df.copy()
        if "record_hash" not in out.columns:
            out["record_hash"] = pd.Series(dtype=str)
        return out

    hash_cols = [c for c in business_columns if c in df.columns]
    out = df.copy()
    records = out.to_dict(orient="records")
    out["record_hash"] = [compute_record_hash(rec, hash_cols) for rec in records]
    return out


def transform_and_validate_dataset(
    dataset_name: str,
    raw_df: pd.DataFrame,
    spec: dict[str, Any],
    source_file: str = "",
    patient_xref: dict[str, str] | None = None,
    reference_keys: dict[str, set[str]] | None = None,
    reference_dates: dict[str, dict[str, str]] | None = None,
    existing_valid_pks: set[str] | None = None,
    logger: logging.Logger | logging.LoggerAdapter | None = None,
) -> TransformationResult:
    """
    Execute standardization, identity enrichment, validation, reject separation,
    and deterministic SHA-256 hashing on a single extracted dataset.
    """
    target_cols: list[str] = list(spec.get("columns", []))
    warnings: list[str] = []

    if raw_df.empty:
        empty_valid = pd.DataFrame(columns=target_cols + ["record_hash"])
        empty_rej = pd.DataFrame(columns=target_cols + ["rejection_reason", "source_row_number"])
        return TransformationResult(
            dataset_name=dataset_name,
            valid_df=empty_valid,
            rejected_df=empty_rej,
            input_count=0,
            valid_count=0,
            rejected_count=0,
            correction_count=0,
            duplicate_count=0,
            source_file=source_file,
            warnings=["Input DataFrame is empty."],
        )

    df = standardize_column_names(raw_df.copy(), aliases=spec.get("column_aliases"))

    # Preserve internal tracking columns if present
    has_row_num = "source_row_number" in df.columns
    if not has_row_num:
        df["source_row_number"] = range(2, len(df) + 2)

    date_cols = set(spec.get("date_columns", []))
    datetime_cols = set(spec.get("datetime_columns", []))
    valid_statuses = spec.get("valid_statuses", {})
    valid_genders = spec.get("valid_genders", {})
    valid_visit_types = spec.get("valid_visit_types", {})
    correction_count = 0

    transformed_rows: list[dict[str, Any]] = []
    for rec in df.to_dict(orient="records"):
        row_corrected = False

        # Trim whitespace & convert blanks to None on business columns
        for col, val in list(rec.items()):
            if col in ("source_row_number", "_source_file", "_extracted_at"):
                continue
            if isinstance(val, str):
                trimmed = val.strip()
                if trimmed != val:
                    row_corrected = True
                rec[col] = trimmed if trimmed != "" else None
            elif pd.isna(val):
                rec[col] = None

        # Normalize date columns
        for col in date_cols:
            if col in rec and rec[col] is not None:
                std, was_corr, is_inv = parse_date(rec[col], is_timestamp=False)
                if not is_inv:
                    rec[col] = std
                    row_corrected = row_corrected or was_corr

        # Normalize datetime columns
        for col in datetime_cols:
            if col in rec and rec[col] is not None:
                std, was_corr, is_inv = parse_date(rec[col], is_timestamp=True)
                if not is_inv:
                    rec[col] = std
                    row_corrected = row_corrected or was_corr

        # Normalize status casing when valid
        if valid_statuses and "status" in rec and rec["status"] is not None:
            low = str(rec["status"]).lower()
            if low in valid_statuses:
                canonical = valid_statuses[low]
                if canonical != rec["status"]:
                    row_corrected = True
                rec["status"] = canonical

        # Normalize gender casing/abbreviation when valid
        if valid_genders and "gender" in rec and rec["gender"] is not None:
            low = str(rec["gender"]).lower()
            if low in valid_genders:
                canonical = valid_genders[low]
                if canonical != rec["gender"]:
                    row_corrected = True
                rec["gender"] = canonical

        # Normalize visit_type casing when valid
        if valid_visit_types and "visit_type" in rec and rec["visit_type"] is not None:
            low = str(rec["visit_type"]).lower()
            if low in valid_visit_types:
                canonical = valid_visit_types[low]
                if canonical != rec["visit_type"]:
                    row_corrected = True
                rec["visit_type"] = canonical

        # Normalize patient phone & email
        if dataset_name == "patient_master":
            if "phone_number" in rec and rec["phone_number"] is not None:
                std_phone, p_corr = normalize_phone(rec["phone_number"])
                rec["phone_number"] = std_phone
                row_corrected = row_corrected or p_corr
            if "email" in rec and rec["email"] is not None:
                low_email = str(rec["email"]).lower()
                if low_email != rec["email"]:
                    row_corrected = True
                rec["email"] = low_email

        # Apply patient identity cross-reference enrichment
        if spec.get("apply_patient_xref", False) and "patient_id" in rec:
            pid = rec.get("patient_id")
            existing_can = rec.get("canonical_patient_id")
            if patient_xref and pid and str(pid) in patient_xref:
                mapped_can = patient_xref[str(pid)]
                if is_blank(existing_can):
                    rec["canonical_patient_id"] = mapped_can
                    row_corrected = True
                elif str(existing_can) != mapped_can:
                    warnings.append(
                        f"canonical_patient_id mismatch for {pid}: kept source '{existing_can}' (xref='{mapped_can}')"
                    )
            elif "canonical_patient_id" not in rec:
                rec["canonical_patient_id"] = None

        if row_corrected:
            correction_count += 1
        transformed_rows.append(rec)

    transformed_df = pd.DataFrame(transformed_rows)

    # Ensure optional target columns exist (e.g. canonical_patient_id when reading raw)
    for col in target_cols:
        if col not in transformed_df.columns:
            transformed_df[col] = None

    # Validate & split valid vs rejected records
    valid_df, rejected_df, val_summary = validate_dataframe(
        dataset_name=dataset_name,
        df=transformed_df,
        spec=spec,
        reference_keys=reference_keys,
        reference_dates=reference_dates,
        existing_valid_pks=existing_valid_pks,
    )

    # Preserve only target business columns (plus optional updated_at if present) for hashing/loading
    keep_cols = list(target_cols)
    for extra_ts in ("updated_at", "modified_at", "last_updated_at"):
        if extra_ts in valid_df.columns and extra_ts not in keep_cols:
            keep_cols.append(extra_ts)

    # Compute deterministic SHA-256 hash over business columns (excluding audit columns)
    valid_clean = valid_df[[c for c in keep_cols if c in valid_df.columns]].copy()
    valid_hashed = add_record_hashes(valid_clean, business_columns=target_cols)

    if logger:
        logger.info(
            "Transformed %s: input=%d, valid=%d, rejected=%d, corrected=%d, dups=%d",
            dataset_name,
            len(transformed_df),
            len(valid_hashed),
            len(rejected_df),
            correction_count,
            val_summary["exact_duplicate_rows"],
        )

    return TransformationResult(
        dataset_name=dataset_name,
        valid_df=valid_hashed,
        rejected_df=rejected_df,
        input_count=len(transformed_df),
        valid_count=len(valid_hashed),
        rejected_count=len(rejected_df),
        correction_count=correction_count,
        duplicate_count=val_summary["exact_duplicate_rows"],
        rejection_reasons=val_summary["rejection_reason_breakdown"],
        source_file=source_file,
        warnings=warnings,
    )
