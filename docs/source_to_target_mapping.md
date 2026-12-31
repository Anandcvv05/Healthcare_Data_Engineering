# Source-to-Target Mapping

Member 1 – Mission B deliverable mapping raw CSV schemas (`data/raw/`) to standardized clean datasets (`data/clean/`).

| Source File | Source Column | Target Table | Target Column | Target Dtype | Transformation Rule |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `data/raw/department_master.csv` | `Department ID` | `clean_department_master` | `department_id` | `object` | Rename to snake_case; validate ID regex and/or FK integrity |
| `data/raw/department_master.csv` | `Dept Name` | `clean_department_master` | `department_name` | `object` | Rename to snake_case; trim whitespace |
| `data/raw/department_master.csv` | `Building Block` | `clean_department_master` | `building_block` | `object` | Rename to snake_case; trim whitespace |
| `data/raw/department_master.csv` | `Head of Dept` | `clean_department_master` | `head_of_department` | `object` | Rename to snake_case; trim whitespace |
| `data/raw/department_master.csv` | `Bed Capacity` | `clean_department_master` | `bed_capacity` | `int64` | Rename to snake_case; trim whitespace |
| `data/raw/department_master.csv` | `Status ` | `clean_department_master` | `status` | `object` | Rename to snake_case; normalize case; validate domain list |
| `data/raw/department_master.csv` | `Created Date` | `clean_department_master` | `created_date` | `object` | Rename to snake_case; standardize to ISO YYYY-MM-DD; reject invalid |
| `data/raw/patient_master.csv` | `Patient ID` | `clean_patient_master` | `patient_id` | `object` | Rename to snake_case; validate ID regex and/or FK integrity |
| `data/raw/patient_master.csv` | `First Name ` | `clean_patient_master` | `first_name` | `object` | Rename to snake_case; trim whitespace |
| `data/raw/patient_master.csv` | `Last Name` | `clean_patient_master` | `last_name` | `object` | Rename to snake_case; trim whitespace |
| `data/raw/patient_master.csv` | `Date of Birth` | `clean_patient_master` | `date_of_birth` | `object` | Rename to snake_case; standardize to ISO YYYY-MM-DD; reject invalid |
| `data/raw/patient_master.csv` | `Gender` | `clean_patient_master` | `gender` | `object` | Rename to snake_case; map M/F/case to Male/Female/Other |
| `data/raw/patient_master.csv` | `Phone Number` | `clean_patient_master` | `phone_number` | `object` | Rename to snake_case; strip formatting to 10 digits |
| `data/raw/patient_master.csv` | `Email Address` | `clean_patient_master` | `email` | `object` | Rename to snake_case; trim & lowercase |
| `data/raw/patient_master.csv` | `National ID` | `clean_patient_master` | `national_id` | `object` | Rename to snake_case; validate ID regex and/or FK integrity |
| `data/raw/patient_master.csv` | `City` | `clean_patient_master` | `city` | `object` | Rename to snake_case; trim whitespace |
| `data/raw/patient_master.csv` | `State` | `clean_patient_master` | `state` | `object` | Rename to snake_case; trim whitespace |
| `data/raw/patient_master.csv` | `Blood Group` | `clean_patient_master` | `blood_group` | `object` | Rename to snake_case; trim whitespace |
| `data/raw/patient_master.csv` | `Insurance Provider` | `clean_patient_master` | `insurance_provider` | `object` | Rename to snake_case; trim whitespace |
| `data/raw/patient_master.csv` | `Status` | `clean_patient_master` | `status` | `object` | Rename to snake_case; normalize case; validate domain list |
| `data/raw/patient_master.csv` | `Registered Date` | `clean_patient_master` | `registered_date` | `object` | Rename to snake_case; standardize to ISO YYYY-MM-DD; reject invalid |
| `data/mapping/patient_identity_xref.csv` | `canonical_patient_id` | `clean_patient_master` | `canonical_patient_id` | `object` | Joined via patient_id -> canonical_patient_id cross-reference table |
| `data/raw/appointments.csv` | `Appointment ID` | `clean_appointments` | `appointment_id` | `object` | Rename to snake_case; validate ID regex and/or FK integrity |
| `data/raw/appointments.csv` | `Patient_ID` | `clean_appointments` | `patient_id` | `object` | Rename to snake_case; validate ID regex and/or FK integrity |
| `data/raw/appointments.csv` | `Department ID` | `clean_appointments` | `department_id` | `object` | Rename to snake_case; validate ID regex and/or FK integrity |
| `data/raw/appointments.csv` | `Doctor ID` | `clean_appointments` | `doctor_id` | `object` | Rename to snake_case; validate ID regex and/or FK integrity |
| `data/raw/appointments.csv` | `Appt DateTime` | `clean_appointments` | `appointment_datetime` | `object` | Rename to snake_case; standardize to ISO YYYY-MM-DD HH:MM:SS; reject invalid |
| `data/raw/appointments.csv` | `Appointment Type` | `clean_appointments` | `appointment_type` | `object` | Rename to snake_case; trim whitespace |
| `data/raw/appointments.csv` | `Status` | `clean_appointments` | `status` | `object` | Rename to snake_case; normalize case; validate domain list |
| `data/raw/appointments.csv` | `Reason for Visit` | `clean_appointments` | `reason_for_visit` | `object` | Rename to snake_case; trim whitespace |
| `data/mapping/patient_identity_xref.csv` | `canonical_patient_id` | `clean_appointments` | `canonical_patient_id` | `object` | Joined via patient_id -> canonical_patient_id cross-reference table |
| `data/raw/visits.csv` | `Visit ID` | `clean_visits` | `visit_id` | `object` | Rename to snake_case; validate ID regex and/or FK integrity |
| `data/raw/visits.csv` | `Appointment ID` | `clean_visits` | `appointment_id` | `object` | Rename to snake_case; validate ID regex and/or FK integrity |
| `data/raw/visits.csv` | `Patient ID` | `clean_visits` | `patient_id` | `object` | Rename to snake_case; validate ID regex and/or FK integrity |
| `data/raw/visits.csv` | `Dept ID` | `clean_visits` | `department_id` | `object` | Rename to snake_case; validate ID regex and/or FK integrity |
| `data/raw/visits.csv` | `Doctor ID` | `clean_visits` | `doctor_id` | `object` | Rename to snake_case; validate ID regex and/or FK integrity |
| `data/raw/visits.csv` | `Visit DateTime` | `clean_visits` | `visit_datetime` | `object` | Rename to snake_case; standardize to ISO YYYY-MM-DD HH:MM:SS; reject invalid |
| `data/raw/visits.csv` | `Visit Type` | `clean_visits` | `visit_type` | `object` | Rename to snake_case; trim whitespace |
| `data/raw/visits.csv` | `Diagnosis` | `clean_visits` | `diagnosis` | `object` | Rename to snake_case; trim whitespace |
| `data/raw/visits.csv` | `ICD10 Code` | `clean_visits` | `icd10_code` | `object` | Rename to snake_case; trim whitespace |
| `data/raw/visits.csv` | `Consultation Minutes` | `clean_visits` | `consultation_minutes` | `int64` | Rename to snake_case; trim whitespace |
| `data/raw/visits.csv` | `Chief Complaint` | `clean_visits` | `chief_complaint` | `object` | Rename to snake_case; trim whitespace |
| `data/mapping/patient_identity_xref.csv` | `canonical_patient_id` | `clean_visits` | `canonical_patient_id` | `object` | Joined via patient_id -> canonical_patient_id cross-reference table |
| `data/raw/lab_orders.csv` | `Lab Order ID` | `clean_lab_orders` | `lab_order_id` | `object` | Rename to snake_case; validate ID regex and/or FK integrity |
| `data/raw/lab_orders.csv` | `Visit ID` | `clean_lab_orders` | `visit_id` | `object` | Rename to snake_case; validate ID regex and/or FK integrity |
| `data/raw/lab_orders.csv` | `Patient ID` | `clean_lab_orders` | `patient_id` | `object` | Rename to snake_case; validate ID regex and/or FK integrity |
| `data/raw/lab_orders.csv` | `Ordering Dept ID` | `clean_lab_orders` | `department_id` | `object` | Rename to snake_case; validate ID regex and/or FK integrity |
| `data/raw/lab_orders.csv` | `Test Name` | `clean_lab_orders` | `test_name` | `object` | Rename to snake_case; trim whitespace |
| `data/raw/lab_orders.csv` | `Test Category` | `clean_lab_orders` | `test_category` | `object` | Rename to snake_case; trim whitespace |
| `data/raw/lab_orders.csv` | `Order DateTime` | `clean_lab_orders` | `order_datetime` | `object` | Rename to snake_case; standardize to ISO YYYY-MM-DD HH:MM:SS; reject invalid |
| `data/raw/lab_orders.csv` | `Result DateTime` | `clean_lab_orders` | `result_datetime` | `object` | Rename to snake_case; standardize to ISO YYYY-MM-DD HH:MM:SS; reject invalid |
| `data/raw/lab_orders.csv` | `Result Value` | `clean_lab_orders` | `result_value` | `object` | Rename to snake_case; trim whitespace |
| `data/raw/lab_orders.csv` | `Status` | `clean_lab_orders` | `status` | `object` | Rename to snake_case; normalize case; validate domain list |
| `data/mapping/patient_identity_xref.csv` | `canonical_patient_id` | `clean_lab_orders` | `canonical_patient_id` | `object` | Joined via patient_id -> canonical_patient_id cross-reference table |
| `data/raw/prescriptions.csv` | `Prescription ID` | `clean_prescriptions` | `prescription_id` | `object` | Rename to snake_case; validate ID regex and/or FK integrity |
| `data/raw/prescriptions.csv` | `Visit ID` | `clean_prescriptions` | `visit_id` | `object` | Rename to snake_case; validate ID regex and/or FK integrity |
| `data/raw/prescriptions.csv` | `Patient ID` | `clean_prescriptions` | `patient_id` | `object` | Rename to snake_case; validate ID regex and/or FK integrity |
| `data/raw/prescriptions.csv` | `Department ID` | `clean_prescriptions` | `department_id` | `object` | Rename to snake_case; validate ID regex and/or FK integrity |
| `data/raw/prescriptions.csv` | `Medication Name` | `clean_prescriptions` | `medication_name` | `object` | Rename to snake_case; trim whitespace |
| `data/raw/prescriptions.csv` | `Dosage Form` | `clean_prescriptions` | `dosage_form` | `object` | Rename to snake_case; trim whitespace |
| `data/raw/prescriptions.csv` | `Dosage Instructions` | `clean_prescriptions` | `dosage_instructions` | `object` | Rename to snake_case; trim whitespace |
| `data/raw/prescriptions.csv` | `Quantity Prescribed` | `clean_prescriptions` | `quantity_prescribed` | `int64` | Rename to snake_case; trim whitespace |
| `data/raw/prescriptions.csv` | `Duration Days` | `clean_prescriptions` | `duration_days` | `int64` | Rename to snake_case; trim whitespace |
| `data/raw/prescriptions.csv` | `Prescribed Date` | `clean_prescriptions` | `prescribed_date` | `object` | Rename to snake_case; standardize to ISO YYYY-MM-DD; reject invalid |
| `data/raw/prescriptions.csv` | `Status` | `clean_prescriptions` | `status` | `object` | Rename to snake_case; normalize case; validate domain list |
| `data/mapping/patient_identity_xref.csv` | `canonical_patient_id` | `clean_prescriptions` | `canonical_patient_id` | `object` | Joined via patient_id -> canonical_patient_id cross-reference table |
| `data/raw/pharmacy_dispensing.csv` | `Dispense ID` | `clean_pharmacy_dispensing` | `dispense_id` | `object` | Rename to snake_case; validate ID regex and/or FK integrity |
| `data/raw/pharmacy_dispensing.csv` | `Prescription ID` | `clean_pharmacy_dispensing` | `prescription_id` | `object` | Rename to snake_case; validate ID regex and/or FK integrity |
| `data/raw/pharmacy_dispensing.csv` | `Patient ID` | `clean_pharmacy_dispensing` | `patient_id` | `object` | Rename to snake_case; validate ID regex and/or FK integrity |
| `data/raw/pharmacy_dispensing.csv` | `Medication Name` | `clean_pharmacy_dispensing` | `medication_name` | `object` | Rename to snake_case; trim whitespace |
| `data/raw/pharmacy_dispensing.csv` | `Dispensed DateTime` | `clean_pharmacy_dispensing` | `dispensed_datetime` | `object` | Rename to snake_case; standardize to ISO YYYY-MM-DD HH:MM:SS; reject invalid |
| `data/raw/pharmacy_dispensing.csv` | `Quantity Dispensed` | `clean_pharmacy_dispensing` | `quantity_dispensed` | `int64` | Rename to snake_case; trim whitespace |
| `data/raw/pharmacy_dispensing.csv` | `Unit Price` | `clean_pharmacy_dispensing` | `unit_price` | `float64` | Rename to snake_case; trim whitespace |
| `data/raw/pharmacy_dispensing.csv` | `Total Cost` | `clean_pharmacy_dispensing` | `total_cost` | `float64` | Rename to snake_case; trim whitespace |
| `data/raw/pharmacy_dispensing.csv` | `Pharmacist ID` | `clean_pharmacy_dispensing` | `pharmacist_id` | `object` | Rename to snake_case; validate ID regex and/or FK integrity |
| `data/raw/pharmacy_dispensing.csv` | `Status` | `clean_pharmacy_dispensing` | `status` | `object` | Rename to snake_case; normalize case; validate domain list |
| `data/mapping/patient_identity_xref.csv` | `canonical_patient_id` | `clean_pharmacy_dispensing` | `canonical_patient_id` | `object` | Joined via patient_id -> canonical_patient_id cross-reference table |
| `data/raw/bills.csv` | `Bill ID` | `clean_bills` | `bill_id` | `object` | Rename to snake_case; validate ID regex and/or FK integrity |
| `data/raw/bills.csv` | `Visit ID` | `clean_bills` | `visit_id` | `object` | Rename to snake_case; validate ID regex and/or FK integrity |
| `data/raw/bills.csv` | `Patient ID` | `clean_bills` | `patient_id` | `object` | Rename to snake_case; validate ID regex and/or FK integrity |
| `data/raw/bills.csv` | `Department ID` | `clean_bills` | `department_id` | `object` | Rename to snake_case; validate ID regex and/or FK integrity |
| `data/raw/bills.csv` | `Bill Date` | `clean_bills` | `bill_date` | `object` | Rename to snake_case; standardize to ISO YYYY-MM-DD; reject invalid |
| `data/raw/bills.csv` | `Consultation Fee` | `clean_bills` | `consultation_fee` | `float64` | Rename to snake_case; trim whitespace |
| `data/raw/bills.csv` | `Lab Fee` | `clean_bills` | `lab_fee` | `float64` | Rename to snake_case; trim whitespace |
| `data/raw/bills.csv` | `Pharmacy Fee` | `clean_bills` | `pharmacy_fee` | `float64` | Rename to snake_case; trim whitespace |
| `data/raw/bills.csv` | `Room Fee` | `clean_bills` | `room_fee` | `float64` | Rename to snake_case; trim whitespace |
| `data/raw/bills.csv` | `Total Amount` | `clean_bills` | `total_amount` | `float64` | Rename to snake_case; trim whitespace |
| `data/raw/bills.csv` | `Discount Amount` | `clean_bills` | `discount_amount` | `float64` | Rename to snake_case; trim whitespace |
| `data/raw/bills.csv` | `Net Amount` | `clean_bills` | `net_amount` | `float64` | Rename to snake_case; trim whitespace |
| `data/raw/bills.csv` | `Status` | `clean_bills` | `status` | `object` | Rename to snake_case; normalize case; validate domain list |
| `data/mapping/patient_identity_xref.csv` | `canonical_patient_id` | `clean_bills` | `canonical_patient_id` | `object` | Joined via patient_id -> canonical_patient_id cross-reference table |
| `data/raw/payments.csv` | `Payment ID` | `clean_payments` | `payment_id` | `object` | Rename to snake_case; validate ID regex and/or FK integrity |
| `data/raw/payments.csv` | `Bill ID` | `clean_payments` | `bill_id` | `object` | Rename to snake_case; validate ID regex and/or FK integrity |
| `data/raw/payments.csv` | `Patient ID` | `clean_payments` | `patient_id` | `object` | Rename to snake_case; validate ID regex and/or FK integrity |
| `data/raw/payments.csv` | `Payment DateTime` | `clean_payments` | `payment_datetime` | `object` | Rename to snake_case; standardize to ISO YYYY-MM-DD HH:MM:SS; reject invalid |
| `data/raw/payments.csv` | `Amount Paid` | `clean_payments` | `amount_paid` | `float64` | Rename to snake_case; trim whitespace |
| `data/raw/payments.csv` | `Payment Method` | `clean_payments` | `payment_method` | `object` | Rename to snake_case; trim whitespace |
| `data/raw/payments.csv` | `Transaction Ref` | `clean_payments` | `transaction_ref` | `object` | Rename to snake_case; trim whitespace |
| `data/raw/payments.csv` | `Status` | `clean_payments` | `status` | `object` | Rename to snake_case; normalize case; validate domain list |
| `data/mapping/patient_identity_xref.csv` | `canonical_patient_id` | `clean_payments` | `canonical_patient_id` | `object` | Joined via patient_id -> canonical_patient_id cross-reference table |
| `data/raw/admissions_discharge.csv` | `Admission ID` | `clean_admissions_discharge` | `admission_id` | `object` | Rename to snake_case; validate ID regex and/or FK integrity |
| `data/raw/admissions_discharge.csv` | `Visit ID` | `clean_admissions_discharge` | `visit_id` | `object` | Rename to snake_case; validate ID regex and/or FK integrity |
| `data/raw/admissions_discharge.csv` | `Patient ID` | `clean_admissions_discharge` | `patient_id` | `object` | Rename to snake_case; validate ID regex and/or FK integrity |
| `data/raw/admissions_discharge.csv` | `Department ID` | `clean_admissions_discharge` | `department_id` | `object` | Rename to snake_case; validate ID regex and/or FK integrity |
| `data/raw/admissions_discharge.csv` | `Ward` | `clean_admissions_discharge` | `ward` | `object` | Rename to snake_case; trim whitespace |
| `data/raw/admissions_discharge.csv` | `Bed Number` | `clean_admissions_discharge` | `bed_number` | `object` | Rename to snake_case; trim whitespace |
| `data/raw/admissions_discharge.csv` | `Admission Type` | `clean_admissions_discharge` | `admission_type` | `object` | Rename to snake_case; trim whitespace |
| `data/raw/admissions_discharge.csv` | `Admission DateTime` | `clean_admissions_discharge` | `admission_datetime` | `object` | Rename to snake_case; standardize to ISO YYYY-MM-DD HH:MM:SS; reject invalid |
| `data/raw/admissions_discharge.csv` | `Discharge DateTime` | `clean_admissions_discharge` | `discharge_datetime` | `object` | Rename to snake_case; standardize to ISO YYYY-MM-DD HH:MM:SS; reject invalid |
| `data/raw/admissions_discharge.csv` | `Discharge Summary` | `clean_admissions_discharge` | `discharge_summary` | `object` | Rename to snake_case; trim whitespace |
| `data/raw/admissions_discharge.csv` | `Status` | `clean_admissions_discharge` | `status` | `object` | Rename to snake_case; normalize case; validate domain list |
| `data/mapping/patient_identity_xref.csv` | `canonical_patient_id` | `clean_admissions_discharge` | `canonical_patient_id` | `object` | Joined via patient_id -> canonical_patient_id cross-reference table |
