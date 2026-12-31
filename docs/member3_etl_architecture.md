# Member 3 – ETL Pipeline Architecture

**Hackathon:** Day 10 – Healthcare Data Engineering Hackathon  
**Role:** Member 3 – Python ETL & Pipeline Engineer  
**Mission:** Mission D – End-to-End Pipeline Automation  

---

## 1. Overview

This document describes the modular Python ETL architecture built inside `Healthcare_Data_Engineering` to automate extraction, transformation, validation, staging load, incremental synchronization, run-control tracking, logging, recovery, and idempotency testing across all **10 healthcare datasets**.

All existing work from **Member 1** (`data/raw/`, `data/clean/`, `data/corrected/`, `data/quarantine/`, `data/mapping/`, `src/generate_synthetic_data.py`, `src/ingestion_dq_pipeline.py`, `HANDOVER.md`) and **Member 2** (`sql/01..08`, `src/load_staging.py`, `src/export_reports.py`, `docs/data_dictionary.md`, `docs/star_schema.*`) is strictly preserved without modification.

---

## 2. Repository Structure (Member 3 Additions)

```text
Healthcare_Data_Engineering/
├── main_etl.py                          # CLI entry point (full / incremental / all / dry-run)
├── .env.example                         # Environment variable template (no real secrets)
├── config/
│   ├── config.yaml                      # Pipeline, DB pool, extraction, incremental & logging config
│   └── table_mapping.yaml               # 10-dataset FK order, validation rules, aliases & target mapping
├── sql/
│   ├── create_etl_run_control.sql       # DDL for etl_run_control, etl_watermarks, etl_rejected_records
│   └── create_staging_tables.sql        # Idempotent DDL for all 10 stg_* staging tables
├── src/etl/
│   ├── __init__.py
│   ├── config.py                        # YAML + dotenv configuration loader
│   ├── logger.py                        # Rotating file/console logger with context + secret redaction
│   ├── database.py                      # SQLAlchemy + MySQL Connector manager, pooling, transactions
│   ├── extract.py                       # CSV discovery, encoding fallback, schema inspection
│   ├── validation.py                    # PK, FK, domain, numeric, date & temporal validators
│   ├── transform.py                     # Standardization, xref join, SHA-256 record_hash, rejection split
│   ├── watermark.py                     # Persistent watermark state store (etl_watermarks)
│   ├── run_control.py                   # Batch/Run IDs & audit lifecycle (etl_run_control)
│   ├── incremental.py                   # Hybrid watermark + SHA-256 change detection
│   ├── load.py                          # Dialect-aware transactional upsert & rejection persistence
│   └── pipeline.py                      # Orchestrator (EXTRACT -> TRANSFORM -> VALIDATE -> LOAD -> VERIFY)
├── tests/
│   ├── conftest.py
│   ├── test_extract.py
│   ├── test_transform.py
│   ├── test_validation.py
│   ├── test_incremental.py
│   ├── test_run_control.py
│   ├── test_idempotency.py              # All 10 required idempotency & recovery tests
│   └── test_pipeline.py
├── logs/                                # Rotating structured ETL logs (gitignored)
├── reports/etl/                         # JSON & CSV ETL execution summaries + rejected CSVs
└── docs/
    ├── member3_etl_architecture.md
    ├── member3_etl_workflow.md
    ├── member3_execution_guide.md
    ├── member3_incremental_loading.md
    ├── member3_testing_report.md
    └── member3_handover.md
```

---

## 3. Module Responsibilities

