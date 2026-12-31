"""
Mission A: Synthetic Healthcare Dataset Generator
Generates 10 interconnected raw healthcare CSV datasets with realistic
data quality anomalies for Member 1 (Data Ingestion & Data Quality Engineer).

Datasets generated in data/raw/:
  1. department_master.csv
  2. patient_master.csv
  3. appointments.csv
  4. visits.csv
  5. lab_orders.csv
  6. prescriptions.csv
  7. pharmacy_dispensing.csv
  8. bills.csv
  9. payments.csv
  10. admissions_discharge.csv
"""

from __future__ import annotations

import os
import random
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

SEED = 42
random.seed(SEED)
np.random.seed(SEED)

BASE_DIR = Path(__file__).resolve().parent.parent
RAW_DIR = BASE_DIR / "data" / "raw"

FIRST_NAMES = [
    "Aarav", "Priya", "Rohan", "Ananya", "Vikram", "Neha", "Kabir", "Ishita",
    "Arjun", "Meera", "Siddharth", "Kavya", "Aditya", "Pooja", "Rahul", "Divya",
    "Karan", "Sneha", "Nikhil", "Riya", "Varun", "Tanvi", "Harsh", "Shreya",
    "Suresh", "Lakshmi", "Manish", "Nandini", "Deepak", "Swati",
]
LAST_NAMES = [
    "Sharma", "Verma", "Patel", "Reddy", "Nair", "Iyer", "Gupta", "Mehta",
    "Singh", "Kulkarni", "Joshi", "Rao", "Das", "Kapoor", "Malhotra", "Choudhary",
    "Bose", "Menon", "Mishra", "Desai",
]
CITIES = [
    ("Mumbai", "Maharashtra"),
    ("Bengaluru", "Karnataka"),
    ("Delhi", "Delhi"),
    ("Hyderabad", "Telangana"),
    ("Chennai", "Tamil Nadu"),
    ("Pune", "Maharashtra"),
    ("Kolkata", "West Bengal"),
    ("Ahmedabad", "Gujarat"),
]
BLOOD_GROUPS = ["A+", "A-", "B+", "B-", "O+", "O-", "AB+", "AB-"]
INSURANCE_PROVIDERS = ["StarHealth", "HDFC Ergo", "ICICI Lombard", "CareHealth", "Self-Pay"]
GENDERS = ["Male", "Female", "Other"]

DIAGNOSES = [
    ("Hypertension", "I10"),
    ("Type 2 Diabetes", "E11"),
    ("Acute Bronchitis", "J20"),
    ("Coronary Artery Disease", "I25"),
    ("Migraine", "G43"),
    ("Osteoarthritis", "M19"),
    ("Gastroenteritis", "A09"),
    ("Asthma", "J45"),
    ("Fracture of Radius", "S52"),
    ("UTI", "N39"),
]
LAB_TESTS = [
    ("CBC", "Hematology"),
    ("Lipid Panel", "Biochemistry"),
    ("HbA1c", "Biochemistry"),
    ("Thyroid Profile", "Endocrinology"),
    ("Chest X-Ray", "Radiology"),
    ("ECG", "Cardiology"),
    ("Liver Function Test", "Biochemistry"),
    ("Urinalysis", "Pathology"),
]
MEDICATIONS = [
    ("Amlodipine 5mg", "Tablet"),
    ("Metformin 500mg", "Tablet"),
    ("Azithromycin 500mg", "Tablet"),
    ("Atorvastatin 10mg", "Tablet"),
    ("Pantoprazole 40mg", "Capsule"),
    ("Paracetamol 650mg", "Tablet"),
    ("Salbutamol Inhaler", "Inhaler"),
    ("Sumatriptan 50mg", "Tablet"),
    ("Ibuprofen 400mg", "Tablet"),
    ("Cefixime 200mg", "Tablet"),
]
VISIT_TYPES = ["Outpatient", "Emergency", "Follow-Up", "Teleconsult"]
APPT_STATUSES = ["Scheduled", "Completed", "Cancelled", "No-Show"]
LAB_STATUSES = ["Ordered", "In-Progress", "Completed", "Cancelled"]
RX_STATUSES = ["Active", "Dispensed", "Cancelled", "Expired"]
DISPENSE_STATUSES = ["Dispensed", "Partial", "Cancelled"]
BILL_STATUSES = ["Pending", "Paid", "Partially Paid", "Cancelled"]
PAYMENT_METHODS = ["Card", "UPI", "Cash", "Insurance", "NetBanking"]
PAYMENT_STATUSES = ["Completed", "Pending", "Failed", "Refunded"]
ADMISSION_TYPES = ["Emergency", "Elective", "Transfer"]
ADMISSION_STATUSES = ["Admitted", "Discharged", "Transferred", "Cancelled"]


