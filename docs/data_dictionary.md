# Healthcare data warehouse dictionary

## Scope
Operational analytics using synthetic data only. SQL files 05/06 target the existing dimension/fact tables. SQL 07 uses deduplicated staging views to retain measures and timestamps not present in those facts. This is a prototype, not a fully normalized final warehouse.

## Existing dimensions
|Table|Key|Attributes / purpose|
|---|---|---|
|dim_patient|patient_key (surrogate), patient_id (business)|first_name, last_name, date_of_birth, gender, city, state, blood_group, insurance_provider, status. Patient identity should ultimately use canonical_patient_id; current fact joins use patient_id.|
|dim_department|department_key, department_id|department_name; organizational grouping.|
|dim_doctor|doctor_key, doctor_id|doctor_name, specialization; IDs sourced from appointments, names unavailable.|
|dim_date|date_key (YYYYMMDD)|full_date, day_number, month_number, month_name, quarter_number, year_number, day_name. Current SQL seeds 2026 only.|

## Existing facts
|Table|Grain / business ID|Dimension links|Measures|
|---|---|---|---|
|fact_visit|one visit / visit_id|patient, department, doctor (nullable), date|No stored measures|
|fact_billing|one bill / bill_id|patient, department, date|total_amount = net_amount|
|fact_payment|one payment / payment_id|patient, date|payment_amount; status not stored|
|fact_lab|one lab order / lab_order_id|patient, date|No stored measures|
|fact_pharmacy|one dispensing / dispensing_id (source dispense_id)|patient, date|No stored measures|

## Staging source fields used
|Source|Business ID|Fields used by integration/analytics|
|---|---|---|
|stg_patient|patient_id|first_name,last_name,date_of_birth,gender,city,state,blood_group,insurance_provider,status,canonical_patient_id|
|stg_department|department_id|department_name|
|stg_appointment|appointment_id|patient_id,department_id,doctor_id,appointment_datetime,status|
|stg_visit|visit_id|appointment_id,patient_id,department_id,checkin_time,consultation_start,consultation_end,visit_status|
|stg_lab_order|lab_order_id|visit_id,test_code,ordered_at,result_ready_at,lab_status|
|stg_prescription|prescription_id|visit_id,medicine_code,prescribed_quantity|
|stg_pharmacy_dispensing|dispense_id|prescription_id,medicine_code,dispensed_quantity,dispensed_at|
|stg_bill|bill_id|visit_id,bill_date,consultation_charge,lab_charge,pharmacy_charge,discount,net_amount|
|stg_payment|payment_id|bill_id,payment_datetime,amount,payment_status|
|stg_admission|admission_id|patient_id,visit_id,admitted_at,discharged_at|

## Relationships
Patient → appointment/visit/admission. Department → appointment/visit. Doctor → appointment. Appointment → visit. Visit → lab, prescription, bill. Prescription + medicine_code → dispensing. Bill → payment. Warehouse facts use surrogate keys; source integration uses business IDs.

## Rules and limitations
- Repeated identical source rows are deduplicated. Conflicting versions are not automatically resolved; the integration views choose the lowest ordering field. Review conflicts before publishing.
- SQL 05 skips conflicting patient attributes. SQL 06 uses INSERT IGNORE and does not update corrections; use a version-aware upsert for corrected batches.
- Fact loads require matching dimensions and 2026 dates. Missing links are skipped and must be investigated.
- Successful payment status variants are assumed SUCCESS, SUCCESSFUL, COMPLETED; verify actual values.
- Pending lab threshold is 24 hours, adjustable in query 6.
- Current analytics use staging integration views, not the limited facts. Empty staging produces empty or zero reports.
- Before loading, compare actual columns with this dictionary using INFORMATION_SCHEMA. The project brief is the basis for non-patient fields, not a verified database schema.
