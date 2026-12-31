"""Automated tests for Mission E – Patient Journey Analytics."""

from __future__ import annotations

import pandas as pd

from src.analytics.database import load_analytics_bundle
from src.analytics.patient_journey import (
    build_journey_gaps,
    build_journey_stage_funnel,
    build_patient_journey_detail,
    summarize_patient_journey,
)


def test_canonical_deduplication_and_no_join_inflation() -> None:
    """Two raw patient IDs mapping to one canonical patient must sum cleanly without double-counting."""
    tables = {
        "patient_master": pd.DataFrame(
            [
                {"patient_id": "PAT-0001", "canonical_patient_id": "CAN-PAT-0001", "first_name": "Asha", "last_name": "Rao", "gender": "Female", "date_of_birth": "1990-01-01", "city": "Mumbai", "state": "MH", "blood_group": "O+", "insurance_provider": "Care", "status": "Active", "registered_date": "2024-01-01"},
                {"patient_id": "PAT-0181", "canonical_patient_id": "CAN-PAT-0001", "first_name": "Asha", "last_name": "Rao", "gender": "Female", "date_of_birth": "1990-01-01", "city": "Mumbai", "state": "MH", "blood_group": "O+", "insurance_provider": "Care", "status": "Active", "registered_date": "2024-01-05"},
            ]
        ),
        "appointments": pd.DataFrame(
            [
                {"appointment_id": "APT-1", "patient_id": "PAT-0001", "canonical_patient_id": "CAN-PAT-0001", "department_id": "DEPT-001", "appointment_datetime": "2024-02-01 10:00:00", "status": "Completed"},
                {"appointment_id": "APT-2", "patient_id": "PAT-0181", "canonical_patient_id": "CAN-PAT-0001", "department_id": "DEPT-001", "appointment_datetime": "2024-03-01 10:00:00", "status": "Completed"},
            ]
        ),
        "visits": pd.DataFrame(
            [
                {"visit_id": "VIS-1", "appointment_id": "APT-1", "patient_id": "PAT-0001", "canonical_patient_id": "CAN-PAT-0001", "department_id": "DEPT-001", "visit_datetime": "2024-02-01 10:15:00", "consultation_minutes": 30},
                {"visit_id": "VIS-2", "appointment_id": "APT-2", "patient_id": "PAT-0181", "canonical_patient_id": "CAN-PAT-0001", "department_id": "DEPT-001", "visit_datetime": "2024-03-01 10:20:00", "consultation_minutes": 40},
            ]
        ),
        "bills": pd.DataFrame(
            [
                {"bill_id": "BIL-1", "visit_id": "VIS-1", "patient_id": "PAT-0001", "canonical_patient_id": "CAN-PAT-0001", "department_id": "DEPT-001", "net_amount": 1000.0, "status": "Paid"},
            ]
        ),
        "payments": pd.DataFrame(
            [
                {"payment_id": "PAY-1", "bill_id": "BIL-1", "patient_id": "PAT-0001", "canonical_patient_id": "CAN-PAT-0001", "amount_paid": 400.0, "status": "Completed"},
                {"payment_id": "PAY-2", "bill_id": "BIL-1", "patient_id": "PAT-0001", "canonical_patient_id": "CAN-PAT-0001", "amount_paid": 600.0, "status": "Completed"},
            ]
        ),
    }
    pj = build_patient_journey_detail(tables)
    assert len(pj) == 1
    row = pj.iloc[0]
    assert row["canonical_patient_id"] == "CAN-PAT-0001"
    assert row["raw_record_count"] == 2
    assert row["appointment_count"] == 2
    assert row["visit_count"] == 2
    assert row["total_billed_net"] == 1000.0  # NOT 2000 from 2 payments!
    assert row["total_collected_payment"] == 1000.0
    assert row["outstanding_balance"] == 0.0
    assert bool(row["has_repeat_visits"]) is True
    assert bool(row["is_complete_journey"]) is True


def test_real_dataset_patient_journey_and_gaps() -> None:
    bundle = load_analytics_bundle(prefer_live_db=False)
    pj = build_patient_journey_detail(bundle.tables)
    summary = summarize_patient_journey(pj)
    gaps = build_journey_gaps(bundle.tables, pj)
    funnel = build_journey_stage_funnel(bundle.tables)

    assert summary["canonical_patients"] == 180
    assert summary["raw_patient_records"] == 198
    assert summary["duplicate_identities_merged"] == 18
    assert len(funnel) == 9
    assert funnel.iloc[0]["canonical_patients"] == 180
    assert len(gaps["appointments_without_visits"]) == 60
    assert len(gaps["visits_without_appointments"]) == 0
    assert len(gaps["patients_no_appointments"]) == 32
    assert len(gaps["visits_cancelled_or_noshow_appt"]) == 47
    # Exact sum consistency against bills/payments source tables
    assert round(pj["total_billed_net"].sum(), 2) == round(bundle.tables["bills"]["net_amount"].sum(), 2)
    ok_pay = bundle.tables["payments"][bundle.tables["payments"]["status"] == "Completed"]["amount_paid"].sum()
    assert round(pj["total_collected_payment"].sum(), 2) == round(ok_pay, 2)
