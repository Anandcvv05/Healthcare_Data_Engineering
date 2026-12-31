"""
Reusable Pandas validation rules for healthcare ETL datasets.

Checks performed without silently dropping records:
- Primary key presence, regex format, and uniqueness (duplicate detection)
- Required non-null fields
- ISO date & timestamp validity
- Domain values (status, gender, visit_type)
- Numeric parsing and min/max constraints
- Foreign-key referential integrity against parent clean keys
- Intra-row temporal consistency (e.g., discharge >= admission)
- Cross-table temporal consistency (e.g., payment >= bill_date)
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any

import pandas as pd


DATE_FORMATS = ("%Y-%m-%d", "%d/%m/%Y", "%Y/%m/%d", "%d-%b-%Y")
DATETIME_FORMATS = (
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%dT%H:%M:%S",
    "%d/%m/%Y %H:%M",
    "%d/%m/%Y %H:%M:%S",
    "%Y/%m/%d %H:%M:%S",
    "%Y-%m-%d",
)


def is_blank(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, float) and pd.isna(value):
        return True
    return str(value).strip() == ""


def parse_date(value: Any, is_timestamp: bool = False) -> tuple[str | None, bool, bool]:
    """
    Parse a date or datetime value to ISO 8601 string.
    Returns (standardized_str_or_none, was_corrected, is_invalid).
    """
    if is_blank(value):
        return None, False, False
    raw = str(value).strip()
    target_fmt = "%Y-%m-%d %H:%M:%S" if is_timestamp else "%Y-%m-%d"
    formats = DATETIME_FORMATS if is_timestamp else DATE_FORMATS
    for fmt in formats:
        try:
            dt = datetime.strptime(raw, fmt)
            std = dt.strftime(target_fmt)
            return std, (std != raw), False
        except ValueError:
            continue
    return raw, False, True


def normalize_phone(value: Any) -> tuple[str | None, bool]:
    if is_blank(value):
        return None, False
    raw = str(value).strip()
    digits = re.sub(r"\D", "", raw)
    if digits.startswith("91") and len(digits) == 12:
        digits = digits[2:]
    return digits, (digits != raw)


def validate_numeric_value(
    value: Any,
    rule: dict[str, Any],
) -> tuple[int | float | None, bool, str | None]:
    """
    Validate and coerce a numeric cell against rule dict:
      {dtype: 'int'|'float', min: ..., max: ..., allow_null: bool}
    Returns (coerced_value, was_valid, error_reason).
    """
    allow_null = rule.get("allow_null", True)
    if is_blank(value):
        if allow_null:
            return None, True, None
        return None, False, "NULL_NOT_ALLOWED"
    try:
        num = float(str(value).strip())
    except (ValueError, TypeError):
        return None, False, f"INVALID_NUMERIC:{value}"

    if "min" in rule and num < float(rule["min"]):
        return None, False, f"BELOW_MIN:{num}<{rule['min']}"
    if "max" in rule and num > float(rule["max"]):
        return None, False, f"ABOVE_MAX:{num}>{rule['max']}"

    if rule.get("dtype") == "int":
        if not num.is_integer():
            return None, False, f"NOT_INTEGER:{value}"
        return int(num), True, None
    return round(num, 2), True, None


def validate_dataframe(
    dataset_name: str,
    df: pd.DataFrame,
    spec: dict[str, Any],
    reference_keys: dict[str, set[str]] | None = None,
    reference_dates: dict[str, dict[str, str]] | None = None,
    existing_valid_pks: set[str] | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    """
    Validate every row of a standardized DataFrame against dataset spec.

    Returns:
      - valid_df: rows passing all checks
      - rejected_df: rows failing >= 1 check, with rejection_reason & source_row_number
      - summary: validation metrics and reason counts
    """
    pk_col = spec["primary_key"]
    pk_pattern = spec.get("pk_pattern")
    required_cols = spec.get("required_columns", [])
    date_cols = spec.get("date_columns", [])
    datetime_cols = spec.get("datetime_columns", [])
    numeric_rules = spec.get("numeric_rules", {})
    valid_statuses = spec.get("valid_statuses", {})
    valid_genders = spec.get("valid_genders", {})
    valid_visit_types = spec.get("valid_visit_types", {})
    foreign_keys = spec.get("foreign_keys", {})
    temporal_checks = spec.get("temporal_checks", [])
    cross_temporal = spec.get("cross_table_temporal_check")

    refs = reference_keys or {}
    ref_dates = reference_dates or {}
    seen_pks: set[str] = set(existing_valid_pks or ())

    valid_rows: list[dict[str, Any]] = []
    rejected_rows: list[dict[str, Any]] = []
    reason_counts: dict[str, int] = {}
    duplicate_count = 0

    def record_reason(reasons: list[str], code: str) -> None:
        reasons.append(code)
        reason_counts[code] = reason_counts.get(code, 0) + 1

    # Detect exact duplicate rows before iterating
    payload_cols = [
        c for c in df.columns if c not in ("source_row_number", "_source_file", "_extracted_at")
    ]
    exact_dup_flags = (
        df.duplicated(subset=payload_cols, keep="first").tolist()
        if payload_cols and not df.empty
        else [False] * len(df)
    )

    for row_idx, row in enumerate(df.to_dict(orient="records")):
        reasons: list[str] = []
        src_row_num = row.get("source_row_number", row_idx + 2)

        # 1. Exact duplicate detection (flagged if PK also repeats)
        if exact_dup_flags[row_idx]:
            duplicate_count += 1

        # 2. Primary key validation
        pk_val = row.get(pk_col)
        if is_blank(pk_val):
            record_reason(reasons, f"MISSING_{pk_col.upper()}")
        else:
            pk_str = str(pk_val).strip()
            if pk_pattern and not re.match(pk_pattern, pk_str):
                record_reason(reasons, f"INVALID_{pk_col.upper()}_FORMAT:{pk_str}")
            elif pk_str in seen_pks:
                record_reason(reasons, f"DUPLICATE_{pk_col.upper()}")

        # 3. Required columns (skip pk_col since checked above)
        for col in required_cols:
            if col == pk_col or col not in row:
                continue
            if is_blank(row.get(col)):
                record_reason(reasons, f"MISSING_{col.upper()}")

        # 4. Date & timestamp format validation
        for col in date_cols:
            if col in row and not is_blank(row.get(col)):
                _, _, is_inv = parse_date(row.get(col), is_timestamp=False)
                if is_inv:
                    record_reason(reasons, f"INVALID_DATE_FORMAT:{col}")

        for col in datetime_cols:
            if col in row and not is_blank(row.get(col)):
                _, _, is_inv = parse_date(row.get(col), is_timestamp=True)
                if is_inv:
                    record_reason(reasons, f"INVALID_TIMESTAMP_FORMAT:{col}")

        # 5. Domain checks
        if valid_statuses and "status" in row and not is_blank(row.get("status")):
            low = str(row["status"]).strip().lower()
            if low not in valid_statuses:
                record_reason(reasons, f"INVALID_STATUS:{row['status']}")

        if valid_genders and "gender" in row and not is_blank(row.get("gender")):
            low = str(row["gender"]).strip().lower()
            if low not in valid_genders:
                record_reason(reasons, f"INVALID_GENDER:{row['gender']}")

        if valid_visit_types and "visit_type" in row and not is_blank(row.get("visit_type")):
            low = str(row["visit_type"]).strip().lower()
            if low not in valid_visit_types:
                record_reason(reasons, f"INVALID_VISIT_TYPE:{row['visit_type']}")

        # 6. Numeric validation
        for col, rule in numeric_rules.items():
            if col in row:
                coerced, ok, err = validate_numeric_value(row.get(col), rule)
                if not ok:
                    record_reason(reasons, f"INVALID_NUMERIC_{col.upper()}:{err}")
                else:
                    row[col] = coerced

        # 7. Intra-row temporal checks
        for chk in temporal_checks:
            s_col, e_col = chk["start"], chk["end"]
            s_val, e_val = row.get(s_col), row.get(e_col)
            if not is_blank(s_val) and not is_blank(e_val):
                s_std, _, s_inv = parse_date(s_val, is_timestamp=s_col in datetime_cols)
                e_std, _, e_inv = parse_date(e_val, is_timestamp=e_col in datetime_cols)
                if not s_inv and not e_inv and s_std and e_std:
                    if e_std < s_std:
                        record_reason(reasons, chk["reason"])

        # 8. Foreign-key checks (only enforced when parent reference set is provided)
        for fk_col, fk_meta in foreign_keys.items():
            if fk_col not in row:
                continue
            ref_ds = fk_meta["ref_dataset"]
            ref_set = refs.get(ref_ds)
            if ref_set is None:
                continue
            fk_val = row.get(fk_col)
            if is_blank(fk_val):
                # Already recorded if in required_columns
                if fk_col not in required_cols:
                    record_reason(reasons, f"MISSING_FK_{fk_col.upper()}")
            elif str(fk_val).strip() not in ref_set:
                record_reason(reasons, f"INVALID_FK_{fk_col.upper()}:{fk_val}")

        # 9. Cross-table temporal check (e.g., payment_datetime >= bill_date)
        if cross_temporal:
            local_col = cross_temporal["local_column"]
            ref_ds = cross_temporal["ref_dataset"]
            ref_key_col = cross_temporal["ref_key"]
            date_map = ref_dates.get(ref_ds)
            if date_map is not None and not is_blank(row.get(local_col)) and not is_blank(row.get(ref_key_col)):
                parent_date = date_map.get(str(row[ref_key_col]).strip())
                local_std, _, local_inv = parse_date(row[local_col], is_timestamp=True)
                if parent_date and not local_inv and local_std:
                    if local_std[:10] < str(parent_date)[:10]:
                        record_reason(reasons, cross_temporal["reason"])

        if reasons:
            rej = dict(row)
            rej["rejection_reason"] = "; ".join(reasons)
            rej["source_row_number"] = int(src_row_num)
            rejected_rows.append(rej)
        else:
            seen_pks.add(str(pk_val).strip())
            valid_rows.append(row)

    valid_df = pd.DataFrame(valid_rows, columns=list(df.columns)) if valid_rows else pd.DataFrame(columns=list(df.columns))
    rej_cols = list(df.columns) + [c for c in ("rejection_reason", "source_row_number") if c not in df.columns]
    rejected_df = pd.DataFrame(rejected_rows, columns=rej_cols) if rejected_rows else pd.DataFrame(columns=rej_cols)

    summary = {
        "dataset": dataset_name,
        "input_rows": len(df),
        "valid_rows": len(valid_df),
        "rejected_rows": len(rejected_df),
        "exact_duplicate_rows": duplicate_count,
        "rejection_reason_breakdown": reason_counts,
    }
    return valid_df, rejected_df, summary
