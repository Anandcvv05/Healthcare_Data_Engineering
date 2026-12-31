"""Automated tests for Mission G – Pharmacy & Billing Reconciliation."""

from __future__ import annotations

import pandas as pd

from src.analytics.billing_reconciliation import (
    build_billing_reconciliation,
    summarize_billing_reconciliation,
)
from src.analytics.database import load_analytics_bundle
from src.analytics.pharmacy_reconciliation import (
    build_pharmacy_reconciliation,
    summarize_pharmacy_reconciliation,
)


def test_pharmacy_multi_dispense_cancelled_excess_and_unmatched() -> None:
    rx = pd.DataFrame(
        [
            {"prescription_id": "RX-1", "visit_id": "V1", "patient_id": "P1", "department_id": "D1", "medication_name": "MedA", "quantity_prescribed": 10, "status": "Dispensed"},
            {"prescription_id": "RX-2", "visit_id": "V1", "patient_id": "P1", "department_id": "D1", "medication_name": "MedB", "quantity_prescribed": 10, "status": "Active"},
            {"prescription_id": "RX-3", "visit_id": "V1", "patient_id": "P1", "department_id": "D1", "medication_name": "MedC", "quantity_prescribed": 10, "status": "Dispensed"},
            {"prescription_id": "RX-4", "visit_id": "V1", "patient_id": "P1", "department_id": "D1", "medication_name": "MedD", "quantity_prescribed": 10, "status": "Dispensed"},
            {"prescription_id": "RX-5", "visit_id": "V1", "patient_id": "P1", "department_id": "D1", "medication_name": "MedE", "quantity_prescribed": 10, "status": "Cancelled"},
        ]
    )
    dsp = pd.DataFrame(
        [
            # RX-1 split across 2 valid dispenses: 4 + 6 = 10 -> FULLY DISPENSED
            {"dispense_id": "D1", "prescription_id": "RX-1", "patient_id": "P1", "medication_name": "MedA", "quantity_dispensed": 4, "total_cost": 40.0, "status": "Partial"},
            {"dispense_id": "D2", "prescription_id": "RX-1", "patient_id": "P1", "medication_name": "MedA", "quantity_dispensed": 6, "total_cost": 60.0, "status": "Dispensed"},
            # RX-2 partial: 5 < 10 -> PARTIALLY DISPENSED
            {"dispense_id": "D3", "prescription_id": "RX-2", "patient_id": "P1", "medication_name": "MedB", "quantity_dispensed": 5, "total_cost": 50.0, "status": "Partial"},
            # RX-3 excess: 12 > 10 -> EXCESS DISPENSED
            {"dispense_id": "D4", "prescription_id": "RX-3", "patient_id": "P1", "medication_name": "MedC", "quantity_dispensed": 12, "total_cost": 120.0, "status": "Dispensed"},
            # RX-4 cancelled only: excluded -> NOT DISPENSED (CANCELLED_DISPENSING_ONLY)
            {"dispense_id": "D5", "prescription_id": "RX-4", "patient_id": "P1", "medication_name": "MedD", "quantity_dispensed": 0, "total_cost": 0.0, "status": "Cancelled"},
            # Orphan dispense -> UNMATCHED DISPENSING
            {"dispense_id": "D6", "prescription_id": "RX-ORPHAN", "patient_id": "P1", "medication_name": "MedX", "quantity_dispensed": 3, "total_cost": 30.0, "status": "Dispensed"},
        ]
    )
    recon = build_pharmacy_reconciliation(rx, dsp)
    st_map = dict(zip(recon["prescription_id"], recon["reconciliation_status"]))
    assert st_map["RX-1"] == "FULLY DISPENSED"
    assert st_map["RX-2"] == "PARTIALLY DISPENSED"
    assert st_map["RX-3"] == "EXCESS DISPENSED"
    assert st_map["RX-4"] == "NOT DISPENSED"
    assert st_map["RX-5"] == "NOT DISPENSED"
    assert st_map["RX-ORPHAN"] == "UNMATCHED DISPENSING"

    summary = summarize_pharmacy_reconciliation(recon)
    assert summary["total_prescriptions"] == 5
    assert summary["total_prescribed_qty"] == 50  # no duplication from split dispenses!
    assert summary["total_dispensed_qty"] == 27  # 10 + 5 + 12 (excludes orphan & cancelled)
    assert summary["cancelled_dispensing_only"] == 1
    assert summary["no_dispensing_record"] == 1
    assert summary["unmatched_dispensing"] == 1


