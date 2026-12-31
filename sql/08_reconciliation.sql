-- Run after 07 creates integration views. Raw counts include repeated loads.
USE healthcare_dwh;
SELECT 'patient' entity,(SELECT COUNT(*) FROM stg_patient) raw_rows,(SELECT COUNT(*) FROM vw_m2_patient) unique_ids,(SELECT COUNT(*) FROM dim_patient) target_rows
UNION ALL SELECT 'department',(SELECT COUNT(*) FROM stg_department),(SELECT COUNT(*) FROM vw_m2_dept),(SELECT COUNT(*) FROM dim_department)
UNION ALL SELECT 'doctor',(SELECT COUNT(doctor_id) FROM stg_appointment),(SELECT COUNT(DISTINCT doctor_id) FROM stg_appointment),(SELECT COUNT(*) FROM dim_doctor)
UNION ALL SELECT 'visit',(SELECT COUNT(*) FROM stg_visit),(SELECT COUNT(*) FROM vw_m2_visit),(SELECT COUNT(*) FROM fact_visit)
UNION ALL SELECT 'bill',(SELECT COUNT(*) FROM stg_bill),(SELECT COUNT(*) FROM vw_m2_bill),(SELECT COUNT(*) FROM fact_billing)
UNION ALL SELECT 'payment',(SELECT COUNT(*) FROM stg_payment),(SELECT COUNT(*) FROM vw_m2_pay),(SELECT COUNT(*) FROM fact_payment)
UNION ALL SELECT 'lab',(SELECT COUNT(*) FROM stg_lab_order),(SELECT COUNT(*) FROM vw_m2_lab),(SELECT COUNT(*) FROM fact_lab)
UNION ALL SELECT 'pharmacy',(SELECT COUNT(*) FROM stg_pharmacy_dispensing),(SELECT COUNT(*) FROM vw_m2_disp),(SELECT COUNT(*) FROM fact_pharmacy);
SELECT 'appointment_without_visit' issue,COUNT(*) records FROM vw_m2_appointment a LEFT JOIN vw_m2_visit v USING(appointment_id) WHERE v.visit_id IS NULL
UNION ALL SELECT 'visit_without_appointment',COUNT(*) FROM vw_m2_visit v LEFT JOIN vw_m2_appointment a USING(appointment_id) WHERE a.appointment_id IS NULL
UNION ALL SELECT 'lab_without_visit',COUNT(*) FROM vw_m2_lab l LEFT JOIN vw_m2_visit v USING(visit_id) WHERE v.visit_id IS NULL
UNION ALL SELECT 'prescription_without_dispensing',COUNT(*) FROM vw_m2_rx r LEFT JOIN vw_m2_disp f USING(prescription_id,medicine_code) WHERE f.dispense_id IS NULL
UNION ALL SELECT 'dispensing_without_matching_prescription',COUNT(*) FROM vw_m2_disp f LEFT JOIN vw_m2_rx r USING(prescription_id,medicine_code) WHERE r.prescription_id IS NULL
UNION ALL SELECT 'orphan_payment',COUNT(*) FROM vw_m2_pay p LEFT JOIN vw_m2_bill b USING(bill_id) WHERE b.bill_id IS NULL
UNION ALL SELECT 'invalid_consultation_time',COUNT(*) FROM vw_m2_visit WHERE consultation_end<consultation_start
UNION ALL SELECT 'invalid_admission_time',COUNT(*) FROM vw_m2_adm WHERE discharged_at<admitted_at;

