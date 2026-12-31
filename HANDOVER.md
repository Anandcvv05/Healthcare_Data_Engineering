# Member 1 Handover Document

**Hackathon:** Day 10 – Healthcare Data Engineering Hackathon  
**Project:** Healthcare Operations & Patient Journey Intelligence Platform  
**Role:** Member 1 – Data Ingestion & Data Quality Engineer (*Foundation*)  
**Assigned Missions:** **Mission A** (Data Generation & Ingestion) & **Mission B** (Profiling, Standardization, Identity Resolution & Data Quality)  
**Repository:** https://github.com/Anandcvv05/Healthcare_Data_Engineering  
**Status:** Complete & Verified — Ready for Downstream Handover

---

## 1. Requirement Completion Checklist

Every assigned requirement for Member 1 has been implemented, executed, validated, and committed:

- [x] Generate synthetic healthcare datasets using reproducible seed (`SEED = 42`)
- [x] Create and collect all **10 CSV datasets**:
  - `patient_master.csv`, `appointments.csv`, `visits.csv`, `lab_orders.csv`, `prescriptions.csv`, `pharmacy_dispensing.csv`, `bills.csv`, `payments.csv`, `admissions_discharge.csv`, `department_master.csv`
- [x] Read all 10 datasets using **Python & Pandas** (`src/ingestion_dq_pipeline.py`)
- [x] Inspect columns, data types, and sample records (persisted in `reports/data_quality_profiling_report.json` and `reports/dataset_inspection_summary.csv`)
- [x] Identify null values and exact duplicate records across all datasets
- [x] Detect invalid identifiers (regex patterns), invalid statuses (domain whitelists), and invalid date/timestamp formats
- [x] Standardise column names (`snake_case`) and dates/timestamps (ISO 8601: `YYYY-MM-DD` / `YYYY-MM-DD HH:MM:SS`)
- [x] Resolve duplicate patient identities using deterministic matching rules (`Union-Find` clustering)
- [x] Create canonical patient cross-reference table (`data/mapping/patient_identity_xref.csv`) and join `canonical_patient_id` downstream
- [x] Validate foreign-key references across all 10 interconnected datasets in dependency order
- [x] Separate **clean**, **corrected**, and **quarantined** records into dedicated folders
- [x] Attach `rejection_reason` and `source_row_number` to every quarantined record
- [x] Prepare **source-to-target mapping** (`docs/source_to_target_mapping.csv` & `docs/source_to_target_mapping.md`)
- [x] Publish comprehensive **data-quality profiling report** (`reports/data_quality_profiling_report.md`, `.json`, and `dataset_inspection_summary.csv`)

---

## 2. Pipeline Architecture & Data Lineage

```mermaid
flowchart LR
    A["src/generate_synthetic_data.py"] --> B["data/raw/ (10 CSVs, 1,981 rows)"]
    B --> C["src/ingestion_dq_pipeline.py"]
    C --> D["data/clean/ (10 CSVs, 1,938 rows)"]
    C --> E["data/corrected/ (10 CSVs, 699 audit rows)"]
    C --> F["data/quarantine/ (10 CSVs, 43 invalid rows)"]
    C --> G["data/mapping/patient_identity_xref.csv"]
    C --> H["docs/source_to_target_mapping.*"]
    C --> I["reports/data_quality_profiling_report.*"]
```

### Processing Order (Foreign-Key Dependency Chain)
Datasets are validated in topological order so every child table verifies its foreign keys against **clean** parent primary keys:

1. `department_master` (root reference)
2. `patient_master` (root entity → triggers canonical identity resolution)
3. `appointments` → validates `patient_id`, `department_id`
4. `visits` → validates `appointment_id`, `patient_id`, `department_id`
5. `lab_orders` → validates `visit_id`, `patient_id`, `department_id`
6. `prescriptions` → validates `visit_id`, `patient_id`, `department_id`
7. `pharmacy_dispensing` → validates `prescription_id`, `patient_id`
8. `bills` → validates `visit_id`, `patient_id`, `department_id`
9. `payments` → validates `bill_id`, `patient_id`, and `payment_datetime >= bill_date`
10. `admissions_discharge` → validates `visit_id`, `patient_id`, `department_id`, and `discharge_datetime >= admission_datetime`

---

## 3. Handover Inventory (Exact File Paths)

