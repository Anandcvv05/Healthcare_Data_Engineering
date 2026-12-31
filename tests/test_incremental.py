"""Tests for hybrid incremental loading (appointments & visits)."""

from __future__ import annotations

import pandas as pd

from src.etl.config import ETLConfig
from src.etl.database import DatabaseManager
from src.etl.incremental import build_incremental_plan, choose_watermark_column
from src.etl.pipeline import HealthcareETLPipeline
from src.etl.transform import add_record_hashes
from src.etl.watermark import WatermarkManager


def test_auto_selects_updated_at_when_present(etl_config: ETLConfig) -> None:
    spec = etl_config.get_dataset_spec("appointments")
    df_no_upd = pd.DataFrame(columns=spec["columns"])
    col, strategy = choose_watermark_column(df_no_upd, spec)
    assert col == "appointment_datetime"
    assert strategy == "hybrid_watermark_and_hash"

    df_with_upd = pd.DataFrame(columns=spec["columns"] + ["updated_at"])
    col2, strategy2 = choose_watermark_column(df_with_upd, spec)
    assert col2 == "updated_at"
    assert strategy2 == "updated_at_watermark_and_hash"


def test_incremental_detects_new_updated_unchanged_late_and_same_ts(etl_config: ETLConfig) -> None:
    spec = etl_config.get_dataset_spec("appointments")
    base_rows = [
        {
            "appointment_id": "APT-00001",
            "patient_id": "PAT-0001",
            "department_id": "DEPT-001",
            "doctor_id": "DOC-001",
            "appointment_datetime": "2025-12-01 10:00:00",
            "appointment_type": "Outpatient",
            "status": "Scheduled",
            "reason_for_visit": "Checkup",
            "canonical_patient_id": "CAN-PAT-0001",
        },
        {
            "appointment_id": "APT-00002",
            "patient_id": "PAT-0001",
            "department_id": "DEPT-001",
            "doctor_id": "DOC-001",
            "appointment_datetime": "2025-12-10 15:00:00",
            "appointment_type": "Outpatient",
            "status": "Scheduled",
            "reason_for_visit": "Followup",
            "canonical_patient_id": "CAN-PAT-0001",
        },
    ]
    existing_df = add_record_hashes(pd.DataFrame(base_rows), spec["columns"])
    existing_hashes = dict(zip(existing_df["appointment_id"], existing_df["record_hash"]))

    incoming_rows = [
        base_rows[0],  # UNCHANGED
        {**base_rows[1], "status": "Completed"},  # UPDATED (no updated_at column!)
        {  # NEW late-arriving record (older timestamp than watermark)
            "appointment_id": "APT-00003",
            "patient_id": "PAT-0001",
            "department_id": "DEPT-001",
            "doctor_id": "DOC-001",
            "appointment_datetime": "2025-11-15 09:00:00",
            "appointment_type": "Emergency",
            "status": "Completed",
            "reason_for_visit": "Late sync",
            "canonical_patient_id": "CAN-PAT-0001",
        },
        {  # NEW same-timestamp record
            "appointment_id": "APT-00004",
            "patient_id": "PAT-0001",
            "department_id": "DEPT-001",
            "doctor_id": "DOC-001",
            "appointment_datetime": "2025-12-10 15:00:00",
            "appointment_type": "Outpatient",
            "status": "Scheduled",
            "reason_for_visit": "Same ts slot",
            "canonical_patient_id": "CAN-PAT-0001",
        },
    ]
    incoming_df = add_record_hashes(pd.DataFrame(incoming_rows), spec["columns"])
    plan = build_incremental_plan(
        dataset_name="appointments",
        valid_df=incoming_df,
        spec=spec,
        existing_hashes=existing_hashes,
        last_watermark="2025-12-10 15:00:00",
    )
    assert len(plan.to_insert_df) == 2
    assert len(plan.to_update_df) == 1
    assert plan.unchanged_count == 1
    assert plan.late_arriving_count == 1  # APT-00003 (new, older than watermark)
    assert plan.same_timestamp_count == 2  # APT-00002 (updated) + APT-00004 (new) at exact watermark
    assert plan.to_update_df["appointment_id"].iloc[0] == "APT-00002"
    assert plan.watermark_end == "2025-12-10 15:00:00"


