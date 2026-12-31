# Member 3 – Automated Testing & Verification Report

**Test Runner:** `pytest 9.2.0` on Python `3.11.9` (Windows)  
**Command Executed:** `$env:MYSQL_TEST_ENABLED="1"; python -m pytest -v --tb=short`  
**Final Outcome:** **28 passed, 0 skipped, 0 failed** (Duration: `21.95s`)  

> **Database Verification Note:** Unit, incremental, run-control, and all 10 idempotency mutation tests run against isolated temporary **SQLite** databases via SQLAlchemy so no live table is ever mutated or polluted. Live **MySQL 8.0.46** (`healthcare_dwh`) connectivity, DDL creation, full load, idempotent full rerun, and incremental load were all verified directly via `main_etl.py` and `test_live_mysql_connection`.

---

## 1. Test Classification Summary

| Category | Passed | Failed | Skipped | Notes |
| :--- | ---: | ---: | ---: | :--- |
| Unit Tests (Extract, Transform, Validation, Run Control, Watermark, Redaction) | 19 | 0 | 0 | Verified against temp fixtures and repo CSVs |
| Integration Tests (Isolated SQLite DB via SQLAlchemy + CLI + Raw Dirty Data) | 8 | 0 | 0 | Covers full/inc/all/single/dry-run/partial-failure & 10 idempotency scenarios |
| Live MySQL Integration Test | 1 | 0 | 0 | `test_live_mysql_connection` verified against MySQL `8.0.46` (`healthcare_dwh`) |
| **Total** | **28** | **0** | **0** | |

---

## 2. Full Pytest Output Breakdown

| Test File | Test Function | Status | What It Verifies |
| :--- | :--- | :---: | :--- |
| `test_extract.py` | `test_discover_all_ten_clean_datasets` | PASSED | All 10 required CSVs discovered accurately |
| `test_extract.py` | `test_discover_missing_directory_raises` | PASSED | Clear `FileNotFoundError` for missing folder |
| `test_extract.py` | `test_extract_valid_csv_with_metadata` | PASSED | Row count, columns, source filename, timestamp, `source_row_number` |
| `test_extract.py` | `test_extract_missing_file_raises` | PASSED | Missing CSV raises `FileNotFoundError` |
| `test_extract.py` | `test_extract_empty_zero_byte_file` | PASSED | 0-byte CSV handled gracefully or rejected when `allow_empty=False` |
| `test_extract.py` | `test_extract_header_only_csv` | PASSED | Header-only CSV returns 0 rows safely |
| `test_extract.py` | `test_extract_latin1_encoding_fallback` | PASSED | Automatic fallback from UTF-8 to `latin-1` |
| `test_idempotency.py` | `test_all_ten_idempotency_and_recovery_scenarios` | PASSED | Executes TEST 1 through TEST 10 end-to-end |
| `test_incremental.py` | `test_auto_selects_updated_at_when_present` | PASSED | Prefers genuine `updated_at` when available |
| `test_incremental.py` | `test_incremental_detects_new_updated_unchanged_late_and_same_ts` | PASSED | Accurate insert/update/unchanged/late/same-ts detection |
| `test_incremental.py` | `test_incremental_end_to_end_appointments_and_visits` | PASSED | End-to-end delta load, duplicates rejected, watermarks advance |
| `test_pipeline.py` | `test_cli_full_incremental_all_and_single_dataset` | PASSED | All CLI command forms execute with exit code 0 |
| `test_pipeline.py` | `test_cli_dry_run_mode_writes_no_db` | PASSED | `--dry-run` validates without DB writes |
| `test_pipeline.py` | `test_pipeline_partial_failure_isolation` | PASSED | Missing `payments.csv` yields `PARTIAL_SUCCESS` (exit 2), 9 succeed, 1 `FAILED` |
| `test_pipeline.py` | `test_pipeline_handles_raw_dirty_datasets` | PASSED | `data/raw` yields 1,981 source → 1,938 inserted, 43 rejected in `etl_rejected_records` |
| `test_pipeline.py` | `test_live_mysql_connection` | PASSED | Verified live MySQL `8.0.46` connection via `.env` |
| `test_run_control.py` | `test_unique_batch_and_run_ids` | PASSED | 20/20 unique `batch_id` & `run_id` values |
| `test_run_control.py` | `test_run_control_lifecycle_and_safety_guard` | PASSED | Refuses `SUCCESS` when `failed_count > 0`; redacts secrets |
| `test_run_control.py` | `test_watermark_persistence_and_update` | PASSED | Stores and retrieves watermark state cleanly |
| `test_run_control.py` | `test_secret_redaction_patterns` | PASSED | Masks URL passwords and `password=...` tokens |
| `test_transform.py` | `test_standardize_column_names_aliases_and_fallback` | PASSED | Header aliases + `snake_case` fallback |
| `test_transform.py` | `test_compute_record_hash_deterministic_and_null_safe` | PASSED | Stable SHA-256 independent of col order or None vs `""` |
| `test_transform.py` | `test_transform_raw_patient_master_separates_quarantine` | PASSED | Raw `patient_master`: 205 → 198 valid + 7 rejected with reasons |
| `test_validation.py` | `test_parse_date_formats_and_invalid` | PASSED | ISO conversion and invalid date detection |
| `test_validation.py` | `test_normalize_phone` | PASSED | `+91-...` normalized to 10 digits |
| `test_validation.py` | `test_validate_numeric_value` | PASSED | Rejects negatives, non-numeric, non-integer |
| `test_validation.py` | `test_validate_dataframe_catches_pk_domain_fk_numeric_temporal` | PASSED | Multi-reason rejection tagging |
| `test_validation.py` | `test_validate_payment_before_bill_date` | PASSED | Cross-table temporal check enforced |

