"""
Main CLI Entry Point - Member 3 (Mission D: Healthcare ETL Pipeline Automation).

Example commands:
  python main_etl.py --mode full
  python main_etl.py --mode incremental
  python main_etl.py --mode all
  python main_etl.py --mode full --dataset appointments
  python main_etl.py --mode incremental --dataset visits
  python main_etl.py --mode full --dry-run
  python main_etl.py --test-connection
"""

from __future__ import annotations

import argparse
import sys
from typing import Sequence

from src.etl.config import load_config
from src.etl.database import DatabaseConnectionError, DatabaseManager
from src.etl.logger import setup_logger
from src.etl.pipeline import BatchSummary, HealthcareETLPipeline


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="main_etl.py",
        description=(
            "Day 10 Healthcare Data Engineering Hackathon - "
            "Member 3 End-to-End ETL Pipeline Automation (Mission D)"
        ),
    )
    parser.add_argument(
        "--mode",
        choices=["full", "incremental", "all"],
        default="full",
        help="Execution mode: full, incremental (appointments & visits), or all (default: full)",
    )
    parser.add_argument(
        "--dataset",
        dest="datasets",
        action="append",
        help="Target specific dataset(s). Repeatable flag, e.g. --dataset appointments --dataset visits",
    )
    parser.add_argument(
        "--source-dir",
        help="Override source CSV directory (default from config/config.yaml: data/clean)",
    )
    parser.add_argument(
        "--config",
        dest="config_path",
        help="Path to pipeline YAML config (default: config/config.yaml)",
    )
    parser.add_argument(
        "--mapping",
        dest="mapping_path",
        help="Path to dataset mapping YAML (default: config/table_mapping.yaml)",
    )
    parser.add_argument(
        "--env-file",
        help="Path to .env file containing DB credentials",
    )
    parser.add_argument(
        "--dialect",
        choices=["mysql", "sqlite"],
        help="Override database dialect (default from DB_DIALECT or config.yaml: mysql)",
    )
    parser.add_argument(
        "--sqlite-path",
        help="SQLite file path when using --dialect sqlite (isolated testing/demos)",
    )
    parser.add_argument(
        "--log-level",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="Override logging verbosity",
    )
    parser.add_argument(
        "--fail-fast",
        action="store_true",
        help="Stop immediately when any dataset fails instead of continuing remaining datasets",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Extract, transform, validate, and report without connecting to or writing to the database",
    )
    parser.add_argument(
        "--test-connection",
        action="store_true",
        help="Only test database connectivity and exit",
    )
    return parser


def print_summary_table(summary: BatchSummary) -> None:
    width = 116
    print("\n" + "=" * width)
    print(f"ETL EXECUTION SUMMARY | Batch ID: {summary.batch_id} | Mode: {summary.mode.upper()}")
    print(f"Source: {summary.source_dir} | Status: {summary.overall_status}")
    print("=" * width)
    header = (
        f"{'Dataset':<22} {'Type':<12} {'Status':<16} {'Src':>6} {'Valid':>6} "
        f"{'Ins':>6} {'Upd':>6} {'Unchg':>6} {'Rej':>5} {'Fail':>5} {'Sec':>7}"
    )
    print(header)
    print("-" * width)
    for r in summary.dataset_results:
        print(
            f"{r['dataset_name']:<22} "
            f"{r['load_type']:<12} "
            f"{r['run_status']:<16} "
            f"{int(r.get('source_record_count', 0)):>6} "
            f"{int(r.get('valid_count', 0)):>6} "
            f"{int(r.get('inserted_count', 0)):>6} "
            f"{int(r.get('updated_count', 0)):>6} "
            f"{int(r.get('unchanged_count', 0)):>6} "
            f"{int(r.get('rejected_count', 0)):>5} "
            f"{int(r.get('failed_count', 0)):>5} "
            f"{float(r.get('duration_seconds', 0.0)):>7.3f}"
        )
    print("-" * width)
    print(
        f"{'TOTALS':<22} {'-':<12} {summary.overall_status:<16} "
        f"{summary.total_source_records:>6} {'-':>6} "
        f"{summary.total_inserted:>6} {summary.total_updated:>6} "
        f"{summary.total_unchanged:>6} {summary.total_rejected:>5} "
        f"{summary.total_failed_records:>5}"
    )
    print("=" * width)
    if summary.summary_json_path:
        print(f"JSON Summary : {summary.summary_json_path}")
    if summary.summary_csv_path:
        print(f"CSV Summary  : {summary.summary_csv_path}")
    print()


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        config = load_config(
            config_path=args.config_path,
            mapping_path=args.mapping_path,
            source_dir_override=args.source_dir,
            dialect_override=args.dialect,
            sqlite_path_override=args.sqlite_path,
            env_file=args.env_file,
        )
    except Exception as exc:
        print(f"[CONFIG ERROR] {exc}", file=sys.stderr)
        return 1

    log_level = args.log_level or config.log_level
    log_cfg = config.raw_config.get("logging", {})
    logger = setup_logger(
        logs_dir=config.logs_dir,
        level=log_level,
        console=bool(log_cfg.get("console", True)),
        file_prefix=str(log_cfg.get("file_prefix", "etl_pipeline")),
        extra_secrets=[config.database.password] if config.database.password else None,
    )

    if args.test_connection:
        db = DatabaseManager(config.database, logger=logger)
        try:
            info = db.test_connection()
            print(f"Database connection OK: {info}")
            return 0
        except DatabaseConnectionError as exc:
            print(f"[CONNECTION ERROR] {exc}", file=sys.stderr)
            return 1
        finally:
            db.dispose()

    pipeline = HealthcareETLPipeline(config=config, logger=logger)
    try:
        summary = pipeline.run(
            mode=args.mode,
            datasets=args.datasets,
            dry_run=args.dry_run,
            fail_fast=args.fail_fast or None,
        )
        print_summary_table(summary)
        return summary.exit_code
    except DatabaseConnectionError as exc:
        print(f"[DATABASE ERROR] {exc}", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"[ARGUMENT ERROR] {exc}", file=sys.stderr)
        return 1
    except Exception as exc:
        safe_msg = pipeline.db.sanitize_error(exc)
        print(f"[PIPELINE ERROR] {safe_msg}", file=sys.stderr)
        return 1
    finally:
        pipeline.close()


if __name__ == "__main__":
    raise SystemExit(main())