| Handover Category | Path | Description |
| :--- | :--- | :--- |
| **Raw Datasets** | `data/raw/*.csv` | 10 raw synthetic CSVs containing realistic quality defects |
| **Ingestion & DQ Code** | `src/generate_synthetic_data.py` | Reproducible synthetic data generator (`SEED = 42`) |
| **Ingestion & DQ Code** | `src/ingestion_dq_pipeline.py` | End-to-end Pandas ingestion, profiling, standardization, identity resolution, FK validation, and reporting |
| **Clean Datasets** | `data/clean/*.csv` | 10 standardized, FK-validated CSVs enriched with `canonical_patient_id` |
| **Corrected Audit Trail** | `data/corrected/*_corrected.csv` | Records modified by automated standardization (`correction_notes` column) — subset of Clean |
| **Quarantined Datasets** | `data/quarantine/*_quarantined.csv` | Rejected/orphan/duplicate records with `rejection_reason` and `source_row_number` |
| **Patient Identity Mapping** | `data/mapping/patient_identity_xref.csv` | Cross-reference table mapping `raw_patient_id` → `canonical_patient_id` |
| **Source-to-Target Mapping** | `docs/source_to_target_mapping.csv` | Machine-readable column-level lineage (112 field mappings) |
| **Source-to-Target Mapping** | `docs/source_to_target_mapping.md` | Human-readable column-level lineage table |
| **DQ Profiling Report** | `reports/data_quality_profiling_report.md` | Full profiling summary, identity resolution stats, nulls, and quarantine breakdown |
| **DQ Profiling Report** | `reports/data_quality_profiling_report.json` | Machine-readable profiling output including `dtypes` & `sample_records` |
| **Dataset Summary Table** | `reports/dataset_inspection_summary.csv` | Compact CSV table of raw/clean/corrected/quarantined counts and pass rates |
| **Dependencies** | `requirements.txt` | Python dependencies (`pandas>=2.0.0`, `numpy>=1.24.0`) |

---

## 4. Dataset Profiling & Data Quality Results

### Overall Summary
- **Total Datasets:** 10
- **Total Raw Records:** 1,981
- **Total Clean Records:** 1,938 (**97.83%** pass rate)
- **Total Corrected Records (subset of Clean):** 699
- **Total Quarantined Records:** 43 (all tagged with `rejection_reason` & `source_row_number`)

### Per-Dataset Breakdown

| Dataset | Primary Key (Pattern) | Raw Rows | Cols | Null Cells (Raw) | Exact Dups | Clean | Corrected | Quarantined | Pass Rate |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `department_master` | `department_id` (`^DEPT-\d{3}$`) | 12 | 7 | 1 | 1 | 10 | 2 | 2 | 83.33% |
| `patient_master` | `patient_id` (`^PAT-\d{4}$`) | 205 | 14 | 10 | 3 | 198 | 126 | 7 | 96.59% |
| `appointments` | `appointment_id` (`^APT-\d{5}$`) | 327 | 8 | 0 | 3 | 320 | 105 | 7 | 97.86% |
| `visits` | `visit_id` (`^VIS-\d{5}$`) | 265 | 11 | 14 | 2 | 260 | 67 | 5 | 98.11% |
| `lab_orders` | `lab_order_id` (`^LAB-\d{5}$`) | 224 | 10 | 166 | 1 | 220 | 97 | 4 | 98.21% |
| `prescriptions` | `prescription_id` (`^RX-\d{5}$`) | 233 | 11 | 0 | 1 | 230 | 68 | 3 | 98.71% |
| `pharmacy_dispensing` | `dispense_id` (`^DSP-\d{5}$`) | 200 | 10 | 0 | 1 | 197 | 61 | 3 | 98.50% |
| `bills` | `bill_id` (`^BIL-\d{5}$`) | 244 | 13 | 0 | 1 | 240 | 81 | 4 | 98.36% |
| `payments` | `payment_id` (`^PAY-\d{5}$`) | 182 | 8 | 4 | 1 | 178 | 56 | 4 | 97.80% |
| `admissions_discharge` | `admission_id` (`^ADM-\d{5}$`) | 89 | 11 | 51 | 1 | 85 | 36 | 4 | 95.51% |

> **Note on expected nulls:** `lab_orders.result_datetime` / `result_value` (83 each) are null for non-completed orders (`Ordered`, `In-Progress`, `Cancelled`). `admissions_discharge.discharge_datetime` (23) and `discharge_summary` (28) are null for currently `Admitted` / `Cancelled` patients.

---

## 5. Standardization & Validation Rules Applied

### Automated Corrections (logged in `data/corrected/*_corrected.csv`)
- **Column renaming:** Mixed-case/spaced raw headers renamed to strict `snake_case` (e.g., `First Name ` → `first_name`, `Patient_ID` → `patient_id`, `Appt DateTime` → `appointment_datetime`).
- **Whitespace trimming:** Leading/trailing whitespace stripped from all string fields.
- **Date standardization:** `%d/%m/%Y`, `%Y/%m/%d`, `%d-%b-%Y` → ISO `YYYY-MM-DD`.
- **Timestamp standardization:** `%Y-%m-%dT%H:%M:%S`, `%d/%m/%Y %H:%M`, `%Y/%m/%d %H:%M:%S`, `%Y-%m-%d` → ISO `YYYY-MM-DD HH:MM:SS`.
- **Status normalization:** Case-normalized to canonical domain values (e.g., `active` → `Active`, `completed` → `Completed`).
- **Gender normalization:** `m`/`male` → `Male`, `f`/`female` → `Female`, `other` → `Other`.
- **Phone normalization:** Country code prefixes/spaces/hyphens stripped to 10-digit format (e.g., `+91-98765 43210` → `9876543210`).
- **Email normalization:** Lowercased and trimmed.