def rand_date(start_year: int = 2024, end_year: int = 2025) -> datetime:
    start = datetime(start_year, 1, 1)
    end = datetime(end_year, 12, 15)
    delta = (end - start).days
    return start + timedelta(days=random.randint(0, delta))


def rand_datetime(start_dt: datetime, max_days: int = 5) -> datetime:
    return start_dt + timedelta(
        days=random.randint(0, max_days),
        hours=random.randint(8, 20),
        minutes=random.choice([0, 15, 30, 45]),
    )


def format_date_messy(dt: datetime, allow_messy: bool = True) -> str:
    if not allow_messy:
        return dt.strftime("%Y-%m-%d")
    r = random.random()
    if r < 0.72:
        return dt.strftime("%Y-%m-%d")
    elif r < 0.84:
        return dt.strftime("%d/%m/%Y")
    elif r < 0.93:
        return dt.strftime("%Y/%m/%d")
    else:
        return dt.strftime("%d-%b-%Y")


def format_ts_messy(dt: datetime, allow_messy: bool = True) -> str:
    if not allow_messy:
        return dt.strftime("%Y-%m-%d %H:%M:%S")
    r = random.random()
    if r < 0.72:
        return dt.strftime("%Y-%m-%d %H:%M:%S")
    elif r < 0.83:
        return dt.strftime("%Y-%m-%dT%H:%M:%S")
    elif r < 0.92:
        return dt.strftime("%d/%m/%Y %H:%M")
    else:
        return dt.strftime("%Y/%m/%d %H:%M:%S")


def phone_number(messy: bool = False) -> str:
    digits = f"{random.randint(6, 9)}{''.join(str(random.randint(0, 9)) for _ in range(9))}"
    if messy:
        return f"+91-{digits[:5]} {digits[5:]}"
    return digits


def generate_departments() -> pd.DataFrame:
    rows = [
        ("DEPT-001", "Cardiology", "Block A", "Dr. Rajesh Nair", 45, "Active", "2020-01-15"),
        ("DEPT-002", "General Medicine", "Block B", "Dr. Sunita Rao", 60, "Active", "2019-06-01"),
        ("DEPT-003", "Orthopedics", "Block C", "Dr. Vikram Joshi", 35, "Active", "2020-09-10"),
        ("DEPT-004", "Neurology", "Block A", "Dr. Anjali Menon", 25, "Active", "2021-03-20"),
        ("DEPT-005", "Pediatrics", "Block D", "Dr. Kavita Verma", 40, "Active", "2019-11-05"),
        ("DEPT-006", "Emergency", "Block E", "Dr. Sameer Kulkarni", 30, "Active", "2018-04-01"),
        ("DEPT-007", "Pathology & Labs", "Block B", "Dr. Meena Iyer", 0, "Active", "2019-01-10"),
        ("DEPT-008", "Pharmacy", "Block F", "Dr. Arjun Desai", 0, "Active", "2019-02-14"),
        ("DEPT-009", "Pulmonology", "Block C", "Dr. Neha Gupta", 20, "Active", "2022-07-01"),
        ("DEPT-010", "Gastroenterology", "Block B", "Dr. Rohan Kapoor", 22, "Active", "2021-10-12"),
    ]
    # Dirty raw column names (mixed casing/spaces) & 1 duplicate + 1 invalid row
    df = pd.DataFrame(
        rows,
        columns=[
            "Department ID", "Dept Name", "Building Block",
            "Head of Dept", "Bed Capacity", "Status ", "Created Date",
        ],
    )
    # Add whitespace / casing noise on 1 row
    df.loc[1, "Status "] = " active "
    df.loc[2, "Created Date"] = "10/09/2020"
    # Add exact duplicate row
    df = pd.concat([df, df.iloc[[0]]], ignore_index=True)
    # Add invalid department row (bad ID and status)
    bad_row = pd.DataFrame([{
        "Department ID": "BAD-D99",
        "Dept Name": "Unknown Unit",
        "Building Block": "Block Z",
        "Head of Dept": None,
        "Bed Capacity": -5,
        "Status ": "CLOSED_FOREVER",
        "Created Date": "2024-99-99",
    }])
    df = pd.concat([df, bad_row], ignore_index=True)
    return df


