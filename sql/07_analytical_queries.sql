-- 12 analytics queries. Source staging fields must match the project brief.

USE healthcare_dwh;

CREATE OR REPLACE VIEW vw_m2_appointment AS
SELECT appointment_id,patient_id,department_id,doctor_id,appointment_datetime,status FROM (
 SELECT appointment_id,patient_id,department_id,doctor_id,appointment_datetime,status,ROW_NUMBER() OVER(PARTITION BY appointment_id ORDER BY appointment_datetime) rn
 FROM (SELECT DISTINCT appointment_id,patient_id,department_id,doctor_id,appointment_datetime,status FROM stg_appointment WHERE appointment_id IS NOT NULL) s
) t WHERE rn=1;

CREATE OR REPLACE VIEW vw_m2_visit AS
SELECT visit_id,appointment_id,patient_id,department_id,checkin_time,consultation_start,consultation_end,visit_status FROM (
 SELECT visit_id,appointment_id,patient_id,department_id,checkin_time,consultation_start,consultation_end,visit_status,ROW_NUMBER() OVER(PARTITION BY visit_id ORDER BY checkin_time) rn
 FROM (SELECT DISTINCT visit_id,appointment_id,patient_id,department_id,checkin_time,consultation_start,consultation_end,visit_status FROM stg_visit WHERE visit_id IS NOT NULL) s
) t WHERE rn=1;

CREATE OR REPLACE VIEW vw_m2_lab AS
SELECT lab_order_id,visit_id,test_code,ordered_at,result_ready_at,lab_status FROM (
 SELECT lab_order_id,visit_id,test_code,ordered_at,result_ready_at,lab_status,ROW_NUMBER() OVER(PARTITION BY lab_order_id ORDER BY ordered_at) rn
 FROM (SELECT DISTINCT lab_order_id,visit_id,test_code,ordered_at,result_ready_at,lab_status FROM stg_lab_order WHERE lab_order_id IS NOT NULL) s
) t WHERE rn=1;

CREATE OR REPLACE VIEW vw_m2_rx AS
SELECT prescription_id,visit_id,medicine_code,prescribed_quantity FROM (
 SELECT prescription_id,visit_id,medicine_code,prescribed_quantity,ROW_NUMBER() OVER(PARTITION BY prescription_id ORDER BY prescribed_quantity) rn
 FROM (SELECT DISTINCT prescription_id,visit_id,medicine_code,prescribed_quantity FROM stg_prescription WHERE prescription_id IS NOT NULL) s
) t WHERE rn=1;

CREATE OR REPLACE VIEW vw_m2_disp AS
SELECT dispense_id,prescription_id,medicine_code,dispensed_quantity FROM (
 SELECT dispense_id,prescription_id,medicine_code,dispensed_quantity,ROW_NUMBER() OVER(PARTITION BY dispense_id ORDER BY dispensed_quantity) rn
 FROM (SELECT DISTINCT dispense_id,prescription_id,medicine_code,dispensed_quantity FROM stg_pharmacy_dispensing WHERE dispense_id IS NOT NULL) s
) t WHERE rn=1;

CREATE OR REPLACE VIEW vw_m2_bill AS
SELECT bill_id,visit_id,bill_date,consultation_charge,lab_charge,pharmacy_charge,discount,net_amount FROM (
 SELECT bill_id,visit_id,bill_date,consultation_charge,lab_charge,pharmacy_charge,discount,net_amount,ROW_NUMBER() OVER(PARTITION BY bill_id ORDER BY bill_date) rn
 FROM (SELECT DISTINCT bill_id,visit_id,bill_date,consultation_charge,lab_charge,pharmacy_charge,discount,net_amount FROM stg_bill WHERE bill_id IS NOT NULL) s
) t WHERE rn=1;

CREATE OR REPLACE VIEW vw_m2_pay AS
SELECT payment_id,bill_id,payment_datetime,amount,payment_status FROM (
 SELECT payment_id,bill_id,payment_datetime,amount,payment_status,ROW_NUMBER() OVER(PARTITION BY payment_id ORDER BY payment_datetime) rn
 FROM (SELECT DISTINCT payment_id,bill_id,payment_datetime,amount,payment_status FROM stg_payment WHERE payment_id IS NOT NULL) s
) t WHERE rn=1;

CREATE OR REPLACE VIEW vw_m2_adm AS
SELECT admission_id,patient_id,visit_id,admitted_at,discharged_at FROM (
 SELECT admission_id,patient_id,visit_id,admitted_at,discharged_at,ROW_NUMBER() OVER(PARTITION BY admission_id ORDER BY admitted_at) rn
 FROM (SELECT DISTINCT admission_id,patient_id,visit_id,admitted_at,discharged_at FROM stg_admission WHERE admission_id IS NOT NULL) s
) t WHERE rn=1;

CREATE OR REPLACE VIEW vw_m2_patient AS
SELECT patient_id,canonical_patient_id FROM (
 SELECT patient_id,canonical_patient_id,ROW_NUMBER() OVER(PARTITION BY patient_id ORDER BY canonical_patient_id) rn
 FROM (SELECT DISTINCT patient_id,canonical_patient_id FROM stg_patient WHERE patient_id IS NOT NULL) s
) t WHERE rn=1;

CREATE OR REPLACE VIEW vw_m2_dept AS
SELECT department_id,department_name FROM (
 SELECT department_id,department_name,ROW_NUMBER() OVER(PARTITION BY department_id ORDER BY department_name) rn
 FROM (SELECT DISTINCT department_id,department_name FROM stg_department WHERE department_id IS NOT NULL) s
) t WHERE rn=1;

-- 01_daily_appointments
SELECT DATE(a.appointment_datetime) report_date,d.department_name,a.status,COUNT(*) appointments FROM vw_m2_appointment a LEFT JOIN vw_m2_dept d USING(department_id) GROUP BY 1,2,3;

