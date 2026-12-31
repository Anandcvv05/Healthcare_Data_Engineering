# Member 3 – ETL Workflow & Data Lineage

## 1. End-to-End Pipeline Workflow

```mermaid
flowchart TD
    A["CLI Entry Point: main_etl.py<br/>(--mode full | incremental | all | --dataset)"] --> B["Load Config & .env<br/>config.yaml + table_mapping.yaml"]
    B --> C["Initialize Structured Logger<br/>(Rotating file in logs/ + Secret Redaction)"]
    C --> D["Test DB Connection & Ensure Schema<br/>(SQLAlchemy + MySQL Connector)"]
    D --> E["Discover 10 CSV Datasets & Load<br/>patient_identity_xref.csv"]
    E --> F["For Each Dataset in FK Dependency Order"]
    F --> G["Generate Unique run_id<br/>Insert RUNNING row in etl_run_control"]
    G --> H["EXTRACT<br/>CSV read, encoding fallback,<br/>dtype/col inspection, source_row_number"]
    H --> I["TRANSFORM & VALIDATE<br/>snake_case, dates, domains, numeric,<br/>FK & temporal checks, SHA-256 record_hash"]
    I --> J{"Any Rejected Rows?"}
    J -- "Yes" --> K["Persist Rejected Records<br/>etl_rejected_records + reports/etl/rejected/*.csv"]
    J -- "No" --> L["Incremental / Hash Diff Plan"]
    K --> L
    L --> M["Compare incoming (PK, record_hash)<br/>vs target table & etl_watermarks"]
    M --> N["STAGE / LOAD (Single DB Transaction)<br/>Insert NEW + Update CHANGED only<br/>Skip UNCHANGED rows"]
    N --> O["VERIFY Row Counts<br/>Expected = Existing + Inserted"]
    O --> P{"Commit Succeeded?"}
    P -- "Yes" --> Q["Advance etl_watermarks<br/>Update etl_run_control = SUCCESS"]
    P -- "No" --> R["ROLLBACK Transaction + Watermark<br/>Update etl_run_control = FAILED"]
    Q --> S["Write Batch JSON & CSV Summary<br/>reports/etl/etl_summary_*.json/.csv"]
    R --> S
```

---

## 2. Foreign-Key Topological Processing Order

Datasets are always processed parents-before-children so child validation checks parent primary keys deterministically:

1. `department_master` → `stg_department`
2. `patient_master` → `stg_patient`
3. `appointments` → `stg_appointment` *(Incremental enabled)*
4. `visits` → `stg_visit` *(Incremental enabled)*
5. `lab_orders` → `stg_lab_order`
6. `prescriptions` → `stg_prescription`
7. `pharmacy_dispensing` → `stg_pharmacy_dispensing`
8. `bills` → `stg_bill`
9. `payments` → `stg_payment` *(Cross-table check: `payment_datetime >= bill_date`)*
10. `admissions_discharge` → `stg_admission` *(Temporal check: `discharge_datetime >= admission_datetime`)*

When running a single child dataset (e.g., `--mode incremental --dataset visits`), `pipeline.py` automatically loads valid parent keys from the existing staging tables (`stg_appointment`, `stg_patient`, `stg_department`) so FK integrity is still enforced.

---

## 3. Error Handling & Partial Completion

- **Dataset-level transaction isolation:** Each dataset commits or rolls back atomically. A failure in one dataset never leaves half-loaded rows or a prematurely advanced watermark.
- **No silent failures:** Failed datasets record `run_status = 'FAILED'`, `failed_count`, and redacted `error_message` inside `etl_run_control`.
- **Exit codes:**
  - `0` — All targeted datasets succeeded (`SUCCESS` / `DRY_RUN_SUCCESS`).
  - `1` — Total failure, config/connection error, or invalid CLI argument.
  - `2` — Partial completion (`PARTIAL_SUCCESS`: some datasets succeeded, one or more failed).
- **Fail-fast option:** Pass `--fail-fast` to halt immediately on the first failed dataset.

---

## 4. Logging & Secret Redaction

Every log line written to `logs/etl_pipeline_YYYYMMDD.log` and stdout includes:

```text
2026-12-31 12:33:27 | INFO     | batch=BATCH-20261231-070327-3d5da2 | run=RUN-20261231-070327-03-APPOINTM-c60f52 | dataset=appointments | Loaded stg_appointment (FULL): inserted=320, updated=0, unchanged=0, target_total=320
```

`SecretRedactionFilter` masks both exact `DB_PASSWORD` values and common credential patterns (`password=...`, `pwd=...`, `mysql+mysqlconnector://user:pass@host`) in log messages, tracebacks, and `etl_run_control.error_message`.
