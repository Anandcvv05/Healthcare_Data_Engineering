"""
Reusable database & data-source manager for Member 4 analytics and dashboard.

Connects to Member 2/3's actual MySQL warehouse (`healthcare_dwh`) via
SQLAlchemy + mysql-connector-python using environment variables:
  DB_HOST, DB_PORT, DB_USER, DB_PASSWORD, DB_NAME
(plus optional DB_DIALECT=sqlite and DB_SQLITE_PATH for isolated tests/demos).

When MySQL credentials are unconfigured or the server is unreachable,
gracefully loads the actual team repository datasets (`data/clean/*.csv`,
`data/raw/*.csv`, `data/quarantine/*.csv`, `data/mapping/patient_identity_xref.csv`,
`reports/dataset_inspection_summary.csv`, `reports/data_quality_profiling_report.json`,
and `reports/etl/etl_summary_*.json`) and clearly labels the session as offline
source mode — never fabricating fake data or hardcoding KPIs.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pandas as pd
from dotenv import load_dotenv
from sqlalchemy import Engine, create_engine, inspect, text
from sqlalchemy.engine import URL
from sqlalchemy.exc import SQLAlchemyError

try:
    from src.etl.logger import redact_secrets
except Exception:  # pragma: no cover - fallback if etl module unavailable
    def redact_secrets(message: str, extra_secrets: list[str] | None = None) -> str:
        out = str(message)
        for s in extra_secrets or []:
            if s:
                out = out.replace(s, "***")
        return re.sub(r"(?i)(password|passwd|pwd)=([^;\s&]+)", r"\1=***", out)

BASE_DIR = Path(__file__).resolve().parents[2]

# Logical dataset name -> actual Member 3 staging table name
DATASET_TO_STAGING: dict[str, str] = {
    "department_master": "stg_department",
    "patient_master": "stg_patient",
    "appointments": "stg_appointment",
    "visits": "stg_visit",
    "lab_orders": "stg_lab_order",
    "prescriptions": "stg_prescription",
    "pharmacy_dispensing": "stg_pharmacy_dispensing",
    "bills": "stg_bill",
    "payments": "stg_payment",
    "admissions_discharge": "stg_admission",
}

DATE_COLUMNS_BY_DATASET: dict[str, list[str]] = {
    "department_master": ["created_date"],
    "patient_master": ["date_of_birth", "registered_date"],
    "appointments": ["appointment_datetime"],
    "visits": ["visit_datetime"],
    "lab_orders": ["order_datetime", "result_datetime"],
    "prescriptions": ["prescribed_date"],
    "pharmacy_dispensing": ["dispensed_datetime"],
    "bills": ["bill_date"],
    "payments": ["payment_datetime"],
    "admissions_discharge": ["admission_datetime", "discharge_datetime"],
}


@dataclass(frozen=True)
class AnalyticsDBConfig:
    dialect: str = "mysql"
    host: str = "localhost"
    port: int = 3306
    user: str = ""
    password: str = field(default="", repr=False)
    database: str = "healthcare_dwh"
    sqlite_path: str | None = None

    @classmethod
    def from_env(
        cls,
        env_file: Path | None = None,
        base_dir: Path = BASE_DIR,
        dialect_override: str | None = None,
        sqlite_path_override: str | Path | None = None,
    ) -> "AnalyticsDBConfig":
        target_env = env_file or (base_dir / ".env")
        if target_env.exists():
            load_dotenv(target_env, override=False)
        dialect = (dialect_override or os.getenv("DB_DIALECT", "mysql")).strip().lower()
        sqlite_path = (
            str(sqlite_path_override)
            if sqlite_path_override is not None
            else os.getenv("DB_SQLITE_PATH")
        )
        raw_port = os.getenv("DB_PORT", "3306")
        try:
            port = int(raw_port)
        except ValueError:
            port = 3306
        return cls(
            dialect=dialect,
            host=os.getenv("DB_HOST", "localhost"),
            port=port,
            user=os.getenv("DB_USER", ""),
            password=os.getenv("DB_PASSWORD", ""),
            database=os.getenv("DB_NAME", "healthcare_dwh"),
            sqlite_path=sqlite_path,
        )

    def safe_summary(self) -> dict[str, Any]:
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
        }


@dataclass
class AnalyticsDatasetBundle:
    """Unified container returned to analytics modules and the Streamlit dashboard."""

    tables: dict[str, pd.DataFrame]
    raw_tables: dict[str, pd.DataFrame]
    quarantine_tables: dict[str, pd.DataFrame]
    xref: pd.DataFrame
    dq_summary: pd.DataFrame
    dq_profiling_json: dict[str, Any]
    etl_runs: pd.DataFrame
    etl_watermarks: pd.DataFrame
    etl_rejected: pd.DataFrame
    source_meta: dict[str, Any]


def _parse_dates(df: pd.DataFrame, dataset_name: str) -> pd.DataFrame:
    out = df.copy()
    for col in DATE_COLUMNS_BY_DATASET.get(dataset_name, []):
        if col in out.columns:
            out[col] = pd.to_datetime(out[col], errors="coerce")
    return out


class AnalyticsDatabaseManager:
    """Parameterized SQLAlchemy connection manager for Member 4 analytics."""

    def __init__(self, config: AnalyticsDBConfig | None = None) -> None:
        self.config = config or AnalyticsDBConfig.from_env()
        self._engine: Engine | None = None

    def sanitize_error(self, err: Exception | str) -> str:
        return redact_secrets(
            str(err),
            extra_secrets=[self.config.password] if self.config.password else None,
        )

    def _build_engine(self) -> Engine:
        cfg = self.config
        if cfg.dialect == "mysql":
            if not cfg.user:
                raise RuntimeError(
                    "DB_USER is not configured. Copy .env.example to .env and set "
                    "DB_HOST, DB_PORT, DB_USER, DB_PASSWORD, and DB_NAME for live MySQL."
                )
            url = URL.create(
                drivername="mysql+mysqlconnector",
                username=cfg.user,
                password=cfg.password or None,
                host=cfg.host,
                port=cfg.port,
                database=cfg.database,
                query={"charset": "utf8mb4"},
            )
            return create_engine(
                url,
                pool_pre_ping=True,
                pool_size=3,
                max_overflow=5,
                pool_recycle=1800,
                connect_args={"connection_timeout": 5},
                future=True,
            )
        if cfg.dialect == "sqlite":
            path = cfg.sqlite_path or ":memory:"
            if path != ":memory:":
                p = Path(path)
                p.parent.mkdir(parents=True, exist_ok=True)
                return create_engine(
                    f"sqlite:///{p.as_posix()}",
                    connect_args={"check_same_thread": False},
                    future=True,
                )
            return create_engine(
                "sqlite:///:memory:",
                connect_args={"check_same_thread": False},
                future=True,
            )
        raise RuntimeError(f"Unsupported DB_DIALECT '{cfg.dialect}'. Use 'mysql' or 'sqlite'.")

    @property
    def engine(self) -> Engine:
        if self._engine is None:
            self._engine = self._build_engine()
        return self._engine

    def test_connection(self) -> tuple[bool, str]:
        """Lightweight SELECT 1 probe; never exposes secrets."""
        try:
            with self.engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            return True, f"Connected ({self.config.dialect}: {self.config.database if self.config.dialect == 'mysql' else self.config.sqlite_path})"
        except Exception as exc:
            return False, self.sanitize_error(exc)

    def available_tables(self) -> list[str]:
        return sorted(inspect(self.engine).get_table_names())

    def execute_query(self, sql: str, params: dict[str, Any] | None = None) -> pd.DataFrame:
        """Execute a parameterized SELECT query and return a DataFrame."""
        with self.engine.connect() as conn:
            return pd.read_sql_query(text(sql), conn, params=params or {})

    def load_staging_tables(self) -> dict[str, pd.DataFrame]:
        tables_present = set(self.available_tables())
        loaded: dict[str, pd.DataFrame] = {}
        for ds_name, stg_table in DATASET_TO_STAGING.items():
            if stg_table in tables_present:
                df = self.execute_query(f"SELECT * FROM {stg_table}")
                loaded[ds_name] = _parse_dates(df, ds_name)
        return loaded

    def dispose(self) -> None:
        if self._engine is not None:
            self._engine.dispose()
            self._engine = None


def _load_csv_folder(folder: Path, parse_dates: bool = False) -> dict[str, pd.DataFrame]:
    result: dict[str, pd.DataFrame] = {}
    if not folder.exists():
        return result
    for ds_name in DATASET_TO_STAGING:
        exact = folder / f"{ds_name}.csv"
        quar = folder / f"{ds_name}_quarantined.csv"
        target = exact if exact.exists() else (quar if quar.exists() else None)
        if target is not None:
            df = pd.read_csv(target)
            result[ds_name] = _parse_dates(df, ds_name) if parse_dates else df
    return result


def _load_etl_reports_from_disk(base_dir: Path) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Reconstruct ETL run history from Member 3's persisted JSON/CSV batch summaries."""
    etl_dir = base_dir / "reports" / "etl"
    runs_rows: list[dict[str, Any]] = []
    seen_batches: set[str] = set()

    if etl_dir.exists():
        for jpath in sorted(etl_dir.glob("etl_summary_BATCH-*.json")):
            try:
                payload = json.loads(jpath.read_text(encoding="utf-8"))
                batch_id = payload.get("batch_id")
                if not batch_id or batch_id in seen_batches:
                    continue
                seen_batches.add(batch_id)
                for row in payload.get("datasets", []):
                    runs_rows.append(dict(row))
            except Exception:
                continue

        if not runs_rows:
            for cpath in sorted(etl_dir.glob("etl_summary_BATCH-*.csv")):
                try:
                    df_c = pd.read_csv(cpath)
                    for rec in df_c.to_dict(orient="records"):
                        runs_rows.append(rec)
                except Exception:
                    continue

    etl_runs = pd.DataFrame(runs_rows)
    if not etl_runs.empty:
        for col in ("start_time", "end_time"):
            if col in etl_runs.columns:
                etl_runs[col] = pd.to_datetime(etl_runs[col], errors="coerce")
        if "start_time" in etl_runs.columns:
            etl_runs = etl_runs.sort_values(["start_time", "run_id"], ascending=[False, False]).reset_index(drop=True)

    # Derive watermarks from latest successful run per dataset (actual report values only)
    watermarks_rows: list[dict[str, Any]] = []
    if not etl_runs.empty and "run_status" in etl_runs.columns:
        ok = etl_runs[etl_runs["run_status"].astype(str).str.upper() == "SUCCESS"].copy()
        if not ok.empty:
            for ds_name, grp in ok.groupby("dataset_name", sort=True):
                latest = grp.iloc[0]
                watermarks_rows.append(
                    {
                        "dataset_name": ds_name,
                        "last_watermark_value": latest.get("watermark_end"),
                        "last_batch_id": latest.get("batch_id"),
                        "last_successful_run_id": latest.get("run_id"),
                        "total_records_tracked": latest.get("target_total_count"),
                        "updated_at": latest.get("end_time"),
                    }
                )
    etl_watermarks = pd.DataFrame(watermarks_rows)

    rej_rows: list[pd.DataFrame] = []
    rej_dir = etl_dir / "rejected"
    if rej_dir.exists():
        for rpath in sorted(rej_dir.glob("*.csv")):
            try:
                rej_rows.append(pd.read_csv(rpath))
            except Exception:
                continue
    etl_rejected = pd.concat(rej_rows, ignore_index=True) if rej_rows else pd.DataFrame()
    return etl_runs, etl_watermarks, etl_rejected


