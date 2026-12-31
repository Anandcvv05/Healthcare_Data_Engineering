"""Shared pytest fixtures for isolated ETL testing (never touches team DB)."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from src.etl.config import BASE_DIR, ETLConfig, load_config
from src.etl.database import DatabaseManager
from src.etl.logger import setup_logger
from src.etl.pipeline import HealthcareETLPipeline


@pytest.fixture
def repo_root() -> Path:
    return BASE_DIR


@pytest.fixture
def etl_config(tmp_path: Path) -> ETLConfig:
    """Return an isolated ETLConfig backed by a temporary SQLite database."""
    db_file = tmp_path / "test_healthcare_dwh.db"
    cfg = load_config(
        source_dir_override=BASE_DIR / "data" / "clean",
        dialect_override="sqlite",
        sqlite_path_override=db_file,
        base_dir=BASE_DIR,
    )
    cfg.rejected_output_dir = tmp_path / "rejected"
    cfg.summary_output_dir = tmp_path / "reports"
    cfg.logs_dir = tmp_path / "logs"
    return cfg


@pytest.fixture
def isolated_source_dir(tmp_path: Path) -> Path:
    """Copy all 10 clean CSVs into a mutable temp dir for mutation tests."""
    dest = tmp_path / "clean_copy"
    shutil.copytree(BASE_DIR / "data" / "clean", dest)
    return dest


@pytest.fixture
def db_manager(etl_config: ETLConfig) -> DatabaseManager:
    logger = setup_logger(
        name=f"test_etl_{etl_config.database.sqlite_path}",
        logs_dir=etl_config.logs_dir,
        console=False,
    )
    mgr = DatabaseManager(etl_config.database, logger=logger)
    mgr.ensure_schema()
    yield mgr
    mgr.dispose()


@pytest.fixture
def pipeline(etl_config: ETLConfig, db_manager: DatabaseManager) -> HealthcareETLPipeline:
    logger = setup_logger(
        name=f"test_pipe_{etl_config.database.sqlite_path}",
        logs_dir=etl_config.logs_dir,
        console=False,
    )
    pipe = HealthcareETLPipeline(config=etl_config, logger=logger, db_manager=db_manager)
    return pipe
