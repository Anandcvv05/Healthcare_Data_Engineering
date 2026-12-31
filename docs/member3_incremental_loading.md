# Member 3 – Incremental Loading & Watermark Design

## 1. Datasets Configured for Incremental Loading

| Dataset | Staging Table | Primary Key | Watermark Column | Strategy |
| :--- | :--- | :--- | :--- | :--- |
| `appointments` | `stg_appointment` | `appointment_id` | `appointment_datetime` (or `updated_at` if added) | `hybrid_watermark_and_hash` |
| `visits` | `stg_visit` | `visit_id` | `visit_datetime` (or `updated_at` if added) | `hybrid_watermark_and_hash` |

The design is fully reusable for any dataset by setting `incremental_enabled: true` in `config/table_mapping.yaml` and adding it to `incremental.enabled_datasets` in `config/config.yaml`.

---

## 2. Source Timestamp Audit

All 10 clean CSV files in `data/clean/` were inspected prior to implementation:
- **Zero** datasets contain a genuine `updated_at` / `modified_at` column.
- `appointments.appointment_datetime` spans `2024-01-01 12:00:00` to `2025-12-13 17:00:00` (scheduled event time).
- `visits.visit_datetime` spans `2024-01-01 12:18:00` to `2025-12-13 17:20:00` (clinical visit time).

Because event timestamps **do not** change when an existing appointment status or visit diagnosis is later edited, a naive `WHERE appointment_datetime > last_watermark` filter would silently miss retroactive updates, late-arriving rows, and same-timestamp records.

---

## 3. Hybrid Watermark + Deterministic SHA-256 Solution

Implemented in `src/etl/incremental.py` and `src/etl/transform.py`:

1. **Auto-detection of genuine `updated_at`:** If a future feed adds `updated_at`, `modified_at`, or `last_updated_at`, `choose_watermark_column()` automatically promotes it as the watermark column.
2. **Deterministic SHA-256 `record_hash`:** Computed across all sorted canonical business payload columns (blank/null normalized, numbers formatted consistently, audit columns excluded).
3. **Three-way change classification** against existing target `(primary_key -> record_hash)`:
   - **INSERT:** `primary_key` does not exist in target table.
   - **UPDATE:** `primary_key` exists, `incoming_hash != existing_hash`.
   - **UNCHANGED (skip):** `primary_key` exists, `incoming_hash == existing_hash` — **zero unnecessary writes** and `etl_updated_at` remains intact.
4. **Late-arriving & same-timestamp tracking:** Incoming new/changed rows with `wm_val < last_watermark` are counted in `late_arriving_count`, and `wm_val == last_watermark` in `same_timestamp_count` — both are accurately applied without duplication.
5. **Duplicate handling:** Duplicate primary keys inside the same incoming batch are quarantined during validation with `rejection_reason = DUPLICATE_<PK>`.
6. **Transactional watermark advancement:** `WatermarkManager.upsert_watermark()` executes inside the **exact same database transaction** as the data upsert. If any error occurs before commit, both the data writes and the watermark update roll back cleanly.

---

## 4. Persistent State (`etl_watermarks`)

| Column | Purpose |
| :--- | :--- |
| `dataset_name` (PK) | Logical dataset identifier (e.g., `appointments`, `visits`). |
| `watermark_column` | Column tracked (`appointment_datetime`, `visit_datetime`, or `updated_at`). |
| `last_watermark_value` | Highest watermark committed by a `SUCCESS` run. |
| `last_successful_run_id` | Run ID that last committed the watermark. |
| `last_batch_id` | Batch ID of that run. |
| `strategy` | Change-detection strategy used (`hybrid_watermark_and_hash`, etc.). |
| `total_records_tracked` | Verified row count in target staging table. |
| `updated_at` | UTC timestamp of last successful watermark update. |

---

## 5. Scenario Verification Summary

All required incremental scenarios are covered by automated tests in `tests/test_incremental.py` and `tests/test_idempotency.py`:

- **New records (future timestamp):** Inserted, watermark advances.
- **Late-arriving records (older timestamp):** Inserted, `late_arriving_count` recorded, watermark stays at max.
- **Same-timestamp records:** Inserted/updated without dropping ties, `same_timestamp_count` recorded.
- **Updated records (no `updated_at`):** Detected via SHA-256 hash change and updated in place.
- **Unchanged records:** Skipped (0 writes, `etl_updated_at` preserved).
- **Duplicate records in incoming batch:** First valid retained; duplicate routed to rejected audit table/CSV.
- **Failed transaction:** Rolled back; watermark unchanged.
- **Rerun / recovery:** Replays safely, loads pending delta, advances watermark only after commit.
