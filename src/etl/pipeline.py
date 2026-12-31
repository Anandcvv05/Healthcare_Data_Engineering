"""
End-to-end Healthcare ETL Pipeline Orchestrator.

Workflow per dataset (executed in FK dependency order):
  EXTRACT -> TRANSFORM -> VALIDATE -> STAGE/LOAD (transactional upsert) -> VERIFY

Supports:
- mode='full'        : Full hash-verified upsert load across selected datasets
- mode='incremental' : Hybrid watermark + SHA-256 incremental load (appointments, visits by default)
- mode='all'         : Full load followed by incremental verification/sync pass
- Single-dataset execution (`--dataset appointments`, `--dataset visits`, etc.)
- Dry-run mode (extract, transform, validate, report without DB writes)
- Safe partial-failure isolation and detailed JSON/CSV execution summaries
"""

from __future__ import annotations

import csv
import json
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.etl.config import ETLConfig
from src.etl.database import DatabaseManager
from src.etl.extract import ExtractionError, discover_csv_files, extract_dataset
from src.etl.load import (
    fetch_existing_keys,
    load_dataset_transactional,
    persist_rejected_records,
)
from src.etl.logger import register_secret, setup_logger, with_context
from src.etl.run_control import RunControlManager, generate_batch_id, generate_run_id
from src.etl.transform import load_patient_identity_xref, transform_and_validate_dataset
from src.etl.watermark import WatermarkManager


@dataclass
class BatchSummary:
    batch_id: str
    mode: str
    source_dir: str
    database_info: dict[str, Any]
    started_at: str
    ended_at: str
    overall_status: str
    exit_code: int
    total_datasets: int
    succeeded: int
    failed: int
    skipped: int
    total_source_records: int
    total_inserted: int
    total_updated: int
    total_unchanged: int
    total_rejected: int
    total_failed_records: int
    dataset_results: list[dict[str, Any]] = field(default_factory=list)
    summary_json_path: str | None = None
    summary_csv_path: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "batch_id": self.batch_id,
            "mode": self.mode,
            "source_dir": self.source_dir,
            "database": self.database_info,
            "started_at": self.started_at,
            "ended_at": self.ended_at,
            "overall_status": self.overall_status,
            "exit_code": self.exit_code,
            "totals": {
                "total_datasets": self.total_datasets,
                "succeeded": self.succeeded,
                "failed": self.failed,
                "skipped": self.skipped,
                "source_records": self.total_source_records,
                "inserted": self.total_inserted,
                "updated": self.total_updated,
                "unchanged": self.total_unchanged,
                "rejected": self.total_rejected,
                "failed_records": self.total_failed_records,
            },
            "datasets": self.dataset_results,
            "summary_json_path": self.summary_json_path,
            "summary_csv_path": self.summary_csv_path,
        }