-- 02_appointment_conversion
SELECT d.department_name,COUNT(*) appointments,COUNT(DISTINCT v.appointment_id) converted,ROUND(100*COUNT(DISTINCT v.appointment_id)/NULLIF(COUNT(*),0),2) conversion_pct FROM vw_m2_appointment a LEFT JOIN vw_m2_dept d USING(department_id) LEFT JOIN vw_m2_visit v USING(appointment_id) GROUP BY 1;

-- 03_waiting_time
SELECT DATE(v.checkin_time) report_date,d.department_name,ROUND(AVG(TIMESTAMPDIFF(MINUTE,v.checkin_time,v.consultation_start)),2) avg_wait_minutes FROM vw_m2_visit v LEFT JOIN vw_m2_dept d USING(department_id) WHERE v.consultation_start>=v.checkin_time GROUP BY 1,2;

-- 04_consultation_duration
SELECT d.department_name,ROUND(AVG(TIMESTAMPDIFF(MINUTE,v.consultation_start,v.consultation_end)),2) avg_minutes FROM vw_m2_visit v LEFT JOIN vw_m2_dept d USING(department_id) WHERE v.consultation_end>=v.consultation_start GROUP BY 1;

-- 05_lab_turnaround
SELECT l.test_code,d.department_name,ROUND(AVG(TIMESTAMPDIFF(HOUR,l.ordered_at,l.result_ready_at)),2) avg_hours FROM vw_m2_lab l LEFT JOIN vw_m2_visit v USING(visit_id) LEFT JOIN vw_m2_dept d USING(department_id) WHERE l.result_ready_at>=l.ordered_at GROUP BY 1,2;

-- 06_pending_labs
SELECT lab_order_id,visit_id,test_code,ordered_at,TIMESTAMPDIFF(HOUR,ordered_at,NOW()) pending_hours FROM vw_m2_lab WHERE result_ready_at IS NULL AND ordered_at<NOW()-INTERVAL 24 HOUR;

-- 07_pharmacy_reconciliation
SELECT r.prescription_id,r.medicine_code,r.prescribed_quantity,COALESCE(x.qty,0) dispensed_quantity,CASE WHEN x.qty IS NULL THEN 'NOT_DISPENSED' WHEN x.qty<r.prescribed_quantity THEN 'PARTIAL' WHEN x.qty>r.prescribed_quantity THEN 'EXCESS' ELSE 'MATCHED' END status FROM vw_m2_rx r LEFT JOIN (SELECT prescription_id,medicine_code,SUM(dispensed_quantity) qty FROM vw_m2_disp GROUP BY 1,2) x USING(prescription_id,medicine_code);

-- 08_daily_billing
SELECT DATE(b.bill_date) report_date,d.department_name,SUM(b.consultation_charge+b.lab_charge+b.pharmacy_charge) gross_amount,SUM(b.discount) discount,SUM(b.net_amount) net_amount FROM vw_m2_bill b LEFT JOIN vw_m2_visit v USING(visit_id) LEFT JOIN vw_m2_dept d USING(department_id) GROUP BY 1,2;

-- 09_bill_payment
SELECT b.bill_id,b.net_amount,COALESCE(p.paid,0) paid,b.net_amount-COALESCE(p.paid,0) balance,CASE WHEN COALESCE(p.paid,0)=0 THEN 'UNPAID' WHEN p.paid<b.net_amount THEN 'PARTIAL' WHEN p.paid=b.net_amount THEN 'FULLY_PAID' ELSE 'OVERPAID' END status FROM vw_m2_bill b LEFT JOIN (SELECT bill_id,SUM(amount) paid FROM vw_m2_pay WHERE UPPER(payment_status) IN ('SUCCESS','SUCCESSFUL','COMPLETED') GROUP BY bill_id) p USING(bill_id);

-- 10_inpatient
SELECT COUNT(*) admissions,ROUND(AVG(CASE WHEN discharged_at>=admitted_at THEN TIMESTAMPDIFF(HOUR,admitted_at,discharged_at)/24 END),2) avg_stay_days,SUM(discharged_at IS NULL) pending_discharge FROM vw_m2_adm;

-- 11_revisits
SELECT COALESCE(p.canonical_patient_id,v.patient_id) patient_key,COUNT(*) visits FROM vw_m2_visit v LEFT JOIN vw_m2_patient p USING(patient_id) GROUP BY 1 HAVING COUNT(*)>1;

-- 12_department_scorecard
SELECT d.department_name,COALESCE(a.appointments,0) appointments,COALESCE(v.visits,0) visits,COALESCE(l.labs,0) lab_orders,COALESCE(f.dispenses,0) dispenses,COALESCE(b.revenue,0) net_revenue FROM vw_m2_dept d LEFT JOIN (SELECT department_id,COUNT(*) appointments FROM vw_m2_appointment GROUP BY 1) a USING(department_id) LEFT JOIN (SELECT department_id,COUNT(*) visits FROM vw_m2_visit GROUP BY 1) v USING(department_id) LEFT JOIN (SELECT v.department_id,COUNT(*) labs FROM vw_m2_lab l JOIN vw_m2_visit v USING(visit_id) GROUP BY 1) l USING(department_id) LEFT JOIN (SELECT v.department_id,COUNT(*) dispenses FROM vw_m2_disp f JOIN vw_m2_rx r USING(prescription_id) JOIN vw_m2_visit v USING(visit_id) GROUP BY 1) f USING(department_id) LEFT JOIN (SELECT v.department_id,SUM(b.net_amount) revenue FROM vw_m2_bill b JOIN vw_m2_visit v USING(visit_id) GROUP BY 1) b USING(department_id);
