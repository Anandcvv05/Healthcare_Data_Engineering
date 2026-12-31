"""Unit tests for Pandas validation rules."""

from __future__ import annotations

import pandas as pd

from src.etl.config import BASE_DIR, load_config
from src.etl.validation import normalize_phone, parse_date, validate_dataframe, validate_numeric_value


def test_parse_date_formats_and_invalid() -> None:
    assert parse_date("29-Sep-2025", is_timestamp=False) == ("2025-09-29", True, False)
    assert parse_date("28/06/2024 19:13", is_timestamp=True) == ("2024-06-28 19:13:00", True, False)
    assert parse_date("2025-13-45", is_timestamp=False)[2] is True
    assert parse_date("", is_timestamp=False) == (None, False, False)


def test_normalize_phone() -> None:
    assert normalize_phone("+91-98765 43210") == ("9876543210", True)
    assert normalize_phone("9876543210") == ("9876543210", False)


def test_validate_numeric_value() -> None:
    assert validate_numeric_value("45", {"dtype": "int", "min": 0}) == (45, True, None)
    assert validate_numeric_value("-5", {"dtype": "int", "min": 0})[1] is False
    assert validate_numeric_value("abc", {"dtype": "float", "min": 0})[1] is False
    assert validate_numeric_value("12.5", {"dtype": "int", "min": 0})[1] is False


def test_validate_dataframe_catches_pk_domain_fk_numeric_temporal() -> None:
    cfg = load_config(base_dir=BASE_DIR)
    adm_spec = cfg.get_dataset_spec("admissions_discharge")

    df = pd.DataFrame(
        [
            # Valid
            {
                "admission_id": "ADM-00001",
                "visit_id": "VIS-00001",
                "patient_id": "PAT-0001",
                "department_id": "DEPT-001",
                "admission_datetime": "2025-05-01 10:00:00",
                "discharge_datetime": "2025-05-03 12:00:00",
                "status": "Discharged",
                "source_row_number": 2,
            },
            # Duplicate PK + discharge before admission + bad FK + bad status
            {
                "admission_id": "ADM-00001",
                "visit_id": "VIS-99999",
                "patient_id": "PAT-0001",
                "department_id": "DEPT-001",
                "admission_datetime": "2025-05-10 10:00:00",
                "discharge_datetime": "2025-05-09 10:00:00",
                "status": "BROKEN",
                "source_row_number": 3,
            },
            # Missing PK
            {
                "admission_id": "",
                "visit_id": "VIS-00001",
                "patient_id": "PAT-0001",
                "department_id": "DEPT-001",
                "admission_datetime": "2025-05-01 10:00:00",
                "discharge_datetime": "",
                "status": "Admitted",
                "source_row_number": 4,
            },
        ]
    )
    refs = {
        "visits": {"VIS-00001"},
        "patient_master": {"PAT-0001"},
        "department_master": {"DEPT-001"},
    }
    valid_df, rej_df, summary = validate_dataframe("admissions_discharge", df, adm_spec, reference_keys=refs)
    assert len(valid_df) == 1
    assert len(rej_df) == 2
    assert summary["rejected_rows"] == 2

    r3 = rej_df[rej_df["source_row_number"] == 3]["rejection_reason"].iloc[0]
    assert "DUPLICATE_ADMISSION_ID" in r3
    assert "INVALID_STATUS:BROKEN" in r3
    assert "DISCHARGE_BEFORE_ADMISSION_DATETIME" in r3
    assert "INVALID_FK_VISIT_ID:VIS-99999" in r3

    r4 = rej_df[rej_df["source_row_number"] == 4]["rejection_reason"].iloc[0]
    assert "MISSING_ADMISSION_ID" in r4


def test_validate_payment_before_bill_date() -> None:
    cfg = load_config(base_dir=BASE_DIR)
    pay_spec = cfg.get_dataset_spec("payments")
    df = pd.DataFrame(
        [
            {
                "payment_id": "PAY-00001",
                "bill_id": "BIL-00001",
                "patient_id": "PAT-0001",
                "payment_datetime": "2025-01-01 10:00:00",
                "amount_paid": "100.00",
                "status": "Completed",
            }
        ]
    )
    valid_df, rej_df, _ = validate_dataframe(
        "payments",
        df,
        pay_spec,
        reference_keys={"bills": {"BIL-00001"}, "patient_master": {"PAT-0001"}},
        reference_dates={"bills": {"BIL-00001": "2025-01-10"}},
    )
    assert valid_df.empty
    assert len(rej_df) == 1
    assert "PAYMENT_BEFORE_BILL_DATE" in rej_df["rejection_reason"].iloc[0]