| Module | Purpose | Key Interfaces |
| :--- | :--- | :--- |
| `src/etl/config.py` | Loads `config.yaml`, `table_mapping.yaml`, and `.env` into typed dataclasses. | `load_config()`, `ETLConfig`, `DatabaseSettings` |
| `src/etl/logger.py` | Rotating file (`logs/`) + console logging with `batch_id`, `run_id`, `dataset`, and regex/exact password redaction. | `setup_logger()`, `with_context()`, `redact_secrets()` |
| `src/etl/database.py` | SQLAlchemy engine factory using `mysql+mysqlconnector://` (primary) and `sqlite:///` (isolated tests/demos), pooling, transactions, schema creation. | `DatabaseManager`, `test_connection()`, `transaction()`, `ensure_schema()` |
| `src/etl/extract.py` | Automatic CSV discovery, file validation, 0-byte/header-only handling, encoding fallback (`utf-8`, `utf-8-sig`, `latin-1`), lineage metadata. | `discover_csv_files()`, `extract_dataset()`, `inspect_dataframe_schema()` |
| `src/etl/validation.py` | Reusable row-level Pandas validators for PK regex/uniqueness, required fields, dates/timestamps, domains, numeric min/type, FKs, temporal logic. | `validate_dataframe()`, `parse_date()`, `validate_numeric_value()` |
| `src/etl/transform.py` | Header standardization (`snake_case` + aliases), whitespace/date/phone/email/status normalization, patient xref join, deterministic SHA-256 `record_hash`. | `transform_and_validate_dataset()`, `compute_record_hash()`, `load_patient_identity_xref()` |
| `src/etl/watermark.py` | Reads/updates persistent watermark records inside caller transactions so rollbacks never advance watermarks. | `WatermarkManager`, `get_watermark()`, `upsert_watermark()` |
| `src/etl/run_control.py` | Generates unique `batch_id` & `run_id`; manages `RUNNING` -> `SUCCESS`/`FAILED` lifecycle; blocks false `SUCCESS` when errors exist. | `RunControlManager`, `generate_batch_id()`, `generate_run_id()` |
| `src/etl/incremental.py` | Hybrid change detection: prefers genuine `updated_at` if present, otherwise combines event-timestamp watermark tracking with SHA-256 hash diff. | `build_incremental_plan()`, `choose_watermark_column()`, `fetch_existing_hashes()` |
| `src/etl/load.py` | Dialect-aware bulk upsert (`ON DUPLICATE KEY UPDATE` on MySQL; `ON CONFLICT DO UPDATE` on SQLite), skips unchanged rows, verifies counts, stores rejects. | `load_dataset_transactional()`, `persist_rejected_records()` |
| `src/etl/pipeline.py` | Orchestrates all stages in FK dependency order with partial-failure isolation and JSON/CSV summary output. | `HealthcareETLPipeline`, `BatchSummary` |

---

## 4. Database Architecture & Member 2 Integration Status

### Staging & ETL Control Tables (Created by Member 3 DDL)
- **Staging (10 tables):** `stg_department`, `stg_patient`, `stg_appointment`, `stg_visit`, `stg_lab_order`, `stg_prescription`, `stg_pharmacy_dispensing`, `stg_bill`, `stg_payment`, `stg_admission`
- **Audit / Control (3 tables):** `etl_run_control`, `etl_watermarks`, `etl_rejected_records`

Every staging table stores:
- Exact standardized columns from Member 1's `data/clean/*.csv`
- Business primary key (`PRIMARY KEY`) for duplicate-proof upsert
- `record_hash CHAR(64)` (deterministic SHA-256 over business payload)
- Lineage fields: `source_file`, `etl_batch_id`, `etl_run_id`, `etl_loaded_at`, `etl_updated_at`

### Key Findings from Inspecting Member 2's SQL Scripts
1. `sql/03_create_staging_tables.sql` in the repository actually contains Python code (a duplicate/updated `load_staging.py`) rather than SQL DDL. Member 3 added proper idempotent DDL in `sql/create_staging_tables.sql` without modifying Member 2's file.
2. `sql/02_create_tables.sql` defines normalized tables (`patient`, `visit`, `lab_order`, etc.) with tokenized/renamed columns that differ from Member 1's clean CSV columns (e.g., `patient.name_token` vs `first_name/last_name`, `visit.checkin_time/consultation_start/consultation_end` vs `visit_datetime/consultation_minutes`).
3. `sql/05_load_dimensions.sql` and `sql/06_load_fact_tables.sql` reference star-schema tables (`dim_*`, `fact_*`) whose `CREATE TABLE` DDL is not committed in the repository, and `dim_date` currently seeds `2026` only while Member 1's datasets span `2024-01-01` through `2025-12-18`.
4. Pending warehouse mappings are explicitly documented inside `config/table_mapping.yaml` under each dataset's `warehouse_target` section. Member 3 does **not** create competing warehouse dimension/fact tables.
