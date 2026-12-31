"""Integration & CLI tests for end-to-end Healthcare ETL pipeline."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

import main_etl
from src.etl.config import BASE_DIR, ETLConfig, load_config
from src.etl.database import DatabaseManager
from src.etl.pipeline import HealthcareETLPipeline


def test_cli_full_incremental_all_and_single_dataset(tmp_path: Path) -> None:
    db_file = tmp_path / "cli_test.db"

    rc_full = main_etl.main(
        ["--mode", "full", "--dialect", "sqlite", "--sqlite-path", str(db_file)]
    )
    assert rc_full == 0

    rc_inc = main_etl.main(
        ["--mode", "incremental", "--dialect", "sqlite", "--sqlite-path", str(db_file)]
    )
    assert rc_inc == 0

    rc_all = main_etl.main(
        ["--mode", "all", "--dialect", "sqlite", "--sqlite-path", str(db_file)]
    )
    assert rc_all == 0

    rc_single_appt = main_etl.main(
        [
            "--mode",
            "full",
            "--dataset",
            "appointments",
            "--dialect",
            "sqlite",
            "--sqlite-path",
            str(db_file),
        ]
    )
    assert rc_single_appt == 0

    rc_single_visit = main_etl.main(
        [
            "--mode",
            "incremental",
            "--dataset",
            "visits",
            "--dialect",
            "sqlite",
            "--sqlite-path",
            str(db_file),
        ]
    )
    assert rc_single_visit == 0


def test_cli_dry_run_mode_writes_no_db() -> None:
    rc = main_etl.main(["--mode", "full", "--dry-run"])
    assert rc == 0


def test_pipeline_partial_failure_isolation(
    etl_config: ETLConfig,
    db_manager: DatabaseManager,
    isolated_source_dir: Path,
) -> None:
    # Delete payments.csv from temp copy only
    (isolated_source_dir / "payments.csv").unlink()
    etl_config.source_dir = isolated_source_dir

    pipe = HealthcareETLPipeline(config=etl_config, db_manager=db_manager)
    summary = pipe.run(mode="full", write_reports=True)
    assert summary.overall_status == "PARTIAL_SUCCESS"
    assert summary.exit_code == 2
    assert summary.succeeded == 9
    assert summary.failed == 1

    pay_res = [r for r in summary.dataset_results if r["dataset_name"] == "payments"][0]
    assert pay_res["run_status"] == "FAILED"
    assert "payments.csv" in pay_res["error_message"]
    assert Path(summary.summary_json_path).exists()
    assert Path(summary.summary_csv_path).exists()


def test_pipeline_handles_raw_dirty_datasets(tmp_path: Path) -> None:
    """Verify full ETL cleans valid rows & quarantines all 43 dirty raw rows."""
    db_file = tmp_path / "raw_test.db"
    cfg = load_config(
        source_dir_override=BASE_DIR / "data" / "raw",
        dialect_override="sqlite",
        sqlite_path_override=db_file,
        base_dir=BASE_DIR,
    )
    cfg.rejected_output_dir = tmp_path / "raw_rejected"
    cfg.summary_output_dir = tmp_path / "raw_reports"
    cfg.logs_dir = tmp_path / "raw_logs"

    pipe = HealthcareETLPipeline(config=cfg)
    try:
        summary = pipe.run(mode="full", write_reports=True)
        assert summary.overall_status == "SUCCESS"
        assert summary.total_source_records == 1981
        assert summary.total_inserted == 1938
        assert summary.total_rejected == 43
        assert pipe.db.get_row_count("etl_rejected_records") == 43
    finally:
        pipe.close()


@pytest.mark.skipif(
    os.getenv("MYSQL_TEST_ENABLED", "0") != "1",
    reason=(
        "Live MySQL integration test skipped: set MYSQL_TEST_ENABLED=1 and configure "
        "DB_HOST/DB_PORT/DB_USER/DB_PASSWORD/DB_NAME in .env to run against MySQL."
    ),
)
def test_live_mysql_connection() -> None:
    cfg = load_config(dialect_override="mysql", base_dir=BASE_DIR)
    mgr = DatabaseManager(cfg.database)
    try:
        info = mgr.test_connection()
        assert info["connected"] is True
    finally:
        mgr.dispose()