def test_incremental_end_to_end_appointments_and_visits(
    etl_config: ETLConfig,
    db_manager: DatabaseManager,
    isolated_source_dir,
) -> None:
    etl_config.source_dir = isolated_source_dir
    pipe = HealthcareETLPipeline(config=etl_config, db_manager=db_manager)

    # Initial full load
    s1 = pipe.run(mode="full", write_reports=False)
    assert s1.overall_status == "SUCCESS"
    assert db_manager.get_row_count("stg_appointment") == 320
    assert db_manager.get_row_count("stg_visit") == 260

    wm_mgr = WatermarkManager(db_manager)
    appt_wm_before = wm_mgr.get_watermark("appointments").last_watermark_value
    visit_wm_before = wm_mgr.get_watermark("visits").last_watermark_value

    # Mutate appointments.csv: update 1 existing, add 1 new future, add 1 late-arriving, add 1 duplicate
    appt_path = isolated_source_dir / "appointments.csv"
    appt_df = pd.read_csv(appt_path, dtype=str, keep_default_na=False)
    appt_df.loc[appt_df["appointment_id"] == "APT-00001", "status"] = "Cancelled"
    new_future = dict(appt_df.iloc[0])
    new_future["appointment_id"] = "APT-90001"
    new_future["appointment_datetime"] = "2025-12-20 09:00:00"
    new_future["status"] = "Scheduled"
    new_late = dict(appt_df.iloc[0])
    new_late["appointment_id"] = "APT-90002"
    new_late["appointment_datetime"] = "2024-02-01 08:30:00"
    new_late["status"] = "Completed"
    dup_row = dict(appt_df.iloc[1])
    appt_df = pd.concat([appt_df, pd.DataFrame([new_future, new_late, dup_row])], ignore_index=True)
    appt_df.to_csv(appt_path, index=False)

    # Mutate visits.csv: update 1 existing, add 1 new referencing APT-90001
    visit_path = isolated_source_dir / "visits.csv"
    visit_df = pd.read_csv(visit_path, dtype=str, keep_default_na=False)
    visit_df.loc[visit_df["visit_id"] == "VIS-00001", "diagnosis"] = "Updated Diagnosis"
    new_visit = dict(visit_df.iloc[0])
    new_visit["visit_id"] = "VIS-90001"
    new_visit["appointment_id"] = "APT-90001"
    new_visit["visit_datetime"] = "2025-12-20 09:30:00"
    visit_df = pd.concat([visit_df, pd.DataFrame([new_visit])], ignore_index=True)
    visit_df.to_csv(visit_path, index=False)

    # Run incremental mode
    s2 = pipe.run(mode="incremental", write_reports=False)
    assert s2.overall_status == "SUCCESS"
    by_ds = {r["dataset_name"]: r for r in s2.dataset_results}

    assert by_ds["appointments"]["inserted_count"] == 2
    assert by_ds["appointments"]["updated_count"] == 1
    assert by_ds["appointments"]["unchanged_count"] == 319
    assert by_ds["appointments"]["rejected_count"] == 1  # duplicate caught
    assert by_ds["appointments"]["late_arriving_count"] == 2  # APT-00001 (retroactive update) + APT-90002 (new late arrival)
    assert db_manager.get_row_count("stg_appointment") == 322

    assert by_ds["visits"]["inserted_count"] == 1
    assert by_ds["visits"]["updated_count"] == 1
    assert by_ds["visits"]["unchanged_count"] == 259
    assert db_manager.get_row_count("stg_visit") == 261

    # Watermarks advanced strictly to new max
    assert wm_mgr.get_watermark("appointments").last_watermark_value == "2025-12-20 09:00:00"
    assert wm_mgr.get_watermark("appointments").last_watermark_value > appt_wm_before
    assert wm_mgr.get_watermark("visits").last_watermark_value == "2025-12-20 09:30:00"
    assert wm_mgr.get_watermark("visits").last_watermark_value > visit_wm_before

    # Rerun incremental with zero changes -> 0 inserts, 0 updates
    s3 = pipe.run(mode="incremental", write_reports=False)
    assert s3.total_inserted == 0
    assert s3.total_updated == 0
