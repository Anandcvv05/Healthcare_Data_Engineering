# Data Quality & Profiling Report

**Project:** Healthcare Operations & Patient Journey Intelligence Platform  
**Owner:** Member 1 – Data Ingestion & Data Quality Engineer (Missions A & B)  
**Generated At:** 2026-12-31T10:25:47

## 1. Executive Summary

| Metric | Value |
| :--- | ---: |
| Datasets Processed | 10 |
| Total Raw Records | 1981 |
| Total Clean Records | 1938 |
| Total Corrected Records (subset of Clean) | 699 |
| Total Quarantined Records | 43 |
| Overall Quality Pass Rate | 97.83% |

## 2. Dataset-Level Profiling & DQ Metrics

| Dataset | Raw Rows | Cols | Null Cells (Raw) | Exact Dups (Raw) | Clean | Corrected | Quarantined | Pass Rate |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `department_master` | 12 | 7 | 1 | 1 | 10 | 2 | 2 | 83.33% |
| `patient_master` | 205 | 14 | 10 | 3 | 198 | 126 | 7 | 96.59% |
| `appointments` | 327 | 8 | 0 | 3 | 320 | 105 | 7 | 97.86% |
| `visits` | 265 | 11 | 14 | 2 | 260 | 67 | 5 | 98.11% |
| `lab_orders` | 224 | 10 | 166 | 1 | 220 | 97 | 4 | 98.21% |
| `prescriptions` | 233 | 11 | 0 | 1 | 230 | 68 | 3 | 98.71% |
| `pharmacy_dispensing` | 200 | 10 | 0 | 1 | 197 | 61 | 3 | 98.5% |
| `bills` | 244 | 13 | 0 | 1 | 240 | 81 | 4 | 98.36% |
| `payments` | 182 | 8 | 4 | 1 | 178 | 56 | 4 | 97.8% |
| `admissions_discharge` | 89 | 11 | 51 | 1 | 85 | 36 | 4 | 95.51% |

## 3. Canonical Patient Identity Resolution

- **Valid Patient Records Analyzed:** 198
- **Unique Canonical Patients Created:** 180
- **Duplicate Identities Resolved & Linked:** 18
- **Cross-Reference File:** `data/mapping/patient_identity_xref.csv`

| Match Rule | Confidence | Record Count |
| :--- | :---: | ---: |
| `PRIMARY_RECORD` | 1.00 | 180 |
| `EXACT_NAME_DOB_PHONE` | 1.00 | 9 |
| `EMAIL_DOB` | 0.95 | 6 |
| `TRANSITIVE_MATCH` | 0.90 | 3 |

## 4. Quarantine Rejection Reason Breakdown

### `department_master` (2 quarantined rows)

| Rejection Reason | Count |
| :--- | ---: |
| `DUPLICATE_DEPARTMENT_ID` | 1 |
| `INVALID_DATE_FORMAT:created_date` | 1 |
| `INVALID_DEPARTMENT_ID_FORMAT` | 1 |
| `INVALID_STATUS:CLOSED_FOREVER` | 1 |
| `NEGATIVE_BED_CAPACITY` | 1 |

### `patient_master` (7 quarantined rows)

| Rejection Reason | Count |
| :--- | ---: |
| `DUPLICATE_PATIENT_ID` | 3 |
| `INVALID_DATE_FORMAT:date_of_birth` | 1 |
| `INVALID_PATIENT_ID_FORMAT` | 1 |
| `INVALID_STATUS:INVALID_STATE` | 1 |
| `INVALID_STATUS:UNKNOWN_STATUS` | 1 |
| `MISSING_FIRST_NAME` | 1 |
| `MISSING_PATIENT_ID` | 1 |

### `appointments` (7 quarantined rows)

| Rejection Reason | Count |
| :--- | ---: |
| `DUPLICATE_APPOINTMENT_ID` | 3 |
| `INVALID_APPOINTMENT_ID_FORMAT` | 1 |
| `INVALID_FK_DEPARTMENT_ID:DEPT-999` | 1 |
| `INVALID_FK_PATIENT_ID:PAT-8888` | 1 |
| `INVALID_STATUS:MAYBE` | 1 |
| `INVALID_TIMESTAMP_FORMAT:appointment_datetime` | 2 |