def generate_patients(n_base: int = 180) -> tuple[pd.DataFrame, list[str]]:
    records = []
    valid_ids = []
    for i in range(1, n_base + 1):
        pid = f"PAT-{i:04d}"
        valid_ids.append(pid)
        fn = random.choice(FIRST_NAMES)
        ln = random.choice(LAST_NAMES)
        dob_dt = datetime(random.randint(1955, 2015), random.randint(1, 12), random.randint(1, 28))
        city, state = random.choice(CITIES)
        reg_dt = rand_date(2023, 2025)
        nat_id = f"AAD{100000000 + i * 7919 % 899999999}"
        email = f"{fn.lower()}.{ln.lower()}{i}@example.com"
        phone = phone_number(messy=(random.random() < 0.15))

        records.append({
            "Patient ID": pid,
            "First Name ": fn if random.random() > 0.08 else f" {fn} ",
            "Last Name": ln,
            "Date of Birth": format_date_messy(dob_dt),
            "Gender": random.choice(GENDERS) if random.random() > 0.05 else random.choice(["male", "female", "M", "F"]),
            "Phone Number": phone,
            "Email Address": email.upper() if random.random() < 0.08 else email,
            "National ID": nat_id,
            "City": city,
            "State": state,
            "Blood Group": random.choice(BLOOD_GROUPS),
            "Insurance Provider": random.choice(INSURANCE_PROVIDERS),
            "Status": "Active" if random.random() > 0.06 else random.choice(["active", "Inactive"]),
            "Registered Date": format_date_messy(reg_dt),
        })

    # Inject duplicate patient identities (different Patient ID, matching identity fields)
    # Rule 1: exact name + dob + phone
    for k, src_idx in enumerate([0, 3, 7, 12, 18, 25, 33, 40], start=1):
        base = records[src_idx].copy()
        new_pid = f"PAT-{n_base + k:04d}"
        base["Patient ID"] = new_pid
        base["Registered Date"] = "2025-05-12"
        base["Insurance Provider"] = random.choice(INSURANCE_PROVIDERS)
        records.append(base)
        valid_ids.append(new_pid)

    # Rule 2: email + dob (case/whitespace variation on name)
    for k, src_idx in enumerate([2, 10, 15, 22, 30, 44], start=9):
        base = records[src_idx].copy()
        new_pid = f"PAT-{n_base + k:04d}"
        base["Patient ID"] = new_pid
        base["First Name "] = base["First Name "].strip().upper()
        base["Phone Number"] = phone_number(messy=False)
        base["Registered Date"] = "2025-06-18"
        records.append(base)
        valid_ids.append(new_pid)

    # Rule 3: phone + national_id (minor variation in email)
    for k, src_idx in enumerate([5, 14, 28, 36], start=15):
        base = records[src_idx].copy()
        new_pid = f"PAT-{n_base + k:04d}"
        base["Patient ID"] = new_pid
        base["Email Address"] = f"alt_{base['Email Address'].strip().lower()}"
        base["Registered Date"] = "2025-07-21"
        records.append(base)
        valid_ids.append(new_pid)

    # Exact duplicate rows (same Patient ID)
    records.append(records[1].copy())
    records.append(records[9].copy())
    records.append(records[20].copy())

    # Invalid/unrecoverable patient records (for quarantine)
    records.append({
        "Patient ID": "BAD-PAT-X",
        "First Name ": "Ghost",
        "Last Name": "Patient",
        "Date of Birth": "1990-04-12",
        "Gender": "Male",
        "Phone Number": "9876543210",
        "Email Address": "ghost@example.com",
        "National ID": "AAD999999999",
        "City": "Delhi",
        "State": "Delhi",
        "Blood Group": "O+",
        "Insurance Provider": "Self-Pay",
        "Status": "Active",
        "Registered Date": "2025-01-10",
    })
    records.append({
        "Patient ID": "PAT-9991",
        "First Name ": None,
        "Last Name": "MissingName",
        "Date of Birth": "1985-13-45",  # invalid date
        "Gender": "Female",
        "Phone Number": "9123456789",
        "Email Address": "bad.dob@example.com",
        "National ID": "AAD888888881",
        "City": "Pune",
        "State": "Maharashtra",
        "Blood Group": "A+",
        "Insurance Provider": "Self-Pay",
        "Status": "INVALID_STATE",
        "Registered Date": "2025-02-14",
    })
    records.append({
        "Patient ID": None,
        "First Name ": "NoID",
        "Last Name": "User",
        "Date of Birth": "1992-08-20",
        "Gender": "Other",
        "Phone Number": "9000011111",
        "Email Address": "noid@example.com",
        "National ID": "AAD777777771",
        "City": "Mumbai",
        "State": "Maharashtra",
        "Blood Group": "B+",
        "Insurance Provider": "CareHealth",
        "Status": "Active",
        "Registered Date": "2025-03-01",
    })
    records.append({
        "Patient ID": "PAT-9992",
        "First Name ": "Bad",
        "Last Name": "Status",
        "Date of Birth": "1988-05-19",
        "Gender": "Male",
        "Phone Number": "9012345678",
        "Email Address": "badstatus@example.com",
        "National ID": "AAD666666661",
        "City": "Chennai",
        "State": "Tamil Nadu",
        "Blood Group": "AB-",
        "Insurance Provider": "HDFC Ergo",
        "Status": "UNKNOWN_STATUS",
        "Registered Date": "2025-03-11",
    })

    # Add a few nullable non-critical values on valid rows
    for idx in [4, 16, 29, 45, 63]:
        records[idx]["Email Address"] = None
    for idx in [8, 21, 52]:
        records[idx]["Blood Group"] = None

    df = pd.DataFrame(records)
    return df, valid_ids