-- Conflicting versions of the same business ID; must be reviewed before publication.
SELECT 'appointment' entity,COUNT(*) conflicting_keys FROM (SELECT appointment_id FROM stg_appointment WHERE appointment_id IS NOT NULL GROUP BY appointment_id HAVING COUNT(DISTINCT CONCAT_WS('|',COALESCE(CAST(`appointment_id` AS CHAR),'[NULL]'),COALESCE(CAST(`patient_id` AS CHAR),'[NULL]'),COALESCE(CAST(`department_id` AS CHAR),'[NULL]'),COALESCE(CAST(`doctor_id` AS CHAR),'[NULL]'),COALESCE(CAST(`appointment_datetime` AS CHAR),'[NULL]'),COALESCE(CAST(`status` AS CHAR),'[NULL]')))>1) x
UNION ALL
SELECT 'visit' entity,COUNT(*) conflicting_keys FROM (SELECT visit_id FROM stg_visit WHERE visit_id IS NOT NULL GROUP BY visit_id HAVING COUNT(DISTINCT CONCAT_WS('|',COALESCE(CAST(`visit_id` AS CHAR),'[NULL]'),COALESCE(CAST(`appointment_id` AS CHAR),'[NULL]'),COALESCE(CAST(`patient_id` AS CHAR),'[NULL]'),COALESCE(CAST(`department_id` AS CHAR),'[NULL]'),COALESCE(CAST(`checkin_time` AS CHAR),'[NULL]'),COALESCE(CAST(`consultation_start` AS CHAR),'[NULL]'),COALESCE(CAST(`consultation_end` AS CHAR),'[NULL]'),COALESCE(CAST(`visit_status` AS CHAR),'[NULL]')))>1) x
UNION ALL
SELECT 'lab' entity,COUNT(*) conflicting_keys FROM (SELECT lab_order_id FROM stg_lab_order WHERE lab_order_id IS NOT NULL GROUP BY lab_order_id HAVING COUNT(DISTINCT CONCAT_WS('|',COALESCE(CAST(`lab_order_id` AS CHAR),'[NULL]'),COALESCE(CAST(`visit_id` AS CHAR),'[NULL]'),COALESCE(CAST(`test_code` AS CHAR),'[NULL]'),COALESCE(CAST(`ordered_at` AS CHAR),'[NULL]'),COALESCE(CAST(`result_ready_at` AS CHAR),'[NULL]'),COALESCE(CAST(`lab_status` AS CHAR),'[NULL]')))>1) x
UNION ALL
SELECT 'rx' entity,COUNT(*) conflicting_keys FROM (SELECT prescription_id FROM stg_prescription WHERE prescription_id IS NOT NULL GROUP BY prescription_id HAVING COUNT(DISTINCT CONCAT_WS('|',COALESCE(CAST(`prescription_id` AS CHAR),'[NULL]'),COALESCE(CAST(`visit_id` AS CHAR),'[NULL]'),COALESCE(CAST(`medicine_code` AS CHAR),'[NULL]'),COALESCE(CAST(`prescribed_quantity` AS CHAR),'[NULL]')))>1) x
UNION ALL
SELECT 'disp' entity,COUNT(*) conflicting_keys FROM (SELECT dispense_id FROM stg_pharmacy_dispensing WHERE dispense_id IS NOT NULL GROUP BY dispense_id HAVING COUNT(DISTINCT CONCAT_WS('|',COALESCE(CAST(`dispense_id` AS CHAR),'[NULL]'),COALESCE(CAST(`prescription_id` AS CHAR),'[NULL]'),COALESCE(CAST(`medicine_code` AS CHAR),'[NULL]'),COALESCE(CAST(`dispensed_quantity` AS CHAR),'[NULL]')))>1) x
UNION ALL
SELECT 'bill' entity,COUNT(*) conflicting_keys FROM (SELECT bill_id FROM stg_bill WHERE bill_id IS NOT NULL GROUP BY bill_id HAVING COUNT(DISTINCT CONCAT_WS('|',COALESCE(CAST(`bill_id` AS CHAR),'[NULL]'),COALESCE(CAST(`visit_id` AS CHAR),'[NULL]'),COALESCE(CAST(`bill_date` AS CHAR),'[NULL]'),COALESCE(CAST(`consultation_charge` AS CHAR),'[NULL]'),COALESCE(CAST(`lab_charge` AS CHAR),'[NULL]'),COALESCE(CAST(`pharmacy_charge` AS CHAR),'[NULL]'),COALESCE(CAST(`discount` AS CHAR),'[NULL]'),COALESCE(CAST(`net_amount` AS CHAR),'[NULL]')))>1) x
UNION ALL
SELECT 'pay' entity,COUNT(*) conflicting_keys FROM (SELECT payment_id FROM stg_payment WHERE payment_id IS NOT NULL GROUP BY payment_id HAVING COUNT(DISTINCT CONCAT_WS('|',COALESCE(CAST(`payment_id` AS CHAR),'[NULL]'),COALESCE(CAST(`bill_id` AS CHAR),'[NULL]'),COALESCE(CAST(`payment_datetime` AS CHAR),'[NULL]'),COALESCE(CAST(`amount` AS CHAR),'[NULL]'),COALESCE(CAST(`payment_status` AS CHAR),'[NULL]')))>1) x
UNION ALL
SELECT 'adm' entity,COUNT(*) conflicting_keys FROM (SELECT admission_id FROM stg_admission WHERE admission_id IS NOT NULL GROUP BY admission_id HAVING COUNT(DISTINCT CONCAT_WS('|',COALESCE(CAST(`admission_id` AS CHAR),'[NULL]'),COALESCE(CAST(`patient_id` AS CHAR),'[NULL]'),COALESCE(CAST(`visit_id` AS CHAR),'[NULL]'),COALESCE(CAST(`admitted_at` AS CHAR),'[NULL]'),COALESCE(CAST(`discharged_at` AS CHAR),'[NULL]')))>1) x
UNION ALL
SELECT 'patient' entity,COUNT(*) conflicting_keys FROM (SELECT patient_id FROM stg_patient WHERE patient_id IS NOT NULL GROUP BY patient_id HAVING COUNT(DISTINCT CONCAT_WS('|',COALESCE(CAST(`patient_id` AS CHAR),'[NULL]'),COALESCE(CAST(`canonical_patient_id` AS CHAR),'[NULL]')))>1) x
UNION ALL
SELECT 'dept' entity,COUNT(*) conflicting_keys FROM (SELECT department_id FROM stg_department WHERE department_id IS NOT NULL GROUP BY department_id HAVING COUNT(DISTINCT CONCAT_WS('|',COALESCE(CAST(`department_id` AS CHAR),'[NULL]'),COALESCE(CAST(`department_name` AS CHAR),'[NULL]')))>1) x;
