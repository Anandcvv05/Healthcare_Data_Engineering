"""
Persistent watermark state manager backed by the `etl_watermarks` table.

Watermarks advance ONLY after a successful transactional load, ensuring safe
recovery and restartability after failed or interrupted runs.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.engine import Connection

from src.etl.database import DatabaseManager


@dataclass(frozen=True)
class WatermarkState:
    dataset_name: str
    watermark_column: str
    last_watermark_value: str | None
    last_successful_run_id: str | None
    last_batch_id: str | None
    strategy: str
    total_records_tracked: int
    updated_at: datetime | None


class WatermarkManager:
    """Read and atomically advance persistent watermarks."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db
        self.table = db.get_table(db.settings.watermarks_table)

    def get_watermark(
        self,
        dataset_name: str,
        conn: Connection | None = None,
    ) -> WatermarkState | None:
        stmt = select(self.table).where(self.table.c.dataset_name == dataset_name)
        if conn is not None:
            row = conn.execute(stmt).mappings().first()
        else:
            with self.db.engine.connect() as active_conn:
                row = active_conn.execute(stmt).mappings().first()

        if not row:
            return None
        return WatermarkState(
            dataset_name=row["dataset_name"],
            watermark_column=row["watermark_column"],
            last_watermark_value=row["last_watermark_value"],
            last_successful_run_id=row["last_successful_run_id"],
            last_batch_id=row["last_batch_id"],
            strategy=row["strategy"],
            total_records_tracked=int(row["total_records_tracked"] or 0),
            updated_at=row["updated_at"],
        )

    def upsert_watermark(
        self,
        dataset_name: str,
        watermark_column: str,
        watermark_value: str | None,
        run_id: str,
        batch_id: str,
        strategy: str = "hybrid_watermark_and_hash",
        total_records_tracked: int = 0,
        conn: Connection | None = None,
    ) -> None:
        """
        Persist updated watermark state inside the caller's transaction when
        `conn` is supplied so rollback automatically reverts watermark changes.
        """
        now_dt = datetime.now(timezone.utc).replace(tzinfo=None)
        values: dict[str, Any] = {
            "dataset_name": dataset_name,
            "watermark_column": watermark_column,
            "last_watermark_value": watermark_value,
            "last_successful_run_id": run_id,
            "last_batch_id": batch_id,
            "strategy": strategy,
            "total_records_tracked": int(total_records_tracked),
            "updated_at": now_dt,
        }

        def _exec(active_conn: Connection) -> None:
            existing = active_conn.execute(
                select(self.table.c.dataset_name).where(
                    self.table.c.dataset_name == dataset_name
                )
            ).first()
            if existing:
                active_conn.execute(
                    self.table.update()
                    .where(self.table.c.dataset_name == dataset_name)
                    .values(**{k: v for k, v in values.items() if k != "dataset_name"})
                )
            else:
                active_conn.execute(self.table.insert().values(**values))

        if conn is not None:
            _exec(conn)
        else:
            with self.db.transaction() as active_conn:
                _exec(active_conn)

    def list_all(self) -> list[dict[str, Any]]:
        stmt = select(self.table).order_by(self.table.c.dataset_name)
        with self.db.engine.connect() as conn:
            return [dict(r) for r in conn.execute(stmt).mappings().all()]
