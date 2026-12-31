# Healthcare_Data_Engineering

Day 10 – Healthcare Data Engineering Hackathon  
**Healthcare Operations & Patient Journey Intelligence Platform**

## Member 1 – Data Ingestion & Data Quality Engineer (Foundation)
**Assigned Missions:** A and B

### Overview
This repository contains the **foundation layer** built by Member 1:
- **Mission A (Synthetic Data Generation & Raw Ingestion):** Generates and ingests 10 interconnected synthetic healthcare CSV datasets with realistic data-quality issues (nulls, exact duplicates, duplicate patient identities, inconsistent column names, mixed/invalid date formats, invalid identifiers, invalid statuses, numeric anomalies, and broken foreign keys).
- **Mission B (Profiling, Standardization, Identity Resolution & Data Quality):** Profiles all datasets using Python & Pandas, standardizes schemas/timestamps, resolves duplicate patient identities via deterministic matching rules into a canonical cross-reference table, validates foreign-key integrity, separates **clean**, **corrected**, and **quarantined** records (with `rejection_reason`), and publishes a **source-to-target mapping** and **data-quality profiling report**.

### Repository Structure
```text
Healthcare_Data_Engineering/
├── data/
│   ├── raw/                         # 10 synthetic raw CSV datasets (Mission A)
│   ├── clean/                       # 10 standardized, validated clean CSV datasets
│   ├── corrected/                   # Records modified by automated standardization/fixes
│   ├── quarantine/                  # Invalid/orphan records with rejection_reason
│   └── mapping/
│       └── patient_identity_xref.csv  # Canonical patient cross-reference table
├── docs/
│   ├── source_to_target_mapping.csv
│   └── source_to_target_mapping.md
├── reports/
│   ├── data_quality_profiling_report.md
│   ├── data_quality_profiling_report.json
│   └── dataset_inspection_summary.csv
├── src/
│   ├── __init__.py
│   ├── generate_synthetic_data.py
│   └── ingestion_dq_pipeline.py
├── requirements.txt
└── README.md
```

### Datasets (10 CSVs)
1. `department_master.csv`
2. `patient_master.csv`
3. `appointments.csv`
4. `visits.csv`
5. `lab_orders.csv`
6. `prescriptions.csv`
7. `pharmacy_dispensing.csv`
8. `bills.csv`
9. `payments.csv`
10. `admissions_discharge.csv`

### How to Run
```bash
pip install -r requirements.txt
python src/generate_synthetic_data.py
python src/ingestion_dq_pipeline.py
```

### Handover Deliverables (Member 1 → Downstream Team)
See the full handover guide in [HANDOVER.md](HANDOVER.md) for checklist verification, architecture lineage, DQ metrics, identity-resolution rules, and downstream usage notes.

- Raw datasets: `data/raw/` (10 CSVs, 1,981 rows)
- Ingestion & DQ pipeline code: `src/`
- Clean datasets: `data/clean/` (10 CSVs, 1,938 rows — 97.83% pass rate)
- Corrected audit trail datasets: `data/corrected/` (699 rows)
- Quarantined datasets (with `rejection_reason`): `data/quarantine/` (43 rows)
- Canonical patient identity mapping: `data/mapping/patient_identity_xref.csv` (198 → 180 canonical IDs)
- Source-to-target mapping: `docs/source_to_target_mapping.csv` & `docs/source_to_target_mapping.md`
- Data-quality profiling report: `reports/data_quality_profiling_report.md`, `reports/data_quality_profiling_report.json` & `reports/dataset_inspection_summary.csv`
