"""
Hybrid incremental change-detection engine for healthcare ETL datasets.

Design rationale (verified against Member 1's actual CSV datasets):
- NONE of the 10 source CSV files currently include a genuine `updated_at` column.
- `appointments.appointment_datetime` and `visits.visit_datetime` are event
  timestamps, NOT row-modification timestamps.
- Therefore, treating them as naive `> last_watermark` filters would silently
  miss:
    1. Retroactive status/attribute edits to older records.
    2. Late-arriving records with older event timestamps.
    3. Multiple records sharing the exact same timestamp.

Solution - Hybrid Change Detection (reusable for any dataset):
1. If a genuine `updated_at` / `modified_at` / `last_updated_at` column exists
   in the incoming feed, it is automatically selected as the watermark column.
2. Otherwise, the configured event timestamp column is tracked as a high-water
   marker (using inclusive `>=` reporting), AND every candidate row's
   deterministic SHA-256 `record_hash` is compared against the existing target
   table's `(primary_key -> record_hash)` index:
   - Key absent in target        -> NEW INSERT
   - Key present, hash differs   -> UPDATE
   - Key present, hash identical -> UNCHANGED (skipped — no unnecessary write)
3. Duplicate keys inside the incoming batch are already filtered by validation
   (first valid kept, subsequent duplicates quarantined with rejection_reason).
4. Watermarks advance ONLY after the database transaction commits successfully.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

import pandas as pd
from sqlalchemy import select
from sqlalchemy.engine import Connection

from src.etl.database import DatabaseManager


@dataclass
class IncrementalPlan:
    dataset_name: str
    strategy: str
    watermark_column: str
    watermark_start: str | None
    watermark_end: str | None
    to_insert_df: pd.DataFrame
    to_update_df: pd.DataFrame
    unchanged_count: int
    late_arriving_count: int
    same_timestamp_count: int


def choose_watermark_column(
    df: pd.DataFrame,
    spec: dict[str, Any],
    preferred_update_cols: list[str] | None = None,
) -> tuple[str, str]:
    """
    Determine watermark column and strategy.
    Returns (column_name, strategy_name).
    """
    candidates = preferred_update_cols or ["updated_at", "modified_at", "last_updated_at"]
    for col in candidates:
        if col in df.columns:
            return col, "updated_at_watermark_and_hash"
    configured = spec.get("watermark_column", spec["primary_key"])
    return configured, "hybrid_watermark_and_hash"


def _max_watermark_value(df: pd.DataFrame, col: str) -> str | None:
    if df.empty or col not in df.columns:
        return None
    non_null = df[col].dropna().astype(str).str.strip()
    non_null = non_null[non_null != ""]
    if non_null.empty:
        return None
    return str(non_null.max())


def fetch_existing_hashes(
    db: DatabaseManager,
    table_name: str,
    pk_col: str,
    conn: Connection | None = None,
) -> dict[str, str]:
    """Load `{primary_key: record_hash}` map from an existing staging table."""
    if not db.table_exists(table_name):
        return {}
    table = db.get_table(table_name)
    stmt = select(table.c[pk_col], table.c["record_hash"])
    if conn is not None:
        rows = conn.execute(stmt).fetchall()
    else:
        with db.engine.connect() as active_conn:
            rows = active_conn.execute(stmt).fetchall()
    return {str(r[0]): str(r[1]) for r in rows}


def build_incremental_plan(
    dataset_name: str,
    valid_df: pd.DataFrame,
    spec: dict[str, Any],
    existing_hashes: dict[str, str],
    last_watermark: str | None = None,
    preferred_update_cols: list[str] | None = None,
    logger: logging.Logger | logging.LoggerAdapter | None = None,
) -> IncrementalPlan:
    """
    Compare incoming validated rows (with `record_hash`) against target hashes
    and watermark state to produce exact insert/update/unchanged sets.
    """
    pk_col = spec["primary_key"]
    wm_col, strategy = choose_watermark_column(valid_df, spec, preferred_update_cols)

    if valid_df.empty:
        return IncrementalPlan(
            dataset_name=dataset_name,
            strategy=strategy,
            watermark_column=wm_col,
            watermark_start=last_watermark,
            watermark_end=last_watermark,
            to_insert_df=valid_df.copy(),
            to_update_df=valid_df.copy(),
            unchanged_count=0,
            late_arriving_count=0,
            same_timestamp_count=0,
        )

    insert_rows: list[dict[str, Any]] = []
    update_rows: list[dict[str, Any]] = []
    unchanged_count = 0
    late_arriving_count = 0
    same_timestamp_count = 0

    for rec in valid_df.to_dict(orient="records"):
        pk_val = str(rec[pk_col]).strip()
        new_hash = str(rec["record_hash"])
        wm_val = rec.get(wm_col)
        wm_str = str(wm_val).strip() if wm_val is not None and str(wm_val).strip() != "" else None

        is_late = bool(last_watermark and wm_str and wm_str < last_watermark)
        is_same_ts = bool(last_watermark and wm_str and wm_str == last_watermark)

        old_hash = existing_hashes.get(pk_val)
        if old_hash is None:
            insert_rows.append(rec)
            if is_late:
                late_arriving_count += 1
            elif is_same_ts:
                same_timestamp_count += 1
        elif old_hash != new_hash:
            update_rows.append(rec)
            if is_late:
                late_arriving_count += 1
            elif is_same_ts:
                same_timestamp_count += 1
        else:
            unchanged_count += 1

    to_insert_df = (
        pd.DataFrame(insert_rows, columns=list(valid_df.columns))
        if insert_rows
        else pd.DataFrame(columns=list(valid_df.columns))
    )
    to_update_df = (
        pd.DataFrame(update_rows, columns=list(valid_df.columns))
        if update_rows
        else pd.DataFrame(columns=list(valid_df.columns))
    )

    candidate_max = _max_watermark_value(valid_df, wm_col)
    if last_watermark and candidate_max:
        wm_end = max(last_watermark, candidate_max)
    else:
        wm_end = candidate_max or last_watermark

    if logger:
        logger.info(
            "Incremental plan [%s | %s]: inserts=%d, updates=%d, unchanged=%d, "
            "late_arriving=%d, same_ts=%d, watermark=%s -> %s",
            dataset_name,
            strategy,
            len(to_insert_df),
            len(to_update_df),
            unchanged_count,
            late_arriving_count,
            same_timestamp_count,
            last_watermark,
            wm_end,
        )

    return IncrementalPlan(
        dataset_name=dataset_name,
        strategy=strategy,
        watermark_column=wm_col,
        watermark_start=last_watermark,
        watermark_end=wm_end,
        to_insert_df=to_insert_df,
        to_update_df=to_update_df,
        unchanged_count=unchanged_count,
        late_arriving_count=late_arriving_count,
        same_timestamp_count=same_timestamp_count,
    )
