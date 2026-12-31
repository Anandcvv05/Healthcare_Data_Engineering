USE healthcare_dwh;

-- ============================================
-- 1. WAREHOUSE RECORD COUNTS
-- ============================================

SELECT 'patient' AS table_name, COUNT(*) AS total_records
FROM patient

UNION ALL
SELECT 'department', COUNT(*) FROM department

UNION ALL
SELECT 'doctor', COUNT(*) FROM doctor

UNION ALL
SELECT 'appointment', COUNT(*) FROM appointment

UNION ALL
SELECT 'visit', COUNT(*) FROM visit

UNION ALL
SELECT 'lab_order', COUNT(*) FROM lab_order

UNION ALL
SELECT 'prescription', COUNT(*) FROM prescription

UNION ALL
SELECT 'pharmacy_dispensing', COUNT(*) FROM pharmacy_dispensing

UNION ALL
SELECT 'admission', COUNT(*) FROM admission

UNION ALL
SELECT 'bill', COUNT(*) FROM bill

UNION ALL
SELECT 'payment', COUNT(*) FROM payment;


-- ============================================
-- 2. FOREIGN KEY RELATIONSHIP VALIDATION
-- ============================================

SELECT
    'Appointment -> Patient' AS relationship,
    COUNT(*) AS invalid_records
FROM appointment a
LEFT JOIN patient p
    ON a.patient_key = p.patient_key
WHERE p.patient_key IS NULL

UNION ALL

SELECT
    'Appointment -> Department',
    COUNT(*)
FROM appointment a
LEFT JOIN department d
    ON a.department_key = d.department_key
WHERE d.department_key IS NULL

UNION ALL

SELECT
    'Appointment -> Doctor',
    COUNT(*)
FROM appointment a
LEFT JOIN doctor d
    ON a.doctor_key = d.doctor_key
WHERE a.doctor_key IS NOT NULL
  AND d.doctor_key IS NULL

UNION ALL

SELECT
    'Visit -> Patient',
    COUNT(*)
FROM visit v
LEFT JOIN patient p
    ON v.patient_key = p.patient_key
WHERE p.patient_key IS NULL

UNION ALL

SELECT
    'Visit -> Department',
    COUNT(*)
FROM visit v
LEFT JOIN department d
    ON v.department_key = d.department_key
WHERE d.department_key IS NULL

UNION ALL

SELECT
    'Visit -> Appointment',
    COUNT(*)
FROM visit v
LEFT JOIN appointment a
    ON v.appointment_key = a.appointment_key
WHERE v.appointment_key IS NOT NULL
  AND a.appointment_key IS NULL

UNION ALL

SELECT
    'Lab Order -> Visit',
    COUNT(*)
FROM lab_order l
LEFT JOIN visit v
    ON l.visit_key = v.visit_key
WHERE v.visit_key IS NULL

UNION ALL

SELECT
    'Prescription -> Visit',
    COUNT(*)
FROM prescription p
LEFT JOIN visit v
    ON p.visit_key = v.visit_key
WHERE v.visit_key IS NULL

UNION ALL

SELECT
    'Pharmacy -> Prescription',
    COUNT(*)
FROM pharmacy_dispensing pd
LEFT JOIN prescription p
    ON pd.prescription_key = p.prescription_key
WHERE p.prescription_key IS NULL

UNION ALL

SELECT
    'Admission -> Patient',
    COUNT(*)
FROM admission a
LEFT JOIN patient p
    ON a.patient_key = p.patient_key
WHERE p.patient_key IS NULL

UNION ALL

SELECT
    'Admission -> Visit',
    COUNT(*)
FROM admission a
LEFT JOIN visit v
    ON a.visit_key = v.visit_key
WHERE a.visit_key IS NOT NULL
  AND v.visit_key IS NULL

UNION ALL

SELECT
    'Bill -> Visit',
    COUNT(*)
FROM bill b
LEFT JOIN visit v
    ON b.visit_key = v.visit_key
WHERE v.visit_key IS NULL

UNION ALL

SELECT
    'Payment -> Bill',
    COUNT(*)
FROM payment p
LEFT JOIN bill b
    ON p.bill_key = b.bill_key
WHERE b.bill_key IS NULL;


-- ============================================
-- 3. DUPLICATE BUSINESS KEY VALIDATION
-- ============================================

SELECT 'Patient' AS table_name,
       COUNT(*) - COUNT(DISTINCT patient_id) AS duplicate_count
FROM patient

UNION ALL

SELECT 'Department',
       COUNT(*) - COUNT(DISTINCT department_id)
FROM department

UNION ALL

SELECT 'Doctor',
       COUNT(*) - COUNT(DISTINCT doctor_id)
FROM doctor

UNION ALL

SELECT 'Appointment',
       COUNT(*) - COUNT(DISTINCT appointment_id)
FROM appointment

UNION ALL

SELECT 'Visit',
       COUNT(*) - COUNT(DISTINCT visit_id)
FROM visit

UNION ALL

SELECT 'Lab Order',
       COUNT(*) - COUNT(DISTINCT lab_order_id)
