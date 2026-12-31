"""
Transactional, idempotent, dialect-aware staging loader.

Features:
- Uses INSERT ... ON DUPLICATE KEY UPDATE on MySQL and
  INSERT ... ON CONFLICT DO UPDATE on SQLite (for isolated testing/demos)
- Inserts new rows and updates ONLY rows whose SHA-256 record_hash changed
- Skips unchanged rows so etl_updated_at and row contents remain untouched
- Verifies target row counts inside/after load
- Persists rejected rows to CSV and `etl_rejected_records` without modifying
  Member 1's quarantine files
- Atomically commits data + watermark updates together; rolls back on error
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

import pandas as pd
from sqlalchemy import Table, select
from sqlalchemy.dialects.mysql import insert as mysql_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.engine import Connection
from sqlalchemy.sql.sqltypes import Date, DateTime, Integer, Numeric

from src.etl.database import DatabaseManager
from src.etl.incremental import (
    IncrementalPlan,
    build_incremental_plan,
    fetch_existing_hashes,
)
from src.etl.validation import is_blank
from src.etl.watermark import WatermarkManager


@dataclass
class LoadResult:
    table_name: str
    inserted_count: int
    updated_count: int
    unchanged_count: int
    target_total_count: int
    watermark_start: str | None
    watermark_end: str | None
    late_arriving_count: int = 0
    same_timestamp_count: int = 0
    strategy: str = "full_hash_upsert"


def _coerce_for_column(value: Any, col_type: Any) -> Any:
    """Coerce Python/Pandas scalar to the exact SQLAlchemy column Python type."""
    if is_blank(value):
        return None
    if isinstance(col_type, DateTime):
        if isinstance(value, datetime):
            return value.replace(tzinfo=None)
        s = str(value).strip()
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d"):
            try:
                return datetime.strptime(s, fmt)
            except ValueError:
                continue
        return None
    if isinstance(col_type, Date):
        if isinstance(value, date) and not isinstance(value, datetime):
            return value
        if isinstance(value, datetime):
            return value.date()
        s = str(value).strip()
        try:
            return datetime.strptime(s[:10], "%Y-%m-%d").date()
        except ValueError:
            return None
    if isinstance(col_type, Integer):
        return int(float(str(value).strip()))
    if isinstance(col_type, Numeric):
        return Decimal(str(value).strip()).quantize(Decimal("0.01"))
    return str(value).strip()


def _prepare_rows_for_table(
    df: pd.DataFrame,
    table: Table,
    source_file: str,
    batch_id: str,
    run_id: str,
    now_dt: datetime,
) -> list[dict[str, Any]]:
    """Build typed dicts matching exact SQL table columns plus ETL lineage fields."""
    table_cols = {col.name: col.type for col in table.columns}
    audit_cols = {
        "source_file",
        "etl_batch_id",
        "etl_run_id",
        "etl_loaded_at",
        "etl_updated_at",
    }
    prepared: list[dict[str, Any]] = []
    for rec in df.to_dict(orient="records"):
        row: dict[str, Any] = {}
        for col_name, col_type in table_cols.items():
            if col_name == "source_file":
                row[col_name] = source_file
            elif col_name == "etl_batch_id":
                row[col_name] = batch_id
            elif col_name == "etl_run_id":
                row[col_name] = run_id
            elif col_name == "etl_loaded_at":
                row[col_name] = now_dt
            elif col_name == "etl_updated_at":
                row[col_name] = now_dt
            elif col_name in rec and col_name not in audit_cols:
                row[col_name] = _coerce_for_column(rec.get(col_name), col_type)
            else:
                row[col_name] = None
        prepared.append(row)
    return prepared


def _execute_dialect_upsert(
    conn: Connection,
    dialect: str,
    table: Table,
    pk_col: str,
    rows: list[dict[str, Any]],
    chunk_size: int = 500,
) -> None:
    """Execute idempotent bulk upsert using MySQL or SQLite native syntax."""
    if not rows:
        return
    update_cols = [
        c.name for c in table.columns
        if c.name not in (pk_col, "etl_loaded_at")
    ]

    for start in range(0, len(rows), chunk_size):
        batch = rows[start : start + chunk_size]
        if dialect == "mysql":
            stmt = mysql_insert(table).values(batch)
            stmt = stmt.on_duplicate_key_update(
                {col: stmt.inserted[col] for col in update_cols}
            )
        elif dialect == "sqlite":
            stmt = sqlite_insert(table).values(batch)
            stmt = stmt.on_conflict_do_update(
                index_elements=[pk_col],
                set_={col: stmt.excluded[col] for col in update_cols},
            )
        else:
            raise ValueError(f"Unsupported upsert dialect: {dialect}")
        conn.execute(stmt)


def load_dataset_transactional(
    db: DatabaseManager,
    dataset_name: str,
    valid_df: pd.DataFrame,
    spec: dict[str, Any],
    batch_id: str,
    run_id: str,
    source_file: str,
    load_type: str = "FULL",
    chunk_size: int = 500,
    update_watermark: bool = True,
    preferred_update_cols: list[str] | None = None,
    verify_counts: bool = True,
    logger: logging.Logger | logging.LoggerAdapter | None = None,
) -> LoadResult:
    """
    Atomically load valid records into the dataset's staging table using
    hash-verified upsert (inserts new, updates only changed, skips unchanged).

    Watermark state is updated inside the exact same transaction so any failure
    rolls back both table writes and watermark progression.
    """
    table_name = spec["staging_table"]
    pk_col = spec["primary_key"]
    table = db.get_table(table_name)
    wm_manager = WatermarkManager(db)
    now_dt = datetime.now(timezone.utc).replace(tzinfo=None)

    with db.transaction() as conn:
        prior_wm = wm_manager.get_watermark(dataset_name, conn=conn)
        last_wm_val = prior_wm.last_watermark_value if prior_wm else None

        existing_hashes = fetch_existing_hashes(db, table_name, pk_col, conn=conn)
        plan: IncrementalPlan = build_incremental_plan(
            dataset_name=dataset_name,
            valid_df=valid_df,
            spec=spec,
            existing_hashes=existing_hashes,
            last_watermark=last_wm_val,
            preferred_update_cols=preferred_update_cols,
            logger=logger,
        )

        # Combine ONLY rows that require writing (new inserts + changed updates)
        rows_to_insert = _prepare_rows_for_table(
            plan.to_insert_df, table, source_file, batch_id, run_id, now_dt
        )
        rows_to_update = _prepare_rows_for_table(
            plan.to_update_df, table, source_file, batch_id, run_id, now_dt
        )

        if rows_to_insert:
            _execute_dialect_upsert(
                conn, db.dialect_name, table, pk_col, rows_to_insert, chunk_size
            )
        if rows_to_update:
            _execute_dialect_upsert(
                conn, db.dialect_name, table, pk_col, rows_to_update, chunk_size
            )

        target_total = db.get_row_count(table_name, conn=conn)

        if verify_counts:
            expected_min = len(existing_hashes) + len(rows_to_insert)
            if target_total != expected_min:
                raise RuntimeError(
                    f"Target count verification failed for {table_name}: "
                    f"expected={expected_min}, actual={target_total}"
                )

        # Advance watermark atomically inside the same transaction
        if update_watermark and plan.watermark_end is not None:
            wm_manager.upsert_watermark(
                dataset_name=dataset_name,
                watermark_column=plan.watermark_column,
                watermark_value=plan.watermark_end,
                run_id=run_id,
                batch_id=batch_id,
                strategy=plan.strategy if load_type.upper() == "INCREMENTAL" else f"full_{plan.strategy}",
                total_records_tracked=target_total,
                conn=conn,
            )

    if logger:
        logger.info(
            "Loaded %s (%s): inserted=%d, updated=%d, unchanged=%d, target_total=%d",
            table_name,
            load_type.upper(),
            len(rows_to_insert),
            len(rows_to_update),
            plan.unchanged_count,
            target_total,
        )

    return LoadResult(
        table_name=table_name,
        inserted_count=len(rows_to_insert),
        updated_count=len(rows_to_update),
        unchanged_count=plan.unchanged_count,
        target_total_count=target_total,
        watermark_start=plan.watermark_start,
        watermark_end=plan.watermark_end,
        late_arriving_count=plan.late_arriving_count,
        same_timestamp_count=plan.same_timestamp_count,
        strategy=plan.strategy,
    )


def persist_rejected_records(
    db: DatabaseManager,
    dataset_name: str,
    rejected_df: pd.DataFrame,
    pk_col: str,
    batch_id: str,
    run_id: str,
    source_file: str,
    output_dir: Path | None = None,
    write_db: bool = True,
    write_csv: bool = True,
    logger: logging.Logger | logging.LoggerAdapter | None = None,
) -> Path | None:
    """Persist rejected records to `etl_rejected_records` and/or separate CSV."""
    if rejected_df.empty:
        return None

    now_dt = datetime.now(timezone.utc).replace(tzinfo=None)
    csv_path: Path | None = None

    if write_csv and output_dir is not None:
        output_dir.mkdir(parents=True, exist_ok=True)
        csv_path = output_dir / f"{dataset_name}_rejected_{batch_id}.csv"
        rejected_df.to_csv(csv_path, index=False, encoding="utf-8")
        if logger:
            logger.warning(
                "Saved %d rejected %s record(s) to %s",
                len(rejected_df),
                dataset_name,
                csv_path,
            )

    if write_db:
        rej_table = db.get_table(db.settings.rejected_table)
        db_rows = []
        for rec in rejected_df.to_dict(orient="records"):
            payload = {
                k: (None if is_blank(v) else str(v))
                for k, v in rec.items()
                if k not in ("rejection_reason", "source_row_number", "_source_file", "_extracted_at")
            }
            bkey = rec.get(pk_col)
            row_num = rec.get("source_row_number")
            db_rows.append(
                {
                    "run_id": run_id,
                    "batch_id": batch_id,
                    "dataset_name": dataset_name,
                    "source_file": source_file,
                    "source_row_number": int(row_num) if not is_blank(row_num) else None,
                    "business_key": None if is_blank(bkey) else str(bkey).strip()[:100],
                    "rejection_reason": str(rec.get("rejection_reason", "VALIDATION_FAILED")),
                    "raw_payload": json.dumps(payload, default=str),
                    "rejected_at": now_dt,
                }
            )
        with db.transaction() as conn:
            conn.execute(rej_table.insert(), db_rows)

    return csv_path


def fetch_existing_keys(
    db: DatabaseManager,
    table_name: str,
    pk_col: str,
) -> set[str]:
    """Read current primary keys from staging table (for incremental FK validation)."""
    if not db.table_exists(table_name):
        return set()
    table = db.get_table(table_name)
    stmt = select(table.c[pk_col])
    with db.engine.connect() as conn:
        return {str(r[0]) for r in conn.execute(stmt).fetchall()}
