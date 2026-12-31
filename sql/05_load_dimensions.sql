-- Assumes existing warehouse tables created earlier. Verify staging columns first.
USE healthcare_dwh;
START TRANSACTION;
INSERT IGNORE INTO dim_patient
(patient_id,first_name,last_name,date_of_birth,gender,city,state,blood_group,insurance_provider,status)
SELECT patient_id,MIN(first_name),MIN(last_name),MIN(date_of_birth),MIN(gender),
       MIN(city),MIN(state),MIN(blood_group),MIN(insurance_provider),MIN(status)
FROM stg_patient WHERE patient_id IS NOT NULL GROUP BY patient_id
HAVING COUNT(DISTINCT CONCAT_WS('|',first_name,last_name,date_of_birth,gender,city,state,blood_group,insurance_provider,status))=1;
INSERT IGNORE INTO dim_department(department_id,department_name)
SELECT department_id,MIN(department_name) FROM stg_department
WHERE department_id IS NOT NULL GROUP BY department_id;
-- Doctor name and specialization were not supplied by the project brief.
INSERT IGNORE INTO dim_doctor(doctor_id)
SELECT DISTINCT doctor_id FROM stg_appointment WHERE doctor_id IS NOT NULL;
INSERT IGNORE INTO dim_date(date_key,full_date,day_number,month_number,month_name,quarter_number,year_number,day_name)
WITH RECURSIVE dates AS (
 SELECT DATE('2026-01-01') dt UNION ALL
 SELECT dt+INTERVAL 1 DAY FROM dates WHERE dt<DATE('2026-12-31')
)
SELECT YEAR(dt)*10000+MONTH(dt)*100+DAY(dt),dt,DAY(dt),MONTH(dt),MONTHNAME(dt),QUARTER(dt),YEAR(dt),DAYNAME(dt) FROM dates;
COMMIT;
SELECT 'dim_patient' table_name,COUNT(*) records FROM dim_patient
UNION ALL SELECT 'dim_department',COUNT(*) FROM dim_department
UNION ALL SELECT 'dim_doctor',COUNT(*) FROM dim_doctor
UNION ALL SELECT 'dim_date',COUNT(*) FROM dim_date;