FROM lab_order

UNION ALL

SELECT 'Prescription',
       COUNT(*) - COUNT(DISTINCT prescription_id)
FROM prescription

UNION ALL

SELECT 'Pharmacy Dispensing',
       COUNT(*) - COUNT(DISTINCT dispense_id)
FROM pharmacy_dispensing

UNION ALL

SELECT 'Admission',
       COUNT(*) - COUNT(DISTINCT admission_id)
FROM admission

UNION ALL

SELECT 'Bill',
       COUNT(*) - COUNT(DISTINCT bill_id)
FROM bill

UNION ALL

SELECT 'Payment',
       COUNT(*) - COUNT(DISTINCT payment_id)
FROM payment;


-- ============================================
-- 4. INVALID PRESCRIPTION QUANTITIES
-- ============================================

SELECT *
FROM prescription
WHERE prescribed_quantity < 0;


-- ============================================
-- 5. INVALID DISPENSING QUANTITIES
-- ============================================

SELECT *
FROM pharmacy_dispensing
WHERE dispensed_quantity < 0;


-- ============================================
-- 6. NEGATIVE PAYMENT AMOUNTS
-- ============================================

SELECT *
FROM payment
WHERE amount < 0;


-- ============================================
-- 7. INVALID CONSULTATION TIMESTAMPS
-- ============================================

SELECT
    visit_id,
    consultation_start,
    consultation_end
FROM visit
WHERE consultation_end < consultation_start;


-- ============================================
-- 8. INVALID ADMISSION TIMESTAMPS
-- ============================================

SELECT
    admission_id,
    admitted_at,
    discharged_at
FROM admission
WHERE discharged_at < admitted_at;


-- ============================================
-- 9. PRESCRIPTION AND DISPENSING MISMATCH
-- ============================================

SELECT
    p.prescription_id,
    p.medicine_code AS prescribed_medicine,
    pd.medicine_code AS dispensed_medicine,
    p.prescribed_quantity,
    pd.dispensed_quantity,

    CASE
        WHEN pd.dispense_id IS NULL
            THEN 'NOT DISPENSED'

        WHEN p.medicine_code <> pd.medicine_code
            THEN 'MEDICINE MISMATCH'

        WHEN pd.dispensed_quantity < p.prescribed_quantity
            THEN 'PARTIAL'

        WHEN pd.dispensed_quantity > p.prescribed_quantity
            THEN 'EXCESS'

        ELSE 'MATCHED'
    END AS validation_status

FROM prescription p

LEFT JOIN pharmacy_dispensing pd
    ON p.prescription_key = pd.prescription_key;


-- ============================================
-- 10. BILL AND PAYMENT SUMMARY
-- ============================================

SELECT
    b.bill_id,
    b.net_amount,

    COALESCE(
        SUM(
            CASE
                WHEN UPPER(p.payment_status)
                    IN ('SUCCESS', 'SUCCESSFUL', 'COMPLETED')
                THEN p.amount
                ELSE 0
            END
        ),
        0
    ) AS total_successful_payment,

    b.net_amount -
    COALESCE(
        SUM(
            CASE
                WHEN UPPER(p.payment_status)
                    IN ('SUCCESS', 'SUCCESSFUL', 'COMPLETED')
                THEN p.amount
                ELSE 0
            END
        ),
        0
    ) AS outstanding_balance

FROM bill b

LEFT JOIN payment p
    ON b.bill_key = p.bill_key

GROUP BY
    b.bill_id,
    b.net_amount;


-- ============================================
-- 11. STAGING RECORD COUNTS
-- ============================================

SELECT 'stg_patient' AS table_name, COUNT(*) AS records
FROM stg_patient

UNION ALL
SELECT 'stg_department', COUNT(*) FROM stg_department

UNION ALL
SELECT 'stg_doctor', COUNT(*) FROM stg_doctor

UNION ALL
SELECT 'stg_appointment', COUNT(*) FROM stg_appointment

UNION ALL
SELECT 'stg_visit', COUNT(*) FROM stg_visit

UNION ALL
SELECT 'stg_lab_order', COUNT(*) FROM stg_lab_order

UNION ALL
SELECT 'stg_prescription', COUNT(*) FROM stg_prescription

UNION ALL
SELECT 'stg_pharmacy_dispensing', COUNT(*) FROM stg_pharmacy_dispensing

UNION ALL
SELECT 'stg_admission', COUNT(*) FROM stg_admission

UNION ALL
SELECT 'stg_bill', COUNT(*) FROM stg_bill

UNION ALL
SELECT 'stg_payment', COUNT(*) FROM stg_payment;


-- ============================================
-- 12. INTEGRATION EXCEPTION SUMMARY
-- ============================================

SELECT
    source_name,
    exception_type,
    COUNT(*) AS exception_count
FROM integration_exceptions
GROUP BY
    source_name,
    exception_type
ORDER BY exception_count DESC;


-- ============================================
-- 13. ETL RUN HISTORY
-- ============================================

SELECT *
FROM etl_run_control
ORDER BY run_id DESC;