def generate_appointments(patient_ids: list[str], dept_ids: list[str], n: int = 320):
    records = []
    appt_info = []
    for i in range(1, n + 1):
        aid = f"APT-{i:05d}"
        pid = random.choice(patient_ids)
        did = random.choice(dept_ids[:6] + dept_ids[8:])
        appt_dt = rand_datetime(rand_date(2024, 2025), max_days=0)
        status = random.choices(APPT_STATUSES, weights=[0.22, 0.58, 0.12, 0.08])[0]
        if random.random() < 0.07:
            status = status.lower()
        doc_id = f"DOC-{random.randint(101, 130)}"
        reason = random.choice([d[0] for d in DIAGNOSES] + ["Routine Checkup", "Follow-Up Review"])
        records.append({
            "Appointment ID": aid,
            "Patient_ID": pid,
            "Department ID": did,
            "Doctor ID": doc_id,
            "Appt DateTime": format_ts_messy(appt_dt),
            "Appointment Type": random.choice(VISIT_TYPES),
            "Status": status,
            "Reason for Visit": reason,
        })
        appt_info.append((aid, pid, did, doc_id, appt_dt, status))

    # Exact duplicates
    records.extend([records[0].copy(), records[5].copy(), records[12].copy()])

    # Quarantine cases: orphan FK, invalid ID, invalid status, invalid date
    records.append({
        "Appointment ID": "APT-99901",
        "Patient_ID": "PAT-8888",  # non-existent patient
        "Department ID": "DEPT-001",
        "Doctor ID": "DOC-101",
        "Appt DateTime": "2025-04-10 10:00:00",
        "Appointment Type": "Outpatient",
        "Status": "Scheduled",
        "Reason for Visit": "Checkup",
    })
    records.append({
        "Appointment ID": "APT-99902",
        "Patient_ID": patient_ids[0],
        "Department ID": "DEPT-999",  # non-existent department
        "Doctor ID": "DOC-102",
        "Appt DateTime": "2025-04-11 11:30:00",
        "Appointment Type": "Outpatient",
        "Status": "Completed",
        "Reason for Visit": "Follow-Up",
    })
    records.append({
        "Appointment ID": "BAD-APT",
        "Patient_ID": patient_ids[1],
        "Department ID": "DEPT-002",
        "Doctor ID": "DOC-105",
        "Appt DateTime": "not_a_date",
        "Appointment Type": "Emergency",
        "Status": "MAYBE",
        "Reason for Visit": "Chest Pain",
    })
    records.append({
        "Appointment ID": "APT-99903",
        "Patient_ID": patient_ids[2],
        "Department ID": "DEPT-003",
        "Doctor ID": "DOC-108",
        "Appt DateTime": "32/13/2025 10:00",
        "Appointment Type": "Outpatient",
        "Status": "Scheduled",
        "Reason for Visit": "Knee Pain",
    })

    return pd.DataFrame(records), appt_info


def generate_visits(appt_info: list[tuple], n: int = 260):
    completed_appts = [a for a in appt_info if a[5].lower() == "completed"]
    selected = completed_appts[:n] if len(completed_appts) >= n else appt_info[:n]
    records = []
    visit_info = []
    for i, (aid, pid, did, doc_id, appt_dt, _) in enumerate(selected, start=1):
        vid = f"VIS-{i:05d}"
        diag, icd = random.choice(DIAGNOSES)
        visit_dt = appt_dt + timedelta(minutes=random.randint(0, 45))
        duration = random.randint(15, 90)
        vtype = random.choice(VISIT_TYPES)
        records.append({
            "Visit ID": vid,
            "Appointment ID": aid,
            "Patient ID": pid,
            "Dept ID": did,
            "Doctor ID": doc_id,
            "Visit DateTime": format_ts_messy(visit_dt),
            "Visit Type": vtype,
            "Diagnosis": diag,
            "ICD10 Code": icd,
            "Consultation Minutes": duration,
            "Chief Complaint": f"Symptoms related to {diag.lower()}" if random.random() > 0.06 else None,
        })
        visit_info.append((vid, aid, pid, did, visit_dt))

    # Exact duplicate
    records.extend([records[2].copy(), records[15].copy()])

    # Orphan appointment / patient / negative duration
    records.append({
        "Visit ID": "VIS-99901",
        "Appointment ID": "APT-77777",
        "Patient ID": selected[0][1],
        "Dept ID": "DEPT-001",
        "Doctor ID": "DOC-101",
        "Visit DateTime": "2025-05-01 09:30:00",
        "Visit Type": "Outpatient",
        "Diagnosis": "Hypertension",
        "ICD10 Code": "I10",
        "Consultation Minutes": 30,
        "Chief Complaint": "Headache",
    })
    records.append({
        "Visit ID": "VIS-99902",
        "Appointment ID": selected[1][0],
        "Patient ID": "PAT-7777",
        "Dept ID": "DEPT-002",
        "Doctor ID": "DOC-104",
        "Visit DateTime": "2025-05-02 10:15:00",
        "Visit Type": "Emergency",
        "Diagnosis": "Asthma",
        "ICD10 Code": "J45",
        "Consultation Minutes": -10,
        "Chief Complaint": "Wheezing",
    })
    records.append({
        "Visit ID": "BAD-VIS",
        "Appointment ID": selected[2][0],
        "Patient ID": selected[2][1],
        "Dept ID": "DEPT-003",
        "Doctor ID": "DOC-109",
        "Visit DateTime": "2025-99-01 10:00:00",
        "Visit Type": "INVALID_TYPE",
        "Diagnosis": "Unknown",
        "ICD10 Code": "Z00",
        "Consultation Minutes": 20,
        "Chief Complaint": "Test",
    })

    return pd.DataFrame(records), visit_info