### `visits` (5 quarantined rows)

| Rejection Reason | Count |
| :--- | ---: |
| `DUPLICATE_VISIT_ID` | 2 |
| `INVALID_CONSULTATION_MINUTES` | 1 |
| `INVALID_FK_APPOINTMENT_ID:APT-77777` | 1 |
| `INVALID_FK_PATIENT_ID:PAT-7777` | 1 |
| `INVALID_TIMESTAMP_FORMAT:visit_datetime` | 1 |
| `INVALID_VISIT_ID_FORMAT` | 1 |
| `INVALID_VISIT_TYPE:INVALID_TYPE` | 1 |

### `lab_orders` (4 quarantined rows)

| Rejection Reason | Count |
| :--- | ---: |
| `DUPLICATE_LAB_ORDER_ID` | 1 |
| `INVALID_FK_VISIT_ID:VIS-88888` | 1 |
| `INVALID_LAB_ORDER_ID_FORMAT` | 1 |
| `INVALID_STATUS:BAD_STATUS` | 1 |
| `RESULT_BEFORE_ORDER_DATETIME` | 1 |

### `prescriptions` (3 quarantined rows)

| Rejection Reason | Count |
| :--- | ---: |
| `DUPLICATE_PRESCRIPTION_ID` | 1 |
| `INVALID_FK_VISIT_ID:VIS-77777` | 1 |
| `NON_POSITIVE_QUANTITY_PRESCRIBED` | 1 |

### `pharmacy_dispensing` (3 quarantined rows)

| Rejection Reason | Count |
| :--- | ---: |
| `DUPLICATE_DISPENSE_ID` | 1 |
| `INVALID_FK_PRESCRIPTION_ID:RX-88888` | 1 |
| `NEGATIVE_QUANTITY_DISPENSED` | 1 |
| `NEGATIVE_TOTAL_COST` | 1 |

### `bills` (4 quarantined rows)

| Rejection Reason | Count |
| :--- | ---: |
| `DUPLICATE_BILL_ID` | 1 |
| `INVALID_BILL_ID_FORMAT` | 1 |
| `INVALID_DATE_FORMAT:bill_date` | 1 |
| `INVALID_FK_VISIT_ID:VIS-66666` | 1 |
| `INVALID_STATUS:VOIDED_ERROR` | 1 |
| `NEGATIVE_NET_AMOUNT` | 1 |
| `NEGATIVE_TOTAL_AMOUNT` | 1 |

### `payments` (4 quarantined rows)

| Rejection Reason | Count |
| :--- | ---: |
| `DUPLICATE_PAYMENT_ID` | 1 |
| `INVALID_FK_BILL_ID:BIL-88888` | 1 |
| `NON_POSITIVE_PAYMENT_AMOUNT` | 1 |
| `PAYMENT_BEFORE_BILL_DATE` | 1 |

### `admissions_discharge` (4 quarantined rows)

| Rejection Reason | Count |
| :--- | ---: |
| `DISCHARGE_BEFORE_ADMISSION_DATETIME` | 1 |
| `DUPLICATE_ADMISSION_ID` | 1 |
| `INVALID_ADMISSION_ID_FORMAT` | 1 |
| `INVALID_FK_PATIENT_ID:PAT-6666` | 1 |
| `INVALID_STATUS:ESCAPED` | 1 |

## 5. Raw Null Value Details

- **`department_master`**: `Head of Dept`: 1
- **`patient_master`**: `Patient ID`: 1, `First Name `: 1, `Email Address`: 5, `Blood Group`: 3
- **`appointments`**: No nulls detected
- **`visits`**: `Chief Complaint`: 14
- **`lab_orders`**: `Result DateTime`: 83, `Result Value`: 83
- **`prescriptions`**: No nulls detected
- **`pharmacy_dispensing`**: No nulls detected
- **`bills`**: No nulls detected
- **`payments`**: `Transaction Ref`: 4
- **`admissions_discharge`**: `Discharge DateTime`: 23, `Discharge Summary`: 28
