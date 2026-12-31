"""
Mission G – Batch-Level & Dataset-Level Data Quality Scorecards.

Combines:
  1. Member 1 Ingestion & Profiling outputs (`data/raw/*.csv`, `data/clean/*.csv`,
     `data/quarantine/*.csv`, `reports/dataset_inspection_summary.csv`,
     `reports/data_quality_profiling_report.json`).
  2. Member 3 ETL Run Control outputs (`etl_run_control`, `etl_watermarks`,
     `etl_rejected_records` OR `reports/etl/etl_summary_*.json`).

Weighted Overall Quality Score (weights re-normalized over measurable dimensions):
  - Completeness:          25%  (non-null required fields / total required fields)
  - Validity:              35%  (non-rejected & non-failed records / evaluated records)
  - Uniqueness:            20%  (unique business keys / evaluated records)
  - Referential Integrity: 20%  (valid FK references / total FK references; N/A for root tables)

Never invents missing quality metrics: unmeasurable dimensions are returned as
None (NaN) and clearly explained in `unavailable_dimensions_note`.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import yaml

BASE_DIR = Path(__file__).resolve().parents[2]

DIMENSION_WEIGHTS: dict[str, float] = {
    "completeness_pct": 0.25,
    "validity_pct": 0.35,
    "uniqueness_pct": 0.20,
    "referential_integrity_pct": 0.20,
}


def _load_table_specs(base_dir: Path = BASE_DIR) -> dict[str, dict[str, Any]]:
    mapping_path = base_dir / "config" / "table_mapping.yaml"
    if not mapping_path.exists():
        return {}
    payload = yaml.safe_load(mapping_path.read_text(encoding="utf-8")) or {}
    return payload.get("datasets", {})


def _normalize_column_name(col: str, aliases: dict[str, str]) -> str:
    stripped = str(col).strip()
    if stripped in aliases:
        return aliases[stripped]
    if col in aliases:
        return aliases[col]
    return stripped.lower().replace(" ", "_")


def _weighted_score(dims: dict[str, float | None]) -> tuple[float | None, str]:
    available = {k: v for k, v in dims.items() if v is not None and not pd.isna(v)}
    if not available:
        return None, "no_measurable_dimensions"
    total_weight = sum(DIMENSION_WEIGHTS[k] for k in available)
    if total_weight <= 0:
        return None, "zero_weight"
    score = sum(float(v) * DIMENSION_WEIGHTS[k] for k, v in available.items()) / total_weight
    missing = [k.replace("_pct", "") for k in DIMENSION_WEIGHTS if k not in available]
    if missing:
        note = f"re-normalized without {', '.join(missing)}"
    else:
        note = "all_4_dimensions(25/35/20/20)"
    return round(score, 2), note


def _measure_raw_dimensions(
    ds_name: str,
    raw_df: pd.DataFrame,
    clean_tables: dict[str, pd.DataFrame],
    spec: dict[str, Any],
) -> dict[str, float | None]:
    """Measure Completeness, Uniqueness, and Referential Integrity on actual source CSV."""
    if raw_df is None or raw_df.empty:
        return {
            "completeness_pct": None,
            "uniqueness_pct": None,
            "referential_integrity_pct": None,
        }

    aliases = spec.get("column_aliases", {})
    df = raw_df.copy()
    df.columns = [_normalize_column_name(c, aliases) for c in df.columns]

    # 1. Completeness (required columns)
    req_cols = [c for c in spec.get("required_columns", []) if c in df.columns]
    if req_cols:
        non_null_cells = sum(
            int((df[c].notna() & (df[c].astype(str).str.strip() != "") & (df[c].astype(str).str.lower() != "nan")).sum())
            for c in req_cols
        )
        total_cells = len(df) * len(req_cols)
        completeness = round((non_null_cells / total_cells) * 100.0, 2) if total_cells else None
    else:
        completeness = None

    # 2. Uniqueness (primary business key)
    pk = spec.get("primary_key")
    if pk and pk in df.columns:
        non_empty_pk = df[pk].dropna().astype(str).str.strip()
        non_empty_pk = non_empty_pk[(non_empty_pk != "") & (non_empty_pk.str.lower() != "nan")]
        unique_keys = int(non_empty_pk.nunique())
        uniqueness = round((unique_keys / len(df)) * 100.0, 2) if len(df) else None
    else:
        uniqueness = None

    # 3. Referential Integrity (against clean parent tables)
    fks = spec.get("foreign_keys", {}) or {}
    if fks:
        total_refs = 0
        valid_refs = 0
        for fk_col, fk_info in fks.items():
            ref_ds = fk_info.get("ref_dataset")
            ref_col = fk_info.get("ref_column")
            if fk_col not in df.columns or ref_ds not in clean_tables or clean_tables[ref_ds].empty:
                continue
            valid_parent_keys = set(clean_tables[ref_ds][ref_col].dropna().astype(str).str.strip())
            series = df[fk_col].fillna("").astype(str).str.strip()
            total_refs += len(series)
            valid_refs += int(series.isin(valid_parent_keys).sum())
        ri = round((valid_refs / total_refs) * 100.0, 2) if total_refs > 0 else None
    else:
        ri = None  # Root reference table (no foreign keys)

    return {
        "completeness_pct": completeness,
        "uniqueness_pct": uniqueness,
        "referential_integrity_pct": ri,
    }


def _measure_clean_dimensions(
    clean_df: pd.DataFrame,
    clean_tables: dict[str, pd.DataFrame],
    spec: dict[str, Any],
) -> dict[str, float | None]:
    if clean_df is None or clean_df.empty:
        return {
            "completeness_pct": None,
            "uniqueness_pct": None,
            "referential_integrity_pct": None,
        }
    req_cols = [c for c in spec.get("required_columns", []) if c in clean_df.columns]
    if req_cols:
        non_null_cells = sum(
            int((clean_df[c].notna() & (clean_df[c].astype(str).str.strip() != "")).sum())
            for c in req_cols
        )
        total_cells = len(clean_df) * len(req_cols)
        completeness = round((non_null_cells / total_cells) * 100.0, 2) if total_cells else None
    else:
        completeness = None

    pk = spec.get("primary_key")
    if pk and pk in clean_df.columns:
        uniqueness = round((int(clean_df[pk].dropna().astype(str).nunique()) / len(clean_df)) * 100.0, 2)
    else:
        uniqueness = None

    fks = spec.get("foreign_keys", {}) or {}
    if fks:
        total_refs = 0
        valid_refs = 0
        for fk_col, fk_info in fks.items():
            ref_ds = fk_info.get("ref_dataset")
            ref_col = fk_info.get("ref_column")
            if fk_col not in clean_df.columns or ref_ds not in clean_tables or clean_tables[ref_ds].empty:
                continue
            valid_parent_keys = set(clean_tables[ref_ds][ref_col].dropna().astype(str).str.strip())
            series = clean_df[fk_col].fillna("").astype(str).str.strip()
            total_refs += len(series)
            valid_refs += int(series.isin(valid_parent_keys).sum())
        ri = round((valid_refs / total_refs) * 100.0, 2) if total_refs > 0 else None
    else:
        ri = None

    return {
        "completeness_pct": completeness,
        "uniqueness_pct": uniqueness,
        "referential_integrity_pct": ri,
    }


def build_data_quality_scorecard(
    clean_tables: dict[str, pd.DataFrame],
    raw_tables: dict[str, pd.DataFrame] | None = None,
    dq_summary: pd.DataFrame | None = None,
    etl_runs: pd.DataFrame | None = None,
    dq_profiling_json: dict[str, Any] | None = None,
    base_dir: Path = BASE_DIR,
) -> pd.DataFrame:
    """
    Build a combined batch-level data quality scorecard covering:
      - Member 1 Ingestion & Profiling batch (`M1_INGESTION_DQ`)
      - Member 3 ETL Execution batches (`M3_ETL_LOAD`)
    """
    specs = _load_table_specs(base_dir)
    raw_map = raw_tables or {}
    rows: list[dict[str, Any]] = []

    # 1. Member 1 Ingestion & Profiling batch
    m1_batch_id = "M1-PROFILING"
    if dq_profiling_json and dq_profiling_json.get("generated_at"):
        ts_compact = str(dq_profiling_json["generated_at"]).replace("-", "").replace(":", "").replace("T", "-")[:15]
        m1_batch_id = f"M1-DQ-{ts_compact}"

    if dq_summary is not None and not dq_summary.empty:
        for _, r in dq_summary.iterrows():
            ds_name = str(r["dataset"])
            spec = specs.get(ds_name, {})
            src_cnt = int(r["raw_rows"])
            clean_cnt = int(r["clean_rows"])
            corr_cnt = int(r["corrected_rows"])
            rej_cnt = int(r["quarantined_rows"])
            dup_cnt = int(r["exact_duplicates_raw"])
            validity = round((clean_cnt / src_cnt) * 100.0, 2) if src_cnt > 0 else None

            raw_df = raw_map.get(ds_name, pd.DataFrame())
            if not raw_df.empty:
                dims = _measure_raw_dimensions(ds_name, raw_df, clean_tables, spec)
                unavailable_note = (
                    "referential_integrity N/A (root table, no FKs)"
                    if dims["referential_integrity_pct"] is None
                    else ""
                )
            else:
                dims = {"completeness_pct": None, "uniqueness_pct": None, "referential_integrity_pct": None}
                unavailable_note = "raw source CSV unavailable for field-level profiling"

            all_dims = {
                "completeness_pct": dims["completeness_pct"],
                "validity_pct": validity,
                "uniqueness_pct": dims["uniqueness_pct"],
                "referential_integrity_pct": dims["referential_integrity_pct"],
            }
            overall, formula_note = _weighted_score(all_dims)

            rows.append(
                {
                    "source_stage": "M1_INGESTION_DQ",
                    "batch_id": m1_batch_id,
                    "load_type": "PROFILING_AND_DQ",
                    "dataset_name": ds_name,
                    "source_count": src_cnt,
                    "accepted_count": clean_cnt,
                    "rejected_count": rej_cnt,
                    "duplicate_count": dup_cnt,
                    "corrected_count": corr_cnt,
                    "loaded_count": clean_cnt,
                    "failed_count": 0,
                    "completeness_pct": dims["completeness_pct"],
                    "validity_pct": validity,
                    "uniqueness_pct": dims["uniqueness_pct"],
                    "referential_integrity_pct": dims["referential_integrity_pct"],
                    "overall_quality_score": overall,
                    "score_formula_note": formula_note,
                    "unavailable_dimensions_note": unavailable_note,
                    "processing_status": "SUCCESS" if rej_cnt >= 0 else "UNKNOWN",
                }
            )

    # 2. Member 3 ETL Run-Control batches
    if etl_runs is not None and not etl_runs.empty:
        # Precompute clean-table field metrics once per dataset (current warehouse state)
        clean_dim_cache: dict[str, dict[str, float | None]] = {
            ds_name: _measure_clean_dimensions(clean_tables.get(ds_name, pd.DataFrame()), clean_tables, specs.get(ds_name, {}))
            for ds_name in clean_tables
        }

        for _, r in etl_runs.iterrows():
            ds_name = str(r.get("dataset_name", ""))
            src_cnt = int(pd.to_numeric(r.get("source_record_count", 0), errors="coerce") or 0)
            ins_cnt = int(pd.to_numeric(r.get("inserted_count", 0), errors="coerce") or 0)
            upd_cnt = int(pd.to_numeric(r.get("updated_count", 0), errors="coerce") or 0)
            unchg_cnt = int(pd.to_numeric(r.get("unchanged_count", 0), errors="coerce") or 0) if "unchanged_count" in r.index else 0
            rej_cnt = int(pd.to_numeric(r.get("rejected_count", 0), errors="coerce") or 0)
            fail_cnt = int(pd.to_numeric(r.get("failed_count", 0), errors="coerce") or 0)
            accepted = max(src_cnt - rej_cnt - fail_cnt, 0)
            loaded = ins_cnt + upd_cnt + unchg_cnt
            validity = round((accepted / src_cnt) * 100.0, 2) if src_cnt > 0 else None

            # Use live staging dimensions for completeness/uniqueness/RI
            dims = clean_dim_cache.get(
                ds_name,
                {"completeness_pct": None, "uniqueness_pct": None, "referential_integrity_pct": None},
            )
            notes: list[str] = []
            if dims["referential_integrity_pct"] is None:
                notes.append("referential_integrity N/A (root table, no FKs)")
            if str(r.get("load_type", "")).upper() != "PROFILING_AND_DQ":
                notes.append("duplicate/corrected counts not separately logged in etl_run_control")

            all_dims = {
                "completeness_pct": dims["completeness_pct"],
                "validity_pct": validity,
                "uniqueness_pct": dims["uniqueness_pct"],
                "referential_integrity_pct": dims["referential_integrity_pct"],
            }
            overall, formula_note = _weighted_score(all_dims)

            rows.append(
                {
                    "source_stage": "M3_ETL_LOAD",
                    "batch_id": str(r.get("batch_id", "")),
                    "load_type": str(r.get("load_type", "")),
                    "dataset_name": ds_name,
                    "source_count": src_cnt,
                    "accepted_count": accepted,
                    "rejected_count": rej_cnt,
                    "duplicate_count": np.nan,  # Not tracked separately in etl_run_control
                    "corrected_count": np.nan,  # Not tracked separately in etl_run_control
                    "loaded_count": loaded,
                    "failed_count": fail_cnt,
                    "completeness_pct": dims["completeness_pct"],
                    "validity_pct": validity,
                    "uniqueness_pct": dims["uniqueness_pct"],
                    "referential_integrity_pct": dims["referential_integrity_pct"],
                    "overall_quality_score": overall,
                    "score_formula_note": formula_note,
                    "unavailable_dimensions_note": "; ".join(notes),
                    "processing_status": str(r.get("run_status", "UNKNOWN")),
                }
            )

    return pd.DataFrame(rows)


def summarize_data_quality(
    scorecard: pd.DataFrame,
    quarantine_tables: dict[str, pd.DataFrame] | None = None,
) -> dict[str, Any]:
    """Summarize headline DQ KPIs separating M1 raw profiling vs M3 warehouse load."""
    if scorecard is None or scorecard.empty:
        return {
            "available": False,
            "m1_source_records": 0,
            "m1_accepted_records": 0,
            "m1_rejected_records": 0,
            "m1_duplicate_records": 0,
            "m1_corrected_records": 0,
            "m1_overall_score": None,
            "m1_pass_rate_pct": None,
            "m3_batches_count": 0,
            "m3_latest_batch_id": None,
            "m3_latest_batch_status": None,
            "m3_latest_source_records": 0,
            "m3_latest_loaded_records": 0,
            "m3_latest_rejected_records": 0,
            "m3_overall_score": None,
            "overall_quality_score": None,
        }

    m1 = scorecard[scorecard["source_stage"] == "M1_INGESTION_DQ"]
    m3 = scorecard[scorecard["source_stage"] == "M3_ETL_LOAD"]

    m1_src = int(m1["source_count"].sum()) if not m1.empty else 0
    m1_acc = int(m1["accepted_count"].sum()) if not m1.empty else 0
    m1_rej = int(m1["rejected_count"].sum()) if not m1.empty else 0
    m1_dup = int(m1["duplicate_count"].fillna(0).sum()) if not m1.empty else 0
    m1_corr = int(m1["corrected_count"].fillna(0).sum()) if not m1.empty else 0
    m1_score = round(float(m1["overall_quality_score"].dropna().mean()), 2) if not m1.empty and m1["overall_quality_score"].notna().any() else None
    m1_pass = round((m1_acc / m1_src) * 100.0, 2) if m1_src > 0 else None

    m3_batches = int(m3["batch_id"].nunique()) if not m3.empty else 0
    m3_score = round(float(m3["overall_quality_score"].dropna().mean()), 2) if not m3.empty and m3["overall_quality_score"].notna().any() else None

    latest_batch_id: str | None = None
    latest_status: str | None = None
    latest_src = 0
    latest_loaded = 0
    latest_rej = 0
    if not m3.empty:
        latest_batch_id = str(m3.iloc[0]["batch_id"])
        lb = m3[m3["batch_id"] == latest_batch_id]
        statuses = set(lb["processing_status"].astype(str).str.upper())
        latest_status = "SUCCESS" if statuses == {"SUCCESS"} else ", ".join(sorted(statuses))
        latest_src = int(lb["source_count"].sum())
        latest_loaded = int(lb["loaded_count"].sum())
        latest_rej = int(lb["rejected_count"].sum())

    quarantine_total = (
        sum(len(df) for df in (quarantine_tables or {}).values() if df is not None)
        if quarantine_tables
        else m1_rej
    )

    return {
        "available": True,
        "m1_source_records": m1_src,
        "m1_accepted_records": m1_acc,
        "m1_rejected_records": m1_rej,
        "m1_duplicate_records": m1_dup,
        "m1_corrected_records": m1_corr,
        "m1_overall_score": m1_score,
        "m1_pass_rate_pct": m1_pass,
        "quarantine_rows_total": int(quarantine_total),
        "m3_batches_count": m3_batches,
        "m3_latest_batch_id": latest_batch_id,
        "m3_latest_batch_status": latest_status,
        "m3_latest_source_records": latest_src,
        "m3_latest_loaded_records": latest_loaded,
        "m3_latest_rejected_records": latest_rej,
        "m3_overall_score": m3_score,
        # Headline score reflects M1 raw-to-clean quality (true ingestion DQ) when available
        "overall_quality_score": m1_score if m1_score is not None else m3_score,
    }


def extract_rejection_reasons(quarantine_tables: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Aggregate quarantine rejection reasons across all datasets."""
    rows: list[dict[str, Any]] = []
    for ds_name, df in (quarantine_tables or {}).items():
        if df is None or df.empty or "rejection_reason" not in df.columns:
            continue
        for raw_reason in df["rejection_reason"].dropna().astype(str):
            for token in [t.strip() for t in raw_reason.split(";") if t.strip()]:
                category = token.split(":", 1)[0]
                rows.append({"dataset_name": ds_name, "reason": token, "category": category})
    if not rows:
        return pd.DataFrame(columns=["dataset_name", "category", "count"])
    res = pd.DataFrame(rows)
    return (
        res.groupby(["dataset_name", "category"], as_index=False)
        .size()
        .rename(columns={"size": "count"})
        .sort_values("count", ascending=False)
        .reset_index(drop=True)
    )