def generate_lab_orders(visit_info: list[tuple], n: int = 220):
    records = []
    for i in range(1, n + 1):
        lid = f"LAB-{i:05d}"
        vid, _, pid, did, visit_dt = random.choice(visit_info)
        test_name, category = random.choice(LAB_TESTS)
        order_dt = visit_dt + timedelta(minutes=random.randint(10, 120))
        status = random.choices(LAB_STATUSES, weights=[0.18, 0.14, 0.60, 0.08])[0]
        result_dt = order_dt + timedelta(hours=random.randint(2, 48)) if status == "Completed" else None
        result_val = (
            random.choice(["Normal", "Elevated", "Low", "Borderline", "Positive", "Negative"])
            if status == "Completed"
            else None
        )
        if random.random() < 0.06:
            status = status.lower()
        records.append({
            "Lab Order ID": lid,
            "Visit ID": vid,
            "Patient ID": pid,
            "Ordering Dept ID": did,
            "Test Name": test_name,
            "Test Category": category,
            "Order DateTime": format_ts_messy(order_dt),
            "Result DateTime": format_ts_messy(result_dt) if result_dt else None,
            "Result Value": result_val,
            "Status": status,
        })

    # Duplicate & quarantine rows
    records.append(records[3].copy())
    records.append({
        "Lab Order ID": "LAB-99901",
        "Visit ID": "VIS-88888",  # orphan visit
        "Patient ID": visit_info[0][2],
        "Ordering Dept ID": "DEPT-007",
        "Test Name": "CBC",
        "Test Category": "Hematology",
        "Order DateTime": "2025-05-05 11:00:00",
        "Result DateTime": "2025-05-05 16:00:00",
        "Result Value": "Normal",
        "Status": "Completed",
    })
    records.append({
        "Lab Order ID": "LAB-99902",
        "Visit ID": visit_info[1][0],
        "Patient ID": visit_info[1][2],
        "Ordering Dept ID": "DEPT-007",
        "Test Name": "Lipid Panel",
        "Test Category": "Biochemistry",
        "Order DateTime": "2025-05-10 14:00:00",
        "Result DateTime": "2025-05-09 10:00:00",  # result before order
        "Result Value": "Elevated",
        "Status": "Completed",
    })
    records.append({
        "Lab Order ID": "BAD-LAB",
        "Visit ID": visit_info[2][0],
        "Patient ID": visit_info[2][2],
        "Ordering Dept ID": "DEPT-007",
        "Test Name": "HbA1c",
        "Test Category": "Biochemistry",
        "Order DateTime": "2025-05-12 09:00:00",
        "Result DateTime": None,
        "Result Value": None,
        "Status": "BAD_STATUS",
    })
    return pd.DataFrame(records)


