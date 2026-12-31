"""Unit tests for CSV discovery and extraction module."""

from __future__ import annotations

from pathlib import Path

import pytest

from src.etl.config import BASE_DIR, load_config
from src.etl.extract import (
    ExtractionError,
    discover_csv_files,
    extract_dataset,
    inspect_dataframe_schema,
)


def test_discover_all_ten_clean_datasets() -> None:
    cfg = load_config(base_dir=BASE_DIR)
    discovered = discover_csv_files(BASE_DIR / "data" / "clean", cfg.datasets)
    expected = {
        "patient_master",
        "appointments",
        "visits",
        "lab_orders",
        "prescriptions",
        "pharmacy_dispensing",
        "bills",
        "payments",
        "admissions_discharge",
        "department_master",
    }
    assert set(discovered.keys()) == expected
    assert all(p.exists() for p in discovered.values())


def test_discover_missing_directory_raises() -> None:
    with pytest.raises(FileNotFoundError):
        discover_csv_files(Path("nonexistent_dir_xyz"))


def test_extract_valid_csv_with_metadata() -> None:
    res = extract_dataset(
        "department_master",
        BASE_DIR / "data" / "clean" / "department_master.csv",
    )
    assert res.record_count == 10
    assert "department_id" in res.columns
    assert res.source_file == "department_master.csv"
    assert res.extracted_at
    assert "source_row_number" in res.dataframe.columns
    assert res.dataframe["source_row_number"].iloc[0] == 2
    assert not res.is_empty

    schema = inspect_dataframe_schema(res.dataframe[res.columns])
    assert schema["row_count"] == 10
    assert schema["column_count"] == len(res.columns)


def test_extract_missing_file_raises() -> None:
    with pytest.raises(FileNotFoundError):
        extract_dataset("patient_master", Path("missing_file_abc.csv"))


def test_extract_empty_zero_byte_file(tmp_path: Path) -> None:
    empty_file = tmp_path / "empty.csv"
    empty_file.write_text("", encoding="utf-8")

    res = extract_dataset("empty_ds", empty_file, allow_empty=True)
    assert res.is_empty
    assert res.record_count == 0
    assert res.warnings

    with pytest.raises(ExtractionError):
        extract_dataset("empty_ds", empty_file, allow_empty=False)


def test_extract_header_only_csv(tmp_path: Path) -> None:
    hdr_only = tmp_path / "header_only.csv"
    hdr_only.write_text("department_id,department_name,status\n", encoding="utf-8")

    res = extract_dataset("department_master", hdr_only, allow_empty=True)
    assert res.is_empty
    assert res.record_count == 0
    assert res.columns == ["department_id", "department_name", "status"]


def test_extract_latin1_encoding_fallback(tmp_path: Path) -> None:
    f = tmp_path / "latin.csv"
    content = "department_id,department_name,status\nDEPT-001,Cardiolog\xe9,Active\n"
    f.write_bytes(content.encode("latin-1"))

    res = extract_dataset("department_master", f, encodings=["utf-8", "latin-1"])
    assert res.record_count == 1
    assert res.encoding_used == "latin-1"
    assert res.dataframe["department_name"].iloc[0] == "Cardiologé"