class HealthcareETLPipeline:
    """Coordinates all ETL stages with run-control, logging, and recovery."""

    def __init__(
        self,
        config: ETLConfig,
        logger: logging.Logger | None = None,
        db_manager: DatabaseManager | None = None,
    ) -> None:
        self.config = config
        log_cfg = config.raw_config.get("logging", {})
        self.base_logger = logger or setup_logger(
            logs_dir=config.logs_dir,
            level=config.log_level,
            console=bool(log_cfg.get("console", True)),
            file_prefix=str(log_cfg.get("file_prefix", "etl_pipeline")),
            max_bytes=int(log_cfg.get("max_bytes", 5 * 1024 * 1024)),
            backup_count=int(log_cfg.get("backup_count", 5)),
            extra_secrets=[config.database.password] if config.database.password else None,
        )
        register_secret(self.base_logger, config.database.password)
        self.db = db_manager or DatabaseManager(config.database, logger=self.base_logger)
        self.owns_db = db_manager is None

    def _resolve_target_datasets(
        self,
        mode: str,
        selected_datasets: list[str] | None = None,
    ) -> list[str]:
        if selected_datasets:
            ordered = self.config.get_ordered_dataset_names(selected_datasets)
            return ordered
        if mode == "incremental":
            return self.config.incremental_datasets
        return self.config.get_ordered_dataset_names()

    def _gather_reference_keys(
        self,
        spec: dict[str, Any],
        in_memory_keys: dict[str, set[str]],
        dry_run: bool,
    ) -> dict[str, set[str]]:
        refs: dict[str, set[str]] = {}
        for fk_meta in spec.get("foreign_keys", {}).values():
            ref_ds = fk_meta["ref_dataset"]
            if ref_ds in in_memory_keys and in_memory_keys[ref_ds]:
                refs[ref_ds] = set(in_memory_keys[ref_ds])
            elif not dry_run:
                ref_spec = self.config.get_dataset_spec(ref_ds)
                db_keys = fetch_existing_keys(
                    self.db, ref_spec["staging_table"], ref_spec["primary_key"]
                )
                if db_keys:
                    refs[ref_ds] = db_keys
        return refs

    def _write_summary_reports(self, summary: BatchSummary) -> None:
        out_dir = self.config.summary_output_dir
        out_dir.mkdir(parents=True, exist_ok=True)
        json_path = out_dir / f"etl_summary_{summary.batch_id}.json"
        csv_path = out_dir / f"etl_summary_{summary.batch_id}.csv"
        latest_json = out_dir / "etl_latest_summary.json"
        latest_csv = out_dir / "etl_latest_summary.csv"

        summary.summary_json_path = str(json_path)
        summary.summary_csv_path = str(csv_path)

        payload = json.dumps(summary.to_dict(), indent=2, default=str)
        json_path.write_text(payload, encoding="utf-8")
        latest_json.write_text(payload, encoding="utf-8")

        fieldnames = [
            "batch_id",
            "run_id",
            "dataset_name",
            "staging_table",
            "load_type",
            "run_status",
            "source_file",
            "source_record_count",
            "valid_count",
            "inserted_count",
            "updated_count",
            "unchanged_count",
            "rejected_count",
            "failed_count",
            "target_total_count",
            "watermark_start",
            "watermark_end",
            "late_arriving_count",
            "same_timestamp_count",
            "duration_seconds",
            "error_message",
        ]
        for target_csv in (csv_path, latest_csv):
            with target_csv.open("w", newline="", encoding="utf-8") as fh:
                writer = csv.DictWriter(fh, fieldnames=fieldnames, extrasaction="ignore")
                writer.writeheader()
                for row in summary.dataset_results:
                    writer.writerow(row)

    def _execute_pass(
        self,
        batch_id: str,
        load_type: str,
        target_datasets: list[str],
        discovered: dict[str, Path],
        patient_xref: dict[str, str],
        dry_run: bool,
        fail_fast: bool,
        run_ctrl: RunControlManager | None,
        wm_mgr: WatermarkManager | None,
        seq_start: int = 1,
    ) -> tuple[list[dict[str, Any]], int]:
        results: list[dict[str, Any]] = []
        in_memory_keys: dict[str, set[str]] = {}
        in_memory_dates: dict[str, dict[str, str]] = {}
        preferred_update_cols = list(
            self.config.raw_config.get("incremental", {}).get(
                "preferred_updated_at_columns",
                ["updated_at", "modified_at", "last_updated_at"],
            )
        )
        seq = seq_start

        for ds_name in target_datasets:
            spec = self.config.get_dataset_spec(ds_name)
            run_id = generate_run_id(ds_name, seq=seq)
            seq += 1
            log = with_context(self.base_logger, batch_id=batch_id, run_id=run_id, dataset=ds_name)
            csv_path = discovered.get(ds_name)
            source_file = csv_path.name if csv_path else spec.get("source_file", f"{ds_name}.csv")
            start_ts = datetime.now(timezone.utc)

            prior_wm_val: str | None = None
            if wm_mgr is not None and not dry_run:
                wm_state = wm_mgr.get_watermark(ds_name)
                prior_wm_val = wm_state.last_watermark_value if wm_state else None

            run_record = None
            if run_ctrl is not None and not dry_run:
                run_record = run_ctrl.start_run(
                    batch_id=batch_id,
                    dataset_name=ds_name,
                    load_type=load_type,
                    source_file=source_file,
                    watermark_start=prior_wm_val,
                    run_id=run_id,
                )

            if csv_path is None:
                err = f"CSV file '{source_file}' not found in {self.config.source_dir}"
                log.error("Dataset skipped/failed: %s", err)
                duration = round((datetime.now(timezone.utc) - start_ts).total_seconds(), 3)
                if run_ctrl and run_record:
                    run_ctrl.complete_run(
                        run_record,
                        status="FAILED",
                        error_message=err,
                    )
                results.append(
                    {
                        "batch_id": batch_id,
                        "run_id": run_id,
                        "dataset_name": ds_name,
                        "staging_table": spec["staging_table"],
                        "load_type": load_type.upper(),
                        "run_status": "FAILED",
                        "source_file": source_file,
                        "source_record_count": 0,
                        "valid_count": 0,
                        "inserted_count": 0,
                        "updated_count": 0,
                        "unchanged_count": 0,
                        "rejected_count": 0,
                        "failed_count": 0,
                        "target_total_count": 0,
                        "watermark_start": prior_wm_val,
                        "watermark_end": prior_wm_val,
                        "late_arriving_count": 0,
                        "same_timestamp_count": 0,
                        "duration_seconds": duration,
                        "error_message": err,
                    }
                )
                if fail_fast:
                    break
                continue

            source_count = 0
            valid_count = 0
            rejected_count = 0
            try:
                # 1. EXTRACT
                ext = extract_dataset(
                    dataset_name=ds_name,
                    file_path=csv_path,
                    encodings=self.config.supported_encodings,
                    allow_empty=bool(
                        self.config.raw_config.get("extraction", {}).get("allow_empty_files", True)
                    ),
                    logger=log,
                )
                source_count = ext.record_count

                # 2. TRANSFORM & 3. VALIDATE
                ref_keys = self._gather_reference_keys(spec, in_memory_keys, dry_run=dry_run)
                ref_dates = in_memory_dates
                tx = transform_and_validate_dataset(
                    dataset_name=ds_name,
                    raw_df=ext.dataframe,
                    spec=spec,
                    source_file=ext.source_file,
                    patient_xref=patient_xref,
                    reference_keys=ref_keys,
                    reference_dates=ref_dates,
                    logger=log,
                )
                valid_count = tx.valid_count
                rejected_count = tx.rejected_count

                # Update in-memory parent lookup caches for downstream FK & temporal checks
                pk_col = spec["primary_key"]
                if not tx.valid_df.empty and pk_col in tx.valid_df.columns:
                    in_memory_keys[ds_name] = set(tx.valid_df[pk_col].astype(str).tolist())
                if ds_name == "bills" and not tx.valid_df.empty and "bill_date" in tx.valid_df.columns:
                    in_memory_dates["bills"] = {
                        str(r["bill_id"]): str(r["bill_date"])
                        for r in tx.valid_df[["bill_id", "bill_date"]].to_dict(orient="records")
                        if r.get("bill_date") is not None
                    }

                # Persist rejected records (never modifies Member 1's quarantine folder)
                if rejected_count > 0:
                    persist_rejected_records(
                        db=self.db,
                        dataset_name=ds_name,
                        rejected_df=tx.rejected_df,
                        pk_col=pk_col,
                        batch_id=batch_id,
                        run_id=run_id,
                        source_file=ext.source_file,
                        output_dir=self.config.rejected_output_dir,
                        write_db=(self.config.persist_rejected_to_db and not dry_run),
                        write_csv=self.config.persist_rejected_to_csv,
                        logger=log,
                    )

                if dry_run:
                    duration = round((datetime.now(timezone.utc) - start_ts).total_seconds(), 3)
                    log.info(
                        "DRY-RUN complete: source=%d, valid=%d, rejected=%d",
                        source_count,
                        valid_count,
                        rejected_count,
                    )
                    results.append(
                        {
                            "batch_id": batch_id,
                            "run_id": run_id,
                            "dataset_name": ds_name,
                            "staging_table": spec["staging_table"],
                            "load_type": load_type.upper(),
                            "run_status": "DRY_RUN_SUCCESS",
                            "source_file": ext.source_file,
                            "source_record_count": source_count,
                            "valid_count": valid_count,
                            "inserted_count": 0,
                            "updated_count": 0,
                            "unchanged_count": 0,
                            "rejected_count": rejected_count,
                            "failed_count": 0,
                            "target_total_count": 0,
                            "watermark_start": prior_wm_val,
                            "watermark_end": None,
                            "late_arriving_count": 0,
                            "same_timestamp_count": 0,
                            "duration_seconds": duration,
                            "error_message": None,
                        }
                    )
                    continue

                # 4. STAGE / LOAD (transactional upsert) & 5. VERIFY
                load_res = load_dataset_transactional(
                    db=self.db,
                    dataset_name=ds_name,
                    valid_df=tx.valid_df,
                    spec=spec,
                    batch_id=batch_id,
                    run_id=run_id,
                    source_file=ext.source_file,
                    load_type=load_type,
                    chunk_size=self.config.chunk_size,
                    update_watermark=bool(
                        self.config.raw_config.get("incremental", {}).get(
                            "advance_watermark_only_on_success", True
                        )
                    ),
                    preferred_update_cols=preferred_update_cols,
                    verify_counts=self.config.verify_counts,
                    logger=log,
                )

                # Update in-memory parent keys with full DB keys for downstream tables
                if not dry_run:
                    in_memory_keys[ds_name] = fetch_existing_keys(
                        self.db, spec["staging_table"], pk_col
                    )

                assert run_ctrl is not None and run_record is not None
                completed = run_ctrl.complete_run(
                    run_record,
                    status="SUCCESS",
                    source_record_count=source_count,
                    inserted_count=load_res.inserted_count,
                    updated_count=load_res.updated_count,
                    rejected_count=rejected_count,
                    failed_count=0,
                    watermark_end=load_res.watermark_end,
                    error_message=None,
                )
                results.append(
                    {
                        **completed,
                        "staging_table": load_res.table_name,
                        "valid_count": valid_count,
                        "unchanged_count": load_res.unchanged_count,
                        "target_total_count": load_res.target_total_count,
                        "late_arriving_count": load_res.late_arriving_count,
                        "same_timestamp_count": load_res.same_timestamp_count,
                    }
                )

            except (ExtractionError, Exception) as exc:
                safe_err = self.db.sanitize_error(exc)
                log.exception("Dataset '%s' FAILED: %s", ds_name, safe_err)
                duration = round((datetime.now(timezone.utc) - start_ts).total_seconds(), 3)
                failed_rows = max(valid_count, 0)
                if run_ctrl is not None and run_record is not None:
                    completed = run_ctrl.complete_run(
                        run_record,
                        status="FAILED",
                        source_record_count=source_count,
                        inserted_count=0,
                        updated_count=0,
                        rejected_count=rejected_count,
                        failed_count=failed_rows,
                        watermark_end=prior_wm_val,  # Watermark NOT advanced on failure!
                        error_message=safe_err,
                    )
                    results.append(
                        {
                            **completed,
                            "staging_table": spec["staging_table"],
                            "valid_count": valid_count,
                            "unchanged_count": 0,
                            "target_total_count": 0,
                            "late_arriving_count": 0,
                            "same_timestamp_count": 0,
                        }
                    )
                else:
                    results.append(
                        {
                            "batch_id": batch_id,
                            "run_id": run_id,
                            "dataset_name": ds_name,
                            "staging_table": spec["staging_table"],
                            "load_type": load_type.upper(),
                            "run_status": "FAILED",
                            "source_file": source_file,
                            "source_record_count": source_count,
                            "valid_count": valid_count,
                            "inserted_count": 0,
                            "updated_count": 0,
                            "unchanged_count": 0,
                            "rejected_count": rejected_count,
                            "failed_count": failed_rows,
                            "target_total_count": 0,
                            "watermark_start": prior_wm_val,
                            "watermark_end": prior_wm_val,
                            "late_arriving_count": 0,
                            "same_timestamp_count": 0,
                            "duration_seconds": duration,
                            "error_message": safe_err,
                        }
                    )
                if fail_fast:
                    break

        return results, seq

    def run(
        self,
        mode: str = "full",
        datasets: list[str] | None = None,
        dry_run: bool = False,
        fail_fast: bool | None = None,
        batch_id: str | None = None,
        write_reports: bool = True,
    ) -> BatchSummary:
        normalized_mode = mode.strip().lower()
        if normalized_mode not in ("full", "incremental", "all"):
            raise ValueError(
                f"Invalid mode '{mode}'. Supported modes: full, incremental, all."
            )

        active_batch_id = batch_id or generate_batch_id()
        use_fail_fast = self.config.fail_fast if fail_fast is None else fail_fast
        started_at = datetime.now(timezone.utc)
        blog = with_context(self.base_logger, batch_id=active_batch_id, run_id="-", dataset="PIPELINE")

        blog.info(
            "Starting ETL pipeline | mode=%s | source_dir=%s | dry_run=%s | db=%s",
            normalized_mode,
            self.config.source_dir,
            dry_run,
            self.config.database.safe_summary(),
        )

        run_ctrl: RunControlManager | None = None
        wm_mgr: WatermarkManager | None = None

        if not dry_run:
            self.db.test_connection()
            self.db.ensure_schema()
            run_ctrl = RunControlManager(self.db)
            wm_mgr = WatermarkManager(self.db)

        discovered = discover_csv_files(self.config.source_dir, self.config.datasets)
        patient_xref = load_patient_identity_xref(self.config.mapping_xref_path)
        blog.info(
            "Discovered %d CSV dataset(s) | loaded %d patient identity xref mappings",
            len(discovered),
            len(patient_xref),
        )

        all_results: list[dict[str, Any]] = []
        seq = 1

        if normalized_mode == "all":
            full_targets = self._resolve_target_datasets("full", datasets)
            full_res, seq = self._execute_pass(
                batch_id=active_batch_id,
                load_type="FULL",
                target_datasets=full_targets,
                discovered=discovered,
                patient_xref=patient_xref,
                dry_run=dry_run,
                fail_fast=use_fail_fast,
                run_ctrl=run_ctrl,
                wm_mgr=wm_mgr,
                seq_start=seq,
            )
            all_results.extend(full_res)

            if not (use_fail_fast and any(r["run_status"] == "FAILED" for r in full_res)):
                inc_targets = (
                    self._resolve_target_datasets("incremental", datasets)
                    if datasets
                    else self.config.incremental_datasets
                )
                inc_res, seq = self._execute_pass(
                    batch_id=active_batch_id,
                    load_type="INCREMENTAL",
                    target_datasets=inc_targets,
                    discovered=discovered,
                    patient_xref=patient_xref,
                    dry_run=dry_run,
                    fail_fast=use_fail_fast,
                    run_ctrl=run_ctrl,
                    wm_mgr=wm_mgr,
                    seq_start=seq,
                )
                all_results.extend(inc_res)
        else:
            targets = self._resolve_target_datasets(normalized_mode, datasets)
            pass_res, seq = self._execute_pass(
                batch_id=active_batch_id,
                load_type=normalized_mode.upper(),
                target_datasets=targets,
                discovered=discovered,
                patient_xref=patient_xref,
                dry_run=dry_run,
                fail_fast=use_fail_fast,
                run_ctrl=run_ctrl,
                wm_mgr=wm_mgr,
                seq_start=seq,
            )
            all_results.extend(pass_res)

        ended_at = datetime.now(timezone.utc)
        succeeded = sum(1 for r in all_results if r["run_status"] in ("SUCCESS", "DRY_RUN_SUCCESS"))
        failed = sum(1 for r in all_results if r["run_status"] == "FAILED")
        skipped = sum(1 for r in all_results if r["run_status"] == "SKIPPED")

        if failed == 0 and succeeded > 0:
            overall_status = "DRY_RUN_SUCCESS" if dry_run else "SUCCESS"
            exit_code = 0
        elif succeeded > 0 and failed > 0:
            overall_status = "PARTIAL_SUCCESS"
            exit_code = 2
        elif failed > 0:
            overall_status = "FAILED"
            exit_code = 1
        else:
            overall_status = "NO_DATASETS_PROCESSED"
            exit_code = 1

        summary = BatchSummary(
            batch_id=active_batch_id,
            mode=normalized_mode,
            source_dir=str(self.config.source_dir),
            database_info=self.config.database.safe_summary(),
            started_at=started_at.strftime("%Y-%m-%d %H:%M:%S"),
            ended_at=ended_at.strftime("%Y-%m-%d %H:%M:%S"),
            overall_status=overall_status,
            exit_code=exit_code,
            total_datasets=len(all_results),
            succeeded=succeeded,
            failed=failed,
            skipped=skipped,
            total_source_records=sum(int(r.get("source_record_count", 0)) for r in all_results),
            total_inserted=sum(int(r.get("inserted_count", 0)) for r in all_results),
            total_updated=sum(int(r.get("updated_count", 0)) for r in all_results),
            total_unchanged=sum(int(r.get("unchanged_count", 0)) for r in all_results),
            total_rejected=sum(int(r.get("rejected_count", 0)) for r in all_results),
            total_failed_records=sum(int(r.get("failed_count", 0)) for r in all_results),
            dataset_results=all_results,
        )

        if write_reports:
            self._write_summary_reports(summary)

        blog.info(
            "Pipeline finished | status=%s | datasets=%d (ok=%d, failed=%d) | "
            "source=%d | inserted=%d | updated=%d | unchanged=%d | rejected=%d",
            summary.overall_status,
            summary.total_datasets,
            summary.succeeded,
            summary.failed,
            summary.total_source_records,
            summary.total_inserted,
            summary.total_updated,
            summary.total_unchanged,
            summary.total_rejected,
        )
        return summary

    def close(self) -> None:
        if self.owns_db:
            self.db.dispose()
