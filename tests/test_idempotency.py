"""
Idempotency & recovery test suite covering ALL 10 required verification scenarios:
  TEST 1:  Run full pipeline for the first time
  TEST 2:  Run the same pipeline again
  TEST 3:  Confirm no duplicate records are created
  TEST 4:  Confirm unchanged records are not unnecessarily updated
  TEST 5:  Change an existing record and verify incremental update behaviour
  TEST 6:  Insert a new record and verify incremental insertion
  TEST 7:  Simulate a failed transaction
  TEST 8:  Restart the pipeline and verify safe recovery
  TEST 9:  Confirm watermarks advance only after successful processing
  TEST 10: Verify ETL run-control statistics
"""

from __future__ import annotations

from unittest.mock import patch

import pandas as pd
from sqlalchemy import select

from src.etl.config import ETLConfig
from src.etl.database import DatabaseManager
from src.etl.pipeline import HealthcareETLPipeline
from src.etl.run_control import RunControlManager
from src.etl.watermark import WatermarkManager


def test_all_ten_idempotency_and_recovery_scenarios(
    etl_config: ETLConfig,
    db_manager: DatabaseManager,
    isolated_source_dir,
) -> None:
    etl_config.source_dir = isolated_source_dir
    pipe = HealthcareETLPipeline(config=etl_config, db_manager=db_manager)
    run_ctrl = RunControlManager(db_manager)
    wm_mgr = WatermarkManager(db_manager)

    # TEST 1: Run full pipeline for the first time
    run1 = pipe.run(mode="full", write_reports=False)
    assert run1.overall_status == "SUCCESS"
    assert run1.total_datasets == 10
    assert run1.total_inserted == 1938
    assert run1.total_updated == 0
    assert run1.total_rejected == 0

    appt_table = db_manager.get_table("stg_appointment")
    with db_manager.engine.connect() as conn:
        apt1_before = conn.execute(
            select(appt_table.c.etl_updated_at, appt_table.c.record_hash).where(
                appt_table.c.appointment_id == "APT-00001"
            )
        ).mappings().one()

    # TEST 2: Run the same pipeline again
    run2 = pipe.run(mode="full", write_reports=False)
    assert run2.overall_status == "SUCCESS"
    assert run2.total_inserted == 0
    assert run2.total_updated == 0
    assert run2.total_unchanged == 1938

    # TEST 3: Confirm no duplicate records are created
    expected_counts = {
        "stg_department": 10,
        "stg_patient": 198,
        "stg_appointment": 320,
        "stg_visit": 260,
        "stg_lab_order": 220,
        "stg_prescription": 230,
        "stg_pharmacy_dispensing": 197,
        "stg_bill": 240,
        "stg_payment": 178,
        "stg_admission": 85,
    }
    for tbl, expected in expected_counts.items():
        assert db_manager.get_row_count(tbl) == expected

    # TEST 4: Confirm unchanged records are not unnecessarily updated
    with db_manager.engine.connect() as conn:
        apt1_after = conn.execute(
            select(appt_table.c.etl_updated_at, appt_table.c.record_hash).where(
                appt_table.c.appointment_id == "APT-00001"
            )
        ).mappings().one()
    assert apt1_after["etl_updated_at"] == apt1_before["etl_updated_at"]
    assert apt1_after["record_hash"] == apt1_before["record_hash"]

    # TEST 5: Change an existing record and verify incremental update behaviour
    appt_path = isolated_source_dir / "appointments.csv"
    appt_df = pd.read_csv(appt_path, dtype=str, keep_default_na=False)
    appt_df.loc[appt_df["appointment_id"] == "APT-00001", "status"] = "No-Show"
    appt_df.to_csv(appt_path, index=False)

    run3 = pipe.run(mode="incremental", datasets=["appointments"], write_reports=False)
    assert run3.overall_status == "SUCCESS"
    assert run3.total_inserted == 0
    assert run3.total_updated == 1
    assert run3.total_unchanged == 319
    with db_manager.engine.connect() as conn:
        apt1_upd = conn.execute(
            select(appt_table.c.status, appt_table.c.record_hash).where(
                appt_table.c.appointment_id == "APT-00001"
            )
        ).mappings().one()
    assert apt1_upd["status"] == "No-Show"
    assert apt1_upd["record_hash"] != apt1_before["record_hash"]

    # TEST 6: Insert a new record and verify incremental insertion
    wm_before_insert = wm_mgr.get_watermark("appointments").last_watermark_value
    new_row = dict(appt_df.iloc[0])
    new_row["appointment_id"] = "APT-99001"
    new_row["appointment_datetime"] = "2025-12-25 14:00:00"
    new_row["status"] = "Scheduled"
    appt_df = pd.concat([appt_df, pd.DataFrame([new_row])], ignore_index=True)
    appt_df.to_csv(appt_path, index=False)

    # TEST 7: Simulate a failed transaction AFTER modifying CSV (adds APT-99001)
    with patch(
        "src.etl.load._execute_dialect_upsert",
        side_effect=RuntimeError("SIMULATED_DB_WRITE_FAILURE"),
    ):
        run4_failed = pipe.run(mode="incremental", datasets=["appointments"], write_reports=False)
    assert run4_failed.overall_status == "FAILED"
    assert run4_failed.exit_code == 1
    assert db_manager.get_row_count("stg_appointment") == 320  # rolled back!

    # TEST 9 (part A): Confirm watermark did NOT advance on failed transaction
    wm_after_failure = wm_mgr.get_watermark("appointments").last_watermark_value
    assert wm_after_failure == wm_before_insert

    # TEST 8: Restart the pipeline and verify safe recovery
    run5_recovered = pipe.run(mode="incremental", datasets=["appointments"], write_reports=False)
    assert run5_recovered.overall_status == "SUCCESS"
    assert run5_recovered.total_inserted == 1
    assert run5_recovered.total_updated == 0
    assert db_manager.get_row_count("stg_appointment") == 321

    # TEST 9 (part B): Confirm watermark DID advance after successful processing
    wm_after_recovery = wm_mgr.get_watermark("appointments").last_watermark_value
    assert wm_after_recovery == "2025-12-25 14:00:00"

    # TEST 10: Verify ETL run-control statistics
    all_runs = run_ctrl.get_latest_runs(limit=50)
    assert len(all_runs) == 10 + 10 + 1 + 1 + 1  # 23 tracked dataset runs across 5 batches
    failed_runs = [r for r in all_runs if r["batch_id"] == run4_failed.batch_id]
    assert len(failed_runs) == 1
    assert failed_runs[0]["run_status"] == "FAILED"
    assert "SIMULATED_DB_WRITE_FAILURE" in failed_runs[0]["error_message"]
    assert failed_runs[0]["failed_count"] == 321
    assert failed_runs[0]["inserted_count"] == 0

    recovered_runs = [r for r in all_runs if r["batch_id"] == run5_recovered.batch_id]
    assert len(recovered_runs) == 1
    assert recovered_runs[0]["run_status"] == "SUCCESS"
    assert recovered_runs[0]["inserted_count"] == 1
    assert recovered_runs[0]["watermark_end"] == "2025-12-25 14:00:00"
