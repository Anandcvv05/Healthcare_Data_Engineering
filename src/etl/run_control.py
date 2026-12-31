"""
Persistent ETL batch & run-control manager backed by `etl_run_control`.

Generates unique batch_id and run_id identifiers, tracks every dataset run
independently, records inserted/updated/rejected/failed counts, and guarantees
failed or incomplete runs are never marked as SUCCESS.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import desc, select

from src.etl.database import DatabaseManager
from src.etl.logger import redact_secrets


def generate_batch_id(prefix: str = "BATCH") -> str:
    ts = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    short = uuid.uuid4().hex[:6]
    return f"{prefix}-{ts}-{short}"


def generate_run_id(dataset_name: str, seq: int | None = None) -> str:
    ts = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    short = uuid.uuid4().hex[:6]
    tag = dataset_name.replace("_", "")[:8].upper()
    if seq is not None:
        return f"RUN-{ts}-{seq:02d}-{tag}-{short}"
    return f"RUN-{ts}-{tag}-{short}"


@dataclass
class RunRecord:
    run_id: str
    batch_id: str
    dataset_name: str
    load_type: str
    start_time: datetime
    source_file: str | None = None
    watermark_start: str | None = None


class RunControlManager:
    """Manage execution history rows in `etl_run_control`."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db
        self.table = db.get_table(db.settings.run_control_table)

    def start_run(
        self,
        batch_id: str,
        dataset_name: str,
        load_type: str,
        source_file: str | None = None,
        watermark_start: str | None = None,
        run_id: str | None = None,
    ) -> RunRecord:
        rid = run_id or generate_run_id(dataset_name)
        now_dt = datetime.now(timezone.utc).replace(tzinfo=None)
        record = RunRecord(
            run_id=rid,
            batch_id=batch_id,
            dataset_name=dataset_name,
            load_type=load_type.upper(),
            start_time=now_dt,
            source_file=source_file,
            watermark_start=watermark_start,
        )
        with self.db.transaction() as conn:
            conn.execute(
                self.table.insert().values(
                    run_id=record.run_id,
                    batch_id=record.batch_id,
                    dataset_name=record.dataset_name,
                    load_type=record.load_type,
                    start_time=record.start_time,
                    end_time=None,
                    run_status="RUNNING",
                    source_record_count=0,
                    inserted_count=0,
                    updated_count=0,
                    rejected_count=0,
                    failed_count=0,
                    watermark_start=watermark_start,
                    watermark_end=None,
                    error_message=None,
                    source_file=source_file,
                    duration_seconds=None,
                )
            )
        return record

    def complete_run(
        self,
        run: RunRecord,
        status: str,
        source_record_count: int = 0,
        inserted_count: int = 0,
        updated_count: int = 0,
        rejected_count: int = 0,
        failed_count: int = 0,
        watermark_end: str | None = None,
        error_message: str | None = None,
    ) -> dict[str, Any]:
        end_dt = datetime.now(timezone.utc).replace(tzinfo=None)
        duration = round(max(0.0, (end_dt - run.start_time).total_seconds()), 3)
        safe_error = (
            redact_secrets(
                error_message,
                extra_secrets=[self.db.settings.password]
                if self.db.settings.password
                else None,
            )
            if error_message
            else None
        )

        # Safety guard: never allow SUCCESS if failed_count > 0 or error present
        final_status = status.upper()
        if final_status == "SUCCESS" and (failed_count > 0 or safe_error):
            final_status = "FAILED"

        payload = {
            "end_time": end_dt,
            "run_status": final_status,
            "source_record_count": int(source_record_count),
            "inserted_count": int(inserted_count),
            "updated_count": int(updated_count),
            "rejected_count": int(rejected_count),
            "failed_count": int(failed_count),
            "watermark_end": watermark_end,
            "error_message": safe_error,
            "duration_seconds": Decimal(str(duration)),
        }
        with self.db.transaction() as conn:
            conn.execute(
                self.table.update()
                .where(self.table.c.run_id == run.run_id)
                .values(**payload)
            )

        return {
            "run_id": run.run_id,
            "batch_id": run.batch_id,
            "dataset_name": run.dataset_name,
            "load_type": run.load_type,
            "start_time": run.start_time.strftime("%Y-%m-%d %H:%M:%S.%f")[:-3],
            "end_time": end_dt.strftime("%Y-%m-%d %H:%M:%S.%f")[:-3],
            "run_status": final_status,
            "source_record_count": int(source_record_count),
            "inserted_count": int(inserted_count),
            "updated_count": int(updated_count),
            "rejected_count": int(rejected_count),
            "failed_count": int(failed_count),
            "watermark_start": run.watermark_start,
            "watermark_end": watermark_end,
            "error_message": safe_error,
            "source_file": run.source_file,
            "duration_seconds": duration,
        }

    def get_run(self, run_id: str) -> dict[str, Any] | None:
        stmt = select(self.table).where(self.table.c.run_id == run_id)
        with self.db.engine.connect() as conn:
            row = conn.execute(stmt).mappings().first()
            return dict(row) if row else None

    def get_batch_runs(self, batch_id: str) -> list[dict[str, Any]]:
        stmt = (
            select(self.table)
            .where(self.table.c.batch_id == batch_id)
            .order_by(self.table.c.start_time)
        )
        with self.db.engine.connect() as conn:
            return [dict(r) for r in conn.execute(stmt).mappings().all()]

    def get_latest_runs(self, limit: int = 20) -> list[dict[str, Any]]:
        stmt = select(self.table).order_by(desc(self.table.c.start_time)).limit(limit)
        with self.db.engine.connect() as conn:
            return [dict(r) for r in conn.execute(stmt).mappings().all()]