def generate_prescriptions(visit_info: list[tuple], n: int = 230):
    records = []
    rx_info = []
    for i in range(1, n + 1):
        rid = f"RX-{i:05d}"
        vid, _, pid, did, visit_dt = random.choice(visit_info)
        med_name, form = random.choice(MEDICATIONS)
        rx_dt = visit_dt + timedelta(minutes=random.randint(15, 60))
        qty = random.choice([10, 14, 20, 30, 60])
        days = random.choice([5, 7, 10, 14, 30])
        status = random.choices(RX_STATUSES, weights=[0.22, 0.65, 0.08, 0.05])[0]
        records.append({
            "Prescription ID": rid,
            "Visit ID": vid,
            "Patient ID": pid,
            "Department ID": did,
            "Medication Name": med_name,
            "Dosage Form": form,
            "Dosage Instructions": f"1 {form.lower()} daily" if random.random() > 0.05 else "1 twice daily",
            "Quantity Prescribed": qty,
            "Duration Days": days,
            "Prescribed Date": format_date_messy(rx_dt),
            "Status": status.lower() if random.random() < 0.05 else status,
        })
        rx_info.append((rid, pid, med_name, qty, rx_dt, status))

    # Duplicate & quarantine rows
    records.append(records[4].copy())
    records.append({
        "Prescription ID": "RX-99901",
        "Visit ID": "VIS-77777",
        "Patient ID": visit_info[0][2],
        "Department ID": "DEPT-002",
        "Medication Name": "Metformin 500mg",
        "Dosage Form": "Tablet",
        "Dosage Instructions": "1 tablet daily",
        "Quantity Prescribed": 30,
        "Duration Days": 30,
        "Prescribed Date": "2025-05-03",
        "Status": "Active",
    })
    records.append({
        "Prescription ID": "RX-99902",
        "Visit ID": visit_info[1][0],
        "Patient ID": visit_info[1][2],
        "Department ID": "DEPT-002",
        "Medication Name": "Paracetamol 650mg",
        "Dosage Form": "Tablet",
        "Dosage Instructions": "1 tablet PRN",
        "Quantity Prescribed": -10,  # invalid negative qty
        "Duration Days": 5,
        "Prescribed Date": "2025-05-04",
        "Status": "Active",
    })
    return pd.DataFrame(records), rx_info