def _load_dq_artifacts(base_dir: Path) -> tuple[pd.DataFrame, dict[str, Any], pd.DataFrame]:
    xref_path = base_dir / "data" / "mapping" / "patient_identity_xref.csv"
    xref = pd.read_csv(xref_path) if xref_path.exists() else pd.DataFrame()

    dq_csv = base_dir / "reports" / "dataset_inspection_summary.csv"
    dq_summary = pd.read_csv(dq_csv) if dq_csv.exists() else pd.DataFrame()

    dq_json_path = base_dir / "reports" / "data_quality_profiling_report.json"
    dq_json: dict[str, Any] = {}
    if dq_json_path.exists():
        try:
            dq_json = json.loads(dq_json_path.read_text(encoding="utf-8"))
        except Exception:
            dq_json = {}
    return xref, dq_summary, dq_json


def load_analytics_bundle(
    base_dir: Path = BASE_DIR,
    prefer_live_db: bool = True,
    db_config: AnalyticsDBConfig | None = None,
) -> AnalyticsDatasetBundle:
    """
    Load analytics datasets from live MySQL/SQLite if configured and reachable;
    otherwise transparently load actual team CSV & ETL report artifacts.
    """
    raw_tables = _load_csv_folder(base_dir / "data" / "raw", parse_dates=False)
    quarantine_tables = _load_csv_folder(base_dir / "data" / "quarantine", parse_dates=False)
    xref, dq_summary, dq_json = _load_dq_artifacts(base_dir)

    source_meta: dict[str, Any] = {
        "mode": "csv_offline",
        "is_live_db": False,
        "source_label": "Repository Clean Datasets & ETL Reports (Offline Mode)",
        "fallback_reason": None,
        "db_summary": {},
        "tables_loaded": [],
    }

    if prefer_live_db:
        cfg = db_config or AnalyticsDBConfig.from_env(base_dir=base_dir)
        source_meta["db_summary"] = cfg.safe_summary()
        mgr = AnalyticsDatabaseManager(cfg)
        try:
            ok, msg = mgr.test_connection()
            if ok:
                db_tables = mgr.load_staging_tables()
                if len(db_tables) >= len(DATASET_TO_STAGING):
                    present = set(mgr.available_tables())
                    etl_runs = (
                        mgr.execute_query("SELECT * FROM etl_run_control ORDER BY start_time DESC, run_id DESC")
                        if "etl_run_control" in present
                        else pd.DataFrame()
                    )
                    etl_wm = (
                        mgr.execute_query("SELECT * FROM etl_watermarks ORDER BY dataset_name")
                        if "etl_watermarks" in present
                        else pd.DataFrame()
                    )
                    etl_rej = (
                        mgr.execute_query("SELECT * FROM etl_rejected_records ORDER BY rejected_at DESC")
                        if "etl_rejected_records" in present
                        else pd.DataFrame()
                    )
                    if etl_runs.empty:
                        etl_runs, etl_wm, etl_rej = _load_etl_reports_from_disk(base_dir)
                    source_meta.update(
                        {
                            "mode": cfg.dialect,
                            "is_live_db": True,
                            "source_label": f"Live {cfg.dialect.upper()} Warehouse ({cfg.database if cfg.dialect == 'mysql' else cfg.sqlite_path})",
                            "fallback_reason": None,
                            "tables_loaded": sorted(db_tables.keys()),
                        }
                    )
                    return AnalyticsDatasetBundle(
                        tables=db_tables,
                        raw_tables=raw_tables,
                        quarantine_tables=quarantine_tables,
                        xref=xref,
                        dq_summary=dq_summary,
                        dq_profiling_json=dq_json,
                        etl_runs=etl_runs,
                        etl_watermarks=etl_wm,
                        etl_rejected=etl_rej,
                        source_meta=source_meta,
                    )
                source_meta["fallback_reason"] = (
                    f"Connected to {cfg.dialect}, but only {len(db_tables)}/{len(DATASET_TO_STAGING)} "
                    "staging tables (stg_*) exist. Falling back to actual repository clean CSVs."
                )
            else:
                source_meta["fallback_reason"] = msg
        except Exception as exc:
            source_meta["fallback_reason"] = mgr.sanitize_error(exc)
        finally:
            mgr.dispose()

    clean_tables = _load_csv_folder(base_dir / "data" / "clean", parse_dates=True)
    etl_runs, etl_wm, etl_rej = _load_etl_reports_from_disk(base_dir)
    source_meta["tables_loaded"] = sorted(clean_tables.keys())
    return AnalyticsDatasetBundle(
        tables=clean_tables,
        raw_tables=raw_tables,
        quarantine_tables=quarantine_tables,
        xref=xref,
        dq_summary=dq_summary,
        dq_profiling_json=dq_json,
        etl_runs=etl_runs,
        etl_watermarks=etl_wm,
        etl_rejected=etl_rej,
        source_meta=source_meta,
    )


def seed_sqlite_from_clean_csvs(sqlite_path: str | Path, base_dir: Path = BASE_DIR) -> Path:
    """
    Populate an isolated SQLite database with the repository's actual clean CSVs
    and ETL summary logs using Member 3's exact staging schema. Intended ONLY
    for automated testing and offline SQL verification (never touches team MySQL).
    """
    from src.etl.config import load_config
    from src.etl.pipeline import HealthcareETLPipeline

    target = Path(sqlite_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    cfg = load_config(
        source_dir_override=base_dir / "data" / "clean",
        dialect_override="sqlite",
        sqlite_path_override=target,
        base_dir=base_dir,
    )
    cfg.rejected_output_dir = target.parent / "rejected"
    cfg.summary_output_dir = target.parent / "reports"
    cfg.logs_dir = target.parent / "logs"

    pipe = HealthcareETLPipeline(config=cfg)
    try:
        pipe.run(mode="full", write_reports=False)
    finally:
        pipe.close()
    return target