def test_billing_excludes_failed_handles_multi_payment_overpaid_and_unmatched() -> None:
    bills = pd.DataFrame(
        [
            {"bill_id": "B1", "visit_id": "V1", "patient_id": "P1", "department_id": "D1", "total_amount": 1000.0, "discount_amount": 0.0, "net_amount": 1000.0, "status": "Paid"},
            {"bill_id": "B2", "visit_id": "V2", "patient_id": "P1", "department_id": "D1", "total_amount": 1000.0, "discount_amount": 0.0, "net_amount": 1000.0, "status": "Paid"},
            {"bill_id": "B3", "visit_id": "V3", "patient_id": "P1", "department_id": "D1", "total_amount": 500.0, "discount_amount": 0.0, "net_amount": 500.0, "status": "Partially Paid"},
            {"bill_id": "B4", "visit_id": "V4", "patient_id": "P1", "department_id": "D1", "total_amount": 300.0, "discount_amount": 0.0, "net_amount": 300.0, "status": "Paid"},
        ]
    )
    pays = pd.DataFrame(
        [
            # B1: 2 successful payments summing to 1000 -> FULLY PAID
            {"payment_id": "P1", "bill_id": "B1", "patient_id": "P1", "amount_paid": 400.0, "status": "Completed"},
            {"payment_id": "P2", "bill_id": "B1", "patient_id": "P1", "amount_paid": 600.0, "status": "SUCCESS"},
            # B2: Failed payment only -> UNPAID + mismatch flag!
            {"payment_id": "P3", "bill_id": "B2", "patient_id": "P1", "amount_paid": 1000.0, "status": "Failed"},
            # B3: 200 completed + 300 pending -> PARTIALLY PAID
            {"payment_id": "P4", "bill_id": "B3", "patient_id": "P1", "amount_paid": 200.0, "status": "Completed"},
            {"payment_id": "P5", "bill_id": "B3", "patient_id": "P1", "amount_paid": 300.0, "status": "Pending"},
            # B4: Overpaid 350 > 300 -> OVERPAID
            {"payment_id": "P6", "bill_id": "B4", "patient_id": "P1", "amount_paid": 350.0, "status": "Successful"},
            # Orphan payment -> UNMATCHED PAYMENT
            {"payment_id": "P7", "bill_id": "B-ORPHAN", "patient_id": "P1", "amount_paid": 99.0, "status": "Completed"},
        ]
    )
    recon = build_billing_reconciliation(bills, pays)
    st_map = dict(zip(recon["bill_id"], recon["reconciliation_status"]))
    assert st_map["B1"] == "FULLY PAID"
    assert st_map["B2"] == "UNPAID"
    assert st_map["B3"] == "PARTIALLY PAID"
    assert st_map["B4"] == "OVERPAID"
    assert st_map["B-ORPHAN"] == "UNMATCHED PAYMENT"

    summary = summarize_billing_reconciliation(recon, pays)
    assert summary["total_billed_amount"] == 2800.0  # no fan-out inflation!
    assert summary["total_successful_payments"] == 1550.0  # 1000 + 200 + 350
    assert summary["failed_payment_txns"] == 1
    assert summary["failed_payment_amount"] == 1000.0
    assert summary["unmatched_payments"] == 1
    assert summary["status_mismatch_bills"] == 2  # B2 (marked Paid, Failed) + B4 (marked Paid, Overpaid)


def test_real_dataset_reconciliation_parity() -> None:
    bundle = load_analytics_bundle(prefer_live_db=False)
    pharm_df = build_pharmacy_reconciliation(
        bundle.tables["prescriptions"],
        bundle.tables["pharmacy_dispensing"],
        bundle.tables["department_master"],
    )
    pm = summarize_pharmacy_reconciliation(pharm_df)
    assert pm["fully_dispensed"] == 155
    assert pm["partially_dispensed"] == 30
    assert pm["not_dispensed"] == 45
    assert pm["cancelled_dispensing_only"] == 12
    assert pm["no_dispensing_record"] == 33

    bill_df = build_billing_reconciliation(
        bundle.tables["bills"],
        bundle.tables["payments"],
        bundle.tables["department_master"],
    )
    bm = summarize_billing_reconciliation(bill_df, bundle.tables["payments"])
    assert bm["total_billed_amount"] == 923033.71
    assert bm["total_successful_payments"] == 492548.72
    assert bm["outstanding_balance"] == 430484.99
    assert bm["fully_paid_bills"] == 108
    assert bm["partially_paid_bills"] == 35
    assert bm["unpaid_bills"] == 97
    assert bm["status_mismatch_bills"] == 35
