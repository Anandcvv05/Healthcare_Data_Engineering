"""
Configuration loader for YAML pipeline specs, dataset mappings, and env vars.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG_PATH = BASE_DIR / "config" / "config.yaml"
DEFAULT_MAPPING_PATH = BASE_DIR / "config" / "table_mapping.yaml"


@dataclass(frozen=True)
class DatabaseSettings:
    dialect: str = "mysql"
    host: str = "localhost"
    port: int = 3306
    user: str = ""
    password: str = field(default="", repr=False)
    database: str = "healthcare_dwh"
    sqlite_path: str | None = None
    pool_size: int = 5
    max_overflow: int = 10
    pool_timeout: int = 30
    pool_recycle: int = 1800
    echo_sql: bool = False
    run_control_table: str = "etl_run_control"
    watermarks_table: str = "etl_watermarks"
    rejected_table: str = "etl_rejected_records"

    def safe_summary(self) -> dict[str, Any]:
        """Return a credential-safe summary suitable for logs and reports."""
        if self.dialect == "sqlite":
            return {
                "dialect": "sqlite",
                "sqlite_path": self.sqlite_path or ":memory:",
            }
        return {
            "dialect": self.dialect,
            "host": self.host,
            "port": self.port,
            "user": self.user or "<unset>",
            "database": self.database,
            "password_configured": bool(self.password),
            "pool_size": self.pool_size,
        }


@dataclass
class ETLConfig:
    base_dir: Path
    raw_config: dict[str, Any]
    table_mapping: dict[str, Any]
    database: DatabaseSettings
    source_dir: Path
    mapping_xref_path: Path
    rejected_output_dir: Path
    summary_output_dir: Path
    logs_dir: Path

    @property
    def datasets(self) -> dict[str, dict[str, Any]]:
        return self.table_mapping.get("datasets", {})

    @property
    def incremental_datasets(self) -> list[str]:
        configured = self.raw_config.get("incremental", {}).get("enabled_datasets", [])
        return [
            name for name in self.get_ordered_dataset_names()
            if name in configured or self.datasets[name].get("incremental_enabled", False)
        ]

    @property
    def chunk_size(self) -> int:
        return int(self.raw_config.get("pipeline", {}).get("chunk_size", 500))

    @property
    def fail_fast(self) -> bool:
        return bool(self.raw_config.get("pipeline", {}).get("fail_fast", False))

    @property
    def verify_counts(self) -> bool:
        return bool(self.raw_config.get("pipeline", {}).get("verify_counts_after_load", True))

    @property
    def persist_rejected_to_db(self) -> bool:
        return bool(self.raw_config.get("pipeline", {}).get("persist_rejected_to_db", True))

    @property
    def persist_rejected_to_csv(self) -> bool:
        return bool(self.raw_config.get("pipeline", {}).get("persist_rejected_to_csv", True))

    @property
    def supported_encodings(self) -> list[str]:
        return list(
            self.raw_config.get("extraction", {}).get(
                "supported_encodings", ["utf-8", "utf-8-sig", "latin-1"]
            )
        )

    @property
    def log_level(self) -> str:
        return os.getenv(
            "ETL_LOG_LEVEL",
            str(self.raw_config.get("logging", {}).get("level", "INFO")),
        )

    def get_ordered_dataset_names(self, selected: list[str] | None = None) -> list[str]:
        """Return dataset names sorted by foreign-key topological load_order."""
        ordered = sorted(
            self.datasets.keys(),
            key=lambda n: (self.datasets[n].get("load_order", 999), n),
        )
        if selected:
            unknown = [s for s in selected if s not in self.datasets]
            if unknown:
                raise ValueError(
                    f"Unknown dataset(s): {unknown}. Available datasets: {ordered}"
                )
            selected_set = set(selected)
            return [name for name in ordered if name in selected_set]
        return ordered

    def get_dataset_spec(self, dataset_name: str) -> dict[str, Any]:
        if dataset_name not in self.datasets:
            raise KeyError(
                f"Dataset '{dataset_name}' is not defined in table_mapping.yaml"
            )
        return self.datasets[dataset_name]


def _resolve_path(base_dir: Path, raw_path: str | Path) -> Path:
    p = Path(raw_path)
    return p if p.is_absolute() else (base_dir / p)


def _load_yaml(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise FileNotFoundError(f"Configuration file not found: {path}")
    with path.open("r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    return data if isinstance(data, dict) else {}


def load_config(
    config_path: str | Path | None = None,
    mapping_path: str | Path | None = None,
    source_dir_override: str | Path | None = None,
    dialect_override: str | None = None,
    sqlite_path_override: str | Path | None = None,
    env_file: str | Path | None = None,
    base_dir: Path = BASE_DIR,
) -> ETLConfig:
    """Load YAML configs and environment variables into an ETLConfig object."""
    dotenv_target = Path(env_file) if env_file else (base_dir / ".env")
    if dotenv_target.exists():
        load_dotenv(dotenv_target, override=False)

    cfg_path = _resolve_path(base_dir, config_path or DEFAULT_CONFIG_PATH)
    map_path = _resolve_path(base_dir, mapping_path or DEFAULT_MAPPING_PATH)

    raw_cfg = _load_yaml(cfg_path)
    mapping_cfg = _load_yaml(map_path)

    pipeline_cfg = raw_cfg.get("pipeline", {})
    db_cfg = raw_cfg.get("database", {})
    db_tables = db_cfg.get("tables", {})

    dialect = (
        dialect_override
        or os.getenv("DB_DIALECT")
        or db_cfg.get("dialect", "mysql")
    ).strip().lower()

    sqlite_path = (
        str(sqlite_path_override)
        if sqlite_path_override is not None
        else os.getenv("DB_SQLITE_PATH")
    )

    db_settings = DatabaseSettings(
        dialect=dialect,
        host=os.getenv("DB_HOST", "localhost"),
        port=int(os.getenv("DB_PORT", "3306")),
        user=os.getenv("DB_USER", ""),
        password=os.getenv("DB_PASSWORD", ""),
        database=os.getenv("DB_NAME", "healthcare_dwh"),
        sqlite_path=sqlite_path,
        pool_size=int(os.getenv("DB_POOL_SIZE", str(db_cfg.get("pool_size", 5)))),
        max_overflow=int(os.getenv("DB_MAX_OVERFLOW", str(db_cfg.get("max_overflow", 10)))),
        pool_timeout=int(os.getenv("DB_POOL_TIMEOUT", str(db_cfg.get("pool_timeout", 30)))),
        pool_recycle=int(os.getenv("DB_POOL_RECYCLE", str(db_cfg.get("pool_recycle", 1800)))),
        echo_sql=bool(db_cfg.get("echo_sql", False)),
        run_control_table=str(db_tables.get("run_control", "etl_run_control")),
        watermarks_table=str(db_tables.get("watermarks", "etl_watermarks")),
        rejected_table=str(db_tables.get("rejected_records", "etl_rejected_records")),
    )

    raw_source = (
        source_dir_override
        or os.getenv("ETL_SOURCE_DIR")
        or pipeline_cfg.get("default_source_dir", "data/clean")
    )

    return ETLConfig(
        base_dir=base_dir,
        raw_config=raw_cfg,
        table_mapping=mapping_cfg,
        database=db_settings,
        source_dir=_resolve_path(base_dir, raw_source),
        mapping_xref_path=_resolve_path(
            base_dir,
            pipeline_cfg.get("mapping_xref_path", "data/mapping/patient_identity_xref.csv"),
        ),
        rejected_output_dir=_resolve_path(
            base_dir,
            pipeline_cfg.get("rejected_output_dir", "reports/etl/rejected"),
        ),
        summary_output_dir=_resolve_path(
            base_dir,
            pipeline_cfg.get("summary_output_dir", "reports/etl"),
        ),
        logs_dir=_resolve_path(base_dir, pipeline_cfg.get("logs_dir", "logs")),
    )
