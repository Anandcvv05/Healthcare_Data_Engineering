-- Existing fact tables contain only the limited columns previously defined.
-- Orphan rows and dates outside dim_date are not loaded. Investigate with 08.
USE healthcare_dwh;
START TRANSACTION;
INSERT IGNORE INTO fact_visit(visit_id,patient_key,department_key,doctor_key,date_key)
SELECT DISTINCT v.visit_id,p.patient_key,d.department_key,dr.doctor_key,dt.date_key
FROM stg_visit v JOIN dim_patient p ON p.patient_id=v.patient_id
JOIN dim_department d ON d.department_id=v.department_id
JOIN dim_date dt ON dt.full_date=DATE(v.checkin_time)
LEFT JOIN stg_appointment a ON a.appointment_id=v.appointment_id
LEFT JOIN dim_doctor dr ON dr.doctor_id=a.doctor_id
WHERE v.visit_id IS NOT NULL AND v.checkin_time IS NOT NULL;
INSERT IGNORE INTO fact_billing(bill_id,patient_key,department_key,date_key,total_amount)
SELECT DISTINCT b.bill_id,p.patient_key,d.department_key,dt.date_key,b.net_amount
FROM stg_bill b JOIN stg_visit v ON v.visit_id=b.visit_id
JOIN dim_patient p ON p.patient_id=v.patient_id
JOIN dim_department d ON d.department_id=v.department_id
JOIN dim_date dt ON dt.full_date=DATE(b.bill_date)
WHERE b.bill_id IS NOT NULL AND b.net_amount>=0;
INSERT IGNORE INTO fact_payment(payment_id,patient_key,date_key,payment_amount)
SELECT DISTINCT pay.payment_id,p.patient_key,dt.date_key,pay.amount
FROM stg_payment pay JOIN stg_bill b ON b.bill_id=pay.bill_id
JOIN stg_visit v ON v.visit_id=b.visit_id JOIN dim_patient p ON p.patient_id=v.patient_id
JOIN dim_date dt ON dt.full_date=DATE(pay.payment_datetime)
WHERE pay.payment_id IS NOT NULL AND pay.amount>=0;
INSERT IGNORE INTO fact_lab(lab_order_id,patient_key,date_key)
SELECT DISTINCT l.lab_order_id,p.patient_key,dt.date_key
FROM stg_lab_order l JOIN stg_visit v ON v.visit_id=l.visit_id
JOIN dim_patient p ON p.patient_id=v.patient_id JOIN dim_date dt ON dt.full_date=DATE(l.ordered_at)
WHERE l.lab_order_id IS NOT NULL;
INSERT IGNORE INTO fact_pharmacy(dispensing_id,patient_key,date_key)
SELECT DISTINCT f.dispense_id,p.patient_key,dt.date_key
FROM stg_pharmacy_dispensing f JOIN stg_prescription rx ON rx.prescription_id=f.prescription_id
JOIN stg_visit v ON v.visit_id=rx.visit_id JOIN dim_patient p ON p.patient_id=v.patient_id
JOIN dim_date dt ON dt.full_date=DATE(f.dispensed_at)
WHERE f.dispense_id IS NOT NULL AND f.medicine_code=rx.medicine_code;
COMMIT;
SELECT 'fact_visit' table_name,COUNT(*) records FROM fact_visit
UNION ALL SELECT 'fact_billing',COUNT(*) FROM fact_billing
UNION ALL SELECT 'fact_payment',COUNT(*) FROM fact_payment
UNION ALL SELECT 'fact_lab',COUNT(*) FROM fact_lab
UNION ALL SELECT 'fact_pharmacy',COUNT(*) FROM fact_pharmacy;