def generate_pharmacy_dispensing(rx_info: list[tuple], n: int = 200):
    disp_candidates = [r for r in rx_info if r[5] in ("Dispensed", "Active")][:n]
    records = []
    for i, (rid, pid, med_name, qty, rx_dt, _) in enumerate(disp_candidates, start=1):
        did = f"DSP-{i:05d}"
        disp_dt = rx_dt + timedelta(hours=random.randint(1, 24))
        status = random.choices(DISPENSE_STATUSES, weights=[0.80, 0.14, 0.06])[0]
        disp_qty = qty if status == "Dispensed" else max(1, qty // 2) if status == "Partial" else 0
        unit_price = round(random.uniform(5.0, 85.0), 2)
        total_cost = round(disp_qty * unit_price, 2)
        records.append({
            "Dispense ID": did,
            "Prescription ID": rid,
            "Patient ID": pid,
            "Medication Name": med_name,
            "Dispensed DateTime": format_ts_messy(disp_dt),
            "Quantity Dispensed": disp_qty,
            "Unit Price": unit_price,
            "Total Cost": total_cost,
            "Pharmacist ID": f"PHM-{random.randint(10, 25)}",
            "Status": status,
        })

    # Duplicate & quarantine rows
    records.append(records[1].copy())
    records.append({
        "Dispense ID": "DSP-99901",
        "Prescription ID": "RX-88888",  # orphan RX
        "Patient ID": rx_info[0][1],
        "Medication Name": "Amlodipine 5mg",
        "Dispensed DateTime": "2025-05-06 12:00:00",
        "Quantity Dispensed": 10,
        "Unit Price": 12.5,
        "Total Cost": 125.0,
        "Pharmacist ID": "PHM-11",
        "Status": "Dispensed",
    })
    records.append({
        "Dispense ID": "DSP-99902",
        "Prescription ID": rx_info[1][0],
        "Patient ID": rx_info[1][1],
        "Medication Name": "Ibuprofen 400mg",
        "Dispensed DateTime": "2025-05-06 13:00:00",
        "Quantity Dispensed": -5,  # invalid negative
        "Unit Price": 8.0,
        "Total Cost": -40.0,
        "Pharmacist ID": "PHM-12",
        "Status": "Dispensed",
    })
    return pd.DataFrame(records)


def generate_bills(visit_info: list[tuple], n: int = 240):
    selected = visit_info[:n] if len(visit_info) >= n else visit_info
    records = []
    bill_info = []
    for i, (vid, _, pid, did, visit_dt) in enumerate(selected, start=1):
        bid = f"BIL-{i:05d}"
        bill_dt = visit_dt + timedelta(hours=random.randint(2, 48))
        consult_fee = round(random.uniform(400, 1500), 2)
        lab_fee = round(random.choice([0, 350, 750, 1200, 2100]), 2)
        pharm_fee = round(random.choice([0, 180, 450, 920, 1500]), 2)
        room_fee = round(random.choice([0, 0, 0, 2500, 5000]), 2)
        total = round(consult_fee + lab_fee + pharm_fee + room_fee, 2)
        discount = round(total * random.choice([0.0, 0.0, 0.05, 0.10]), 2)
        net_amount = round(total - discount, 2)
        status = random.choices(BILL_STATUSES, weights=[0.18, 0.62, 0.13, 0.07])[0]
        records.append({
            "Bill ID": bid,
            "Visit ID": vid,
            "Patient ID": pid,
            "Department ID": did,
            "Bill Date": format_date_messy(bill_dt),
            "Consultation Fee": consult_fee,
            "Lab Fee": lab_fee,
            "Pharmacy Fee": pharm_fee,
            "Room Fee": room_fee,
            "Total Amount": total,
            "Discount Amount": discount,
            "Net Amount": net_amount,
            "Status": status.lower() if random.random() < 0.06 else status,
        })
        bill_info.append((bid, pid, bill_dt, net_amount, status))

    # Exact duplicate
    records.append(records[6].copy())

    # Quarantine rows: orphan visit, negative amount, invalid status
    records.append({
        "Bill ID": "BIL-99901",
        "Visit ID": "VIS-66666",
        "Patient ID": selected[0][2],
        "Department ID": "DEPT-001",
        "Bill Date": "2025-05-07",
        "Consultation Fee": 500.0,
        "Lab Fee": 0.0,
        "Pharmacy Fee": 200.0,
        "Room Fee": 0.0,
        "Total Amount": 700.0,
        "Discount Amount": 0.0,
        "Net Amount": 700.0,
        "Status": "Pending",
    })
    records.append({
        "Bill ID": "BIL-99902",
        "Visit ID": selected[1][0],
        "Patient ID": selected[1][2],
        "Department ID": "DEPT-002",
        "Bill Date": "2025-05-08",
        "Consultation Fee": 500.0,
        "Lab Fee": 0.0,
        "Pharmacy Fee": 0.0,
        "Room Fee": 0.0,
        "Total Amount": -500.0,
        "Discount Amount": 0.0,
        "Net Amount": -500.0,
        "Status": "Pending",
    })
    records.append({
        "Bill ID": "BAD-BIL",
        "Visit ID": selected[2][0],
        "Patient ID": selected[2][2],
        "Department ID": "DEPT-002",
        "Bill Date": "not-a-bill-date",
        "Consultation Fee": 500.0,
        "Lab Fee": 0.0,
        "Pharmacy Fee": 0.0,
        "Room Fee": 0.0,
        "Total Amount": 500.0,
        "Discount Amount": 0.0,
        "Net Amount": 500.0,
        "Status": "VOIDED_ERROR",
    })
    return pd.DataFrame(records), bill_info


def generate_payments(bill_info: list[tuple], n: int = 210):
    payable = [b for b in bill_info if b[4] in ("Paid", "Partially Paid")][:n]
    records = []
    for i, (bid, pid, bill_dt, net_amt, bstatus) in enumerate(payable, start=1):
        pay_id = f"PAY-{i:05d}"
        pay_dt = bill_dt + timedelta(hours=random.randint(1, 96))
        amt = net_amt if bstatus == "Paid" else round(net_amt * random.uniform(0.3, 0.7), 2)
        pstatus = random.choices(PAYMENT_STATUSES, weights=[0.85, 0.07, 0.05, 0.03])[0]
        records.append({
            "Payment ID": pay_id,
            "Bill ID": bid,
            "Patient ID": pid,
            "Payment DateTime": format_ts_messy(pay_dt),
            "Amount Paid": amt,
            "Payment Method": random.choice(PAYMENT_METHODS),
            "Transaction Ref": f"TXN{random.randint(10000000, 99999999)}" if random.random() > 0.05 else None,
            "Status": pstatus.lower() if random.random() < 0.05 else pstatus,
        })

    # Duplicate & quarantine rows
    records.append(records[2].copy())
    records.append({
        "Payment ID": "PAY-99901",
        "Bill ID": "BIL-88888",  # orphan bill
        "Patient ID": bill_info[0][1],
        "Payment DateTime": "2025-05-09 14:00:00",
        "Amount Paid": 1000.0,
        "Payment Method": "UPI",
        "Transaction Ref": "TXN99990001",
        "Status": "Completed",
    })
    records.append({
        "Payment ID": "PAY-99902",
        "Bill ID": bill_info[1][0],
        "Patient ID": bill_info[1][1],
        "Payment DateTime": "2025-05-09 15:00:00",
        "Amount Paid": -250.0,  # negative payment
        "Payment Method": "Card",
        "Transaction Ref": "TXN99990002",
        "Status": "Completed",
    })
    records.append({
        "Payment ID": "PAY-99903",
        "Bill ID": bill_info[2][0],
        "Patient ID": bill_info[2][1],
        "Payment DateTime": (bill_info[2][2] - timedelta(days=5)).strftime("%Y-%m-%d %H:%M:%S"),  # before bill date
        "Amount Paid": 400.0,
        "Payment Method": "Cash",
        "Transaction Ref": "TXN99990003",
        "Status": "Completed",
    })
    return pd.DataFrame(records)


def generate_admissions_discharge(visit_info: list[tuple], n: int = 85):
    selected = random.sample(visit_info, min(n, len(visit_info)))
    records = []
    for i, (vid, _, pid, did, visit_dt) in enumerate(selected, start=1):
        adm_id = f"ADM-{i:05d}"
        adm_dt = visit_dt + timedelta(hours=random.randint(1, 6))
        status = random.choices(ADMISSION_STATUSES, weights=[0.18, 0.70, 0.08, 0.04])[0]
        dis_dt = adm_dt + timedelta(days=random.randint(1, 10), hours=random.randint(1, 12)) if status in ("Discharged", "Transferred") else None
        records.append({
            "Admission ID": adm_id,
            "Visit ID": vid,
            "Patient ID": pid,
            "Department ID": did,
            "Ward": f"Ward-{random.choice(['A', 'B', 'C', 'ICU'])}",
            "Bed Number": f"B-{random.randint(101, 450)}",
            "Admission Type": random.choice(ADMISSION_TYPES),
            "Admission DateTime": format_ts_messy(adm_dt),
            "Discharge DateTime": format_ts_messy(dis_dt) if dis_dt else None,
            "Discharge Summary": "Recovered and stable" if status == "Discharged" else None,
            "Status": status.lower() if random.random() < 0.06 else status,
        })

    # Duplicate & quarantine rows
    records.append(records[0].copy())
    records.append({
        "Admission ID": "ADM-99901",
        "Visit ID": selected[0][0],
        "Patient ID": "PAT-6666",  # orphan patient
        "Department ID": "DEPT-001",
        "Ward": "Ward-ICU",
        "Bed Number": "B-101",
        "Admission Type": "Emergency",
        "Admission DateTime": "2025-05-10 10:00:00",
        "Discharge DateTime": "2025-05-12 14:00:00",
        "Discharge Summary": "Stable",
        "Status": "Discharged",
    })
    records.append({
        "Admission ID": "ADM-99902",
        "Visit ID": selected[1][0],
        "Patient ID": selected[1][2],
        "Department ID": "DEPT-002",
        "Ward": "Ward-A",
        "Bed Number": "B-202",
        "Admission Type": "Elective",
        "Admission DateTime": "2025-05-15 10:00:00",
        "Discharge DateTime": "2025-05-12 08:00:00",  # discharge before admission
        "Discharge Summary": "Error date",
        "Status": "Discharged",
    })
    records.append({
        "Admission ID": "BAD-ADM",
        "Visit ID": selected[2][0],
        "Patient ID": selected[2][2],
        "Department ID": "DEPT-003",
        "Ward": "Ward-B",
        "Bed Number": "B-303",
        "Admission Type": "Elective",
        "Admission DateTime": "2025-05-18 09:00:00",
        "Discharge DateTime": None,
        "Discharge Summary": None,
        "Status": "ESCAPED",
    })
    return pd.DataFrame(records)


def main() -> None:
    RAW_DIR.mkdir(parents=True, exist_ok=True)

    dept_df = generate_departments()
    dept_ids = [f"DEPT-{i:03d}" for i in range(1, 11)]

    patient_df, patient_ids = generate_patients(n_base=180)
    appt_df, appt_info = generate_appointments(patient_ids, dept_ids, n=320)
    visit_df, visit_info = generate_visits(appt_info, n=260)
    lab_df = generate_lab_orders(visit_info, n=220)
    rx_df, rx_info = generate_prescriptions(visit_info, n=230)
    disp_df = generate_pharmacy_dispensing(rx_info, n=200)
    bill_df, bill_info = generate_bills(visit_info, n=240)
    pay_df = generate_payments(bill_info, n=210)
    adm_df = generate_admissions_discharge(visit_info, n=85)

    datasets = {
        "department_master.csv": dept_df,
        "patient_master.csv": patient_df,
        "appointments.csv": appt_df,
        "visits.csv": visit_df,
        "lab_orders.csv": lab_df,
        "prescriptions.csv": rx_df,
        "pharmacy_dispensing.csv": disp_df,
        "bills.csv": bill_df,
        "payments.csv": pay_df,
        "admissions_discharge.csv": adm_df,
    }

    print("=== Generated 10 Synthetic Raw Healthcare Datasets ===")
    for filename, df in datasets.items():
        out_path = RAW_DIR / filename
        df.to_csv(out_path, index=False)
        print(f"  {filename:<28} rows={len(df):>4}  cols={len(df.columns):>2}  -> {out_path}")


if __name__ == "__main__":
    main()
