"""
CSV discovery and Pandas extraction module with schema inspection,
empty-file safety, encoding fallback, and full source lineage metadata.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd


class ExtractionError(RuntimeError):
    """Raised when extracting a dataset CSV fails unrecoverably."""


@dataclass
class ExtractionResult:
    dataset_name: str
    source_file: str
    file_path: Path
    dataframe: pd.DataFrame
    record_count: int
    columns: list[str]
    dtypes: dict[str, str]
    extracted_at: str
    encoding_used: str
    is_empty: bool
    file_size_bytes: int
    warnings: list[str] = field(default_factory=list)

    def to_metadata(self) -> dict[str, Any]:
        return {
            "dataset_name": self.dataset_name,
            "source_file": self.source_file,
            "file_path": str(self.file_path),
            "record_count": self.record_count,
            "column_count": len(self.columns),
            "columns": self.columns,
            "dtypes": self.dtypes,
            "extracted_at": self.extracted_at,
            "encoding_used": self.encoding_used,
            "is_empty": self.is_empty,
            "file_size_bytes": self.file_size_bytes,
            "warnings": self.warnings,
        }


def discover_csv_files(
    source_dir: str | Path,
    expected_datasets: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Path]:
    """
    Discover CSV files inside source_dir and map dataset names to file paths.

    If expected_datasets is provided, matches configured `source_file` names first
    (preserving topological ordering metadata).
    """
    src = Path(source_dir)
    if not src.exists():
        raise FileNotFoundError(f"Source directory does not exist: {src}")
    if not src.is_dir():
        raise NotADirectoryError(f"Source path is not a directory: {src}")

    available = {p.name.lower(): p for p in sorted(src.glob("*.csv"))}
    discovered: dict[str, Path] = {}

    if expected_datasets:
        for ds_name, spec in expected_datasets.items():
            fname = spec.get("source_file", f"{ds_name}.csv")
            if fname.lower() in available:
                discovered[ds_name] = available[fname.lower()]
    else:
        for p in sorted(src.glob("*.csv")):
            discovered[p.stem] = p

    return discovered


def _read_csv_with_encoding_fallback(
    file_path: Path,
    encodings: list[str],
) -> tuple[pd.DataFrame, str]:
    last_error: Exception | None = None
    for enc in encodings:
        try:
            df = pd.read_csv(
                file_path,
                dtype=str,
                keep_default_na=False,
                encoding=enc,
            )
            return df, enc
        except UnicodeDecodeError as exc:
            last_error = exc
            continue
        except pd.errors.EmptyDataError:
            return pd.DataFrame(), enc
        except pd.errors.ParserError as exc:
            raise ExtractionError(
                f"CSV parsing error in '{file_path.name}' (encoding={enc}): {exc}"
            ) from exc
    raise ExtractionError(
        f"Unable to decode '{file_path.name}' using encodings {encodings}: {last_error}"
    ) from last_error


def inspect_dataframe_schema(df: pd.DataFrame) -> dict[str, Any]:
    """Inspect columns, inferred dtypes (best-effort), and null/blank counts."""
    blank_counts = {}
    for col in df.columns:
        blanks = int((df[col].isna() | (df[col].astype(str).str.strip() == "")).sum())
        if blanks > 0:
            blank_counts[col] = blanks
    return {
        "row_count": int(len(df)),
        "column_count": int(len(df.columns)),
        "columns": list(df.columns),
        "raw_dtypes": {c: str(t) for c, t in df.dtypes.items()},
        "blank_counts": blank_counts,
    }


def extract_dataset(
    dataset_name: str,
    file_path: str | Path,
    encodings: list[str] | None = None,
    allow_empty: bool = True,
    logger: logging.Logger | logging.LoggerAdapter | None = None,
) -> ExtractionResult:
    """
    Extract a single CSV dataset with full validation and source traceability.
    Never modifies the original input file.
    """
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(
            f"Source CSV file not found for dataset '{dataset_name}': {path}"
        )
    if not path.is_file():
        raise ExtractionError(
            f"Source path for dataset '{dataset_name}' is not a file: {path}"
        )

    enc_list = encodings or ["utf-8", "utf-8-sig", "latin-1"]
    extracted_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    file_size = path.stat().st_size
    warnings: list[str] = []

    if file_size == 0:
        if not allow_empty:
            raise ExtractionError(
                f"Source CSV file '{path.name}' for dataset '{dataset_name}' is empty (0 bytes)."
            )
        warnings.append("Source file is 0 bytes (empty).")
        empty_df = pd.DataFrame()
        if logger:
            logger.warning("Extracted EMPTY file: %s (0 bytes)", path.name)
        return ExtractionResult(
            dataset_name=dataset_name,
            source_file=path.name,
            file_path=path,
            dataframe=empty_df,
            record_count=0,
            columns=[],
            dtypes={},
            extracted_at=extracted_at,
            encoding_used=enc_list[0],
            is_empty=True,
            file_size_bytes=0,
            warnings=warnings,
        )

    df, used_encoding = _read_csv_with_encoding_fallback(path, enc_list)

    if df.empty and len(df.columns) == 0:
        if not allow_empty:
            raise ExtractionError(
                f"Source CSV file '{path.name}' has no headers or rows."
            )
        warnings.append("Source file contains no headers or rows.")
    elif df.empty:
        warnings.append("Source file contains headers only (0 data rows).")

    if used_encoding != enc_list[0]:
        warnings.append(f"Decoded using fallback encoding '{used_encoding}'.")

    # Preserve original CSV line number (1-indexed header -> first data row is 2)
    df = df.copy()
    df["source_row_number"] = range(2, len(df) + 2)
    df["_source_file"] = path.name
    df["_extracted_at"] = extracted_at

    # Record clean payload columns excluding internal tracking cols
    payload_cols = [
        c for c in df.columns if c not in ("source_row_number", "_source_file", "_extracted_at")
    ]
    dtypes = {c: str(df[c].dtype) for c in payload_cols}

    if logger:
        logger.info(
            "Extracted %d rows x %d cols from %s (encoding=%s)",
            len(df),
            len(payload_cols),
            path.name,
            used_encoding,
        )

    return ExtractionResult(
        dataset_name=dataset_name,
        source_file=path.name,
        file_path=path,
        dataframe=df,
        record_count=int(len(df)),
        columns=payload_cols,
        dtypes=dtypes,
        extracted_at=extracted_at,
        encoding_used=used_encoding,
        is_empty=len(df) == 0,
        file_size_bytes=file_size,
        warnings=warnings,
    )