---

## 3. Verification of All 10 Idempotency Tests (`test_idempotency.py`)

| # | Requirement | Verified Result |
| :---: | :--- | :--- |
| TEST 1 | Run full pipeline first time | `SUCCESS`, 10 datasets, **1,938 inserted**, 0 updated, 0 rejected |
| TEST 2 | Run same pipeline again | `SUCCESS`, **0 inserted**, **0 updated**, **1,938 unchanged** |
| TEST 3 | Confirm no duplicates created | Exact row counts match across all 10 staging tables |
| TEST 4 | Confirm unchanged rows not unnecessarily updated | `APT-00001.etl_updated_at` and `record_hash` unchanged |
| TEST 5 | Change existing record & verify incremental update | `APT-00001` status updated to `No-Show` (`updated=1`, `unchanged=319`) |
| TEST 6 | Insert new record & verify incremental insert | `APT-99001` inserted (`inserted=1`, total `321`) |
| TEST 7 | Simulate failed transaction | Patched write failure rolled back; `stg_appointment` stayed at `320` |
| TEST 8 | Restart pipeline & verify safe recovery | Recovery run succeeded; `APT-99001` loaded cleanly (`total=321`) |
| TEST 9 | Watermarks advance only after success | Held steady during failure; advanced to `2025-12-25 14:00:00` after recovery |
| TEST 10 | Verify `etl_run_control` statistics | All 23 dataset runs tracked with exact `run_status`, counts, errors, and watermarks |

---

## 4. Live MySQL 8.0.46 Execution Verification

- `python main_etl.py --test-connection`: **OK** (exit code `0`, password masked as `password_configured: True`).
- `BATCH-20261231-070903-459f16` (`--mode full`): `SUCCESS`, **10/10 datasets**, **1,938 inserted**, 0 updated, 0 rejected, 0 failed.
- `BATCH-20261231-070909-eaea64` (`--mode full` rerun): `SUCCESS`, **0 inserted**, **0 updated**, **1,938 unchanged**, 0 rejected.
- `BATCH-20261231-070913-6dab63` (`--mode incremental`): `SUCCESS`, `appointments` & `visits`, **0 inserted**, **0 updated**, **580 unchanged**.
- Direct MySQL row-count audit confirmed: **1,938** rows across 10 `stg_*` tables, **22** rows in `etl_run_control`, **10** rows in `etl_watermarks`, **0** rows in `etl_rejected_records`.
- Credential guard (prior to creating `.env`) cleanly exited `1` with zero secret exposure.
