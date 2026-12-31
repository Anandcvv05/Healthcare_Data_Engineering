"""Unit tests for transformation, standardization, identity xref, and hashing."""

from __future__ import annotations

import pandas as pd

from src.etl.config import BASE_DIR, load_config
from src.etl.extract import extract_dataset
from src.etl.transform import (
    compute_record_hash,
    load_patient_identity_xref,
    standardize_column_names,
    transform_and_validate_dataset,
)


def test_standardize_column_names_aliases_and_fallback() -> None:
    df = pd.DataFrame({"Patient ID": ["PAT-0001"], "First Name ": ["Asha"], "Extra Col-1": ["x"]})
    out = standardize_column_names(
        df,
        aliases={"Patient ID": "patient_id", "First Name ": "first_name"},
    )
    assert list(out.columns) == ["patient_id", "first_name", "extra_col_1"]


def test_compute_record_hash_deterministic_and_null_safe() -> None:
    cols = ["patient_id", "first_name", "amount"]
    h1 = compute_record_hash({"patient_id": "PAT-0001", "first_name": " Asha ", "amount": None}, cols)
    h2 = compute_record_hash({"amount": "", "first_name": "Asha", "patient_id": "PAT-0001"}, cols)
    h3 = compute_record_hash({"patient_id": "PAT-0001", "first_name": "Ravi", "amount": ""}, cols)
    assert h1 == h2
    assert h1 != h3
    assert len(h1) == 64


def test_transform_raw_patient_master_separates_quarantine() -> None:
    cfg = load_config(base_dir=BASE_DIR)
    xref = load_patient_identity_xref(BASE_DIR / "data" / "mapping" / "patient_identity_xref.csv")
    ext = extract_dataset("patient_master", BASE_DIR / "data" / "raw" / "patient_master.csv")

    res = transform_and_validate_dataset(
        dataset_name="patient_master",
        raw_df=ext.dataframe,
        spec=cfg.get_dataset_spec("patient_master"),
        source_file=ext.source_file,
        patient_xref=xref,
    )
    assert res.input_count == 205
    assert res.valid_count == 198
    assert res.rejected_count == 7
    assert "canonical_patient_id" in res.valid_df.columns
    assert "record_hash" in res.valid_df.columns
    assert res.valid_df["canonical_patient_id"].notna().all()
    assert "rejection_reason" in res.rejected_df.columns
    assert res.rejected_df["rejection_reason"].ne("").all()
