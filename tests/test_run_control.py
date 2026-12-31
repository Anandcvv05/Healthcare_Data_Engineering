"""Tests for ETL run control, batch IDs, watermarks, and secret redaction."""

from __future__ import annotations

from src.etl.database import DatabaseManager
from src.etl.logger import redact_secrets
from src.etl.run_control import RunControlManager, generate_batch_id, generate_run_id
from src.etl.watermark import WatermarkManager


def test_unique_batch_and_run_ids() -> None:
    bids = {generate_batch_id() for _ in range(20)}
    rids = {generate_run_id("appointments", seq=i) for i in range(20)}
    assert len(bids) == 20
    assert len(rids) == 20


def test_run_control_lifecycle_and_safety_guard(db_manager: DatabaseManager) -> None:
    ctrl = RunControlManager(db_manager)
    batch_id = generate_batch_id()
    rec = ctrl.start_run(batch_id=batch_id, dataset_name="appointments", load_type="FULL")
    assert ctrl.get_run(rec.run_id)["run_status"] == "RUNNING"

    # Attempting to mark SUCCESS with failed_count > 0 must downgrade to FAILED
    done = ctrl.complete_run(
        rec,
        status="SUCCESS",
        source_record_count=10,
        inserted_count=8,
        failed_count=2,
        error_message="Simulated partial error with password=SuperSecret123",
    )
    assert done["run_status"] == "FAILED"
    assert "SuperSecret123" not in done["error_message"]
    assert "***REDACTED***" in done["error_message"]


def test_watermark_persistence_and_update(db_manager: DatabaseManager) -> None:
    wm = WatermarkManager(db_manager)
    assert wm.get_watermark("visits") is None
    wm.upsert_watermark(
        dataset_name="visits",
        watermark_column="visit_datetime",
        watermark_value="2025-12-10 12:00:00",
        run_id="RUN-1",
        batch_id="BATCH-1",
        total_records_tracked=100,
    )
    state = wm.get_watermark("visits")
    assert state is not None
    assert state.last_watermark_value == "2025-12-10 12:00:00"
    assert state.total_records_tracked == 100


def test_secret_redaction_patterns() -> None:
    url = "mysql+mysqlconnector://admin:MyP@ssw0rd@localhost:3306/healthcare_dwh"
    assert "MyP@ssw0rd" not in redact_secrets(url, extra_secrets=["MyP@ssw0rd"])
    msg = "Connection failed: password=TopSecretValue"
    assert "TopSecretValue" not in redact_secrets(msg)