### Quarantine Rules (logged in `data/quarantine/*_quarantined.csv`)
- Missing or malformed primary keys (regex check)
- Duplicate primary keys (first valid occurrence kept, subsequent duplicates quarantined)
- Invalid/unparseable date or timestamp values (e.g., `1985-13-45`, `32/13/2025 10:00`, `not_a_date`)
- Invalid domain values (`status`, `gender`, `visit_type`)
- Missing required fields (`first_name`, `last_name`, `visit_type`, foreign keys)
- Business/numeric violations: negative `bed_capacity`, non-positive `consultation_minutes`, non-positive `quantity_prescribed`, negative `quantity_dispensed`/`total_cost`, negative `total_amount`/`net_amount`, non-positive `amount_paid`
- Temporal logic violations: `result_datetime < order_datetime`, `payment_datetime < bill_date`, `discharge_datetime < admission_datetime`
- Broken foreign-key references (`INVALID_FK_<COL>:<value>`)

#### Sample Quarantined Records (`data/quarantine/patient_master_quarantined.csv`)
```csv
patient_id,first_name,last_name,date_of_birth,...,status,rejection_reason,source_row_number
PAT-0002,Nandini,Sharma,2003-03-23,...,Active,DUPLICATE_PATIENT_ID,200
BAD-PAT-X,Ghost,Patient,1990-04-12,...,Active,INVALID_PATIENT_ID_FORMAT,203
PAT-9991,,MissingName,1985-13-45,...,INVALID_STATE,INVALID_DATE_FORMAT:date_of_birth; INVALID_STATUS:INVALID_STATE; MISSING_FIRST_NAME,204
,NoID,User,1992-08-20,...,Active,MISSING_PATIENT_ID,205
PAT-9992,Bad,Status,1988-05-19,...,UNKNOWN_STATUS,INVALID_STATUS:UNKNOWN_STATUS,206
```

---

## 6. Canonical Patient Identity Resolution

Duplicate patient identities (different `patient_id` values referring to the same person) are clustered using a **Union-Find** algorithm across 3 deterministic rules evaluated in priority order:

| Priority | Match Rule | Criteria | Confidence | Count |
| :---: | :--- | :--- | :---: | ---: |
| 1 | `PRIMARY_RECORD` | Earliest/lowest-ID canonical anchor per cluster | `1.00` | 180 |
| 2 | `EXACT_NAME_DOB_PHONE` | Normalized `first_name` + `last_name` + `date_of_birth` + `phone_number` | `1.00` | 9 |
| 3 | `EMAIL_DOB` | Normalized `email` + `date_of_birth` | `0.95` | 6 |
| 4 | `PHONE_NATIONAL_ID` / `TRANSITIVE_MATCH` | `phone_number` + `national_id` (or transitive link) | `0.92` / `0.90` | 3 |

- **Result:** `198` valid patient records → **`180` unique canonical patients** (`CAN-PAT-0001` to `CAN-PAT-0180`), with **`18` duplicate identities merged**.

#### Sample Mapping (`data/mapping/patient_identity_xref.csv`)
| `raw_patient_id` | `canonical_patient_id` | `is_primary_record` | `duplicate_group_size` | `match_rule` | `match_confidence` |
| :--- | :--- | :---: | :---: | :--- | :---: |
| `PAT-0001` | `CAN-PAT-0001` | `True` | 2 | `PRIMARY_RECORD` | `1.0` |
| `PAT-0181` | `CAN-PAT-0001` | `False` | 2 | `EXACT_NAME_DOB_PHONE` | `1.0` |
| `PAT-0003` | `CAN-PAT-0003` | `True` | 2 | `PRIMARY_RECORD` | `1.0` |
| `PAT-0189` | `CAN-PAT-0003` | `False` | 2 | `EMAIL_DOB` | `0.95` |
| `PAT-0006` | `CAN-PAT-0006` | `True` | 2 | `PRIMARY_RECORD` | `1.0` |
| `PAT-0195` | `CAN-PAT-0006` | `False` | 2 | `TRANSITIVE_MATCH` | `0.9` |

---

## 7. Downstream Team Handover Notes

For **Members 2, 3, and 4** (Warehouse / Transformation / Analytics / BI / ML):

1. **Always consume `data/clean/*.csv`** — never join directly against `data/raw/`.
2. **Use `canonical_patient_id`** (present in every clean patient-related table and `data/mapping/patient_identity_xref.csv`) for deduplicated patient-level metrics, journey timelines, readmissions, and LTV calculations.
3. **Preserve `raw_patient_id` / `patient_id`** when auditing back to source operational systems.
4. **Use `data/quarantine/*_quarantined.csv`** to build DQ exception dashboards or remediation queues; filter or group by `rejection_reason`.
5. **Reproduce outputs at any time:**
   ```bash
   pip install -r requirements.txt
   python src/generate_synthetic_data.py
   python src/ingestion_dq_pipeline.py
   ```
