"""Automated tests for Mission G – Data Quality Scorecards."""

from __future__ import annotations

import pandas as pd

from src.analytics.data_quality import (
    _weighted_score,
    build_data_quality_scorecard,
    extract_rejection_reasons,
    summarize_data_quality,
)
from src.analytics.database import load_analytics_bundle


def test_weighted_score_renormalizes_missing_dimensions() -> None:
    # All 4 present: 100*0.25 + 80*0.35 + 90*0.20 + 100*0.20 = 25+28+18+20 = 91.0
    score, note = _weighted_score(
        {
            "completeness_pct": 100.0,
            "validity_pct": 80.0,
            "uniqueness_pct": 90.0,
            "referential_integrity_pct": 100.0,
        }
    )
    assert score == 91.0
    assert "all_4_dimensions" in note

    # Root table missing RI: re-normalized over 0.80 weight
    score_root, note_root = _weighted_score(
        {
            "completeness_pct": 100.0,
            "validity_pct": 80.0,
            "uniqueness_pct": 100.0,
            "referential_integrity_pct": None,
        }
    )
    expected = round((100 * 0.25 + 80 * 0.35 + 100 * 0.20) / 0.80, 2)
    assert score_root == expected
    assert "referential_integrity" in note_root


def test_real_dataset_dq_scorecard() -> None:
    bundle = load_analytics_bundle(prefer_live_db=False)
    sc = build_data_quality_scorecard(
        clean_tables=bundle.tables,
        raw_tables=bundle.raw_tables,
        dq_summary=bundle.dq_summary,
        etl_runs=bundle.etl_runs,
        dq_profiling_json=bundle.dq_profiling_json,
    )
    summary = summarize_data_quality(sc, bundle.quarantine_tables)
    assert summary["m1_source_records"] == 1981
    assert summary["m1_accepted_records"] == 1938
    assert summary["m1_rejected_records"] == 43
    assert summary["m3_batches_count"] == 3
    assert summary["m3_latest_batch_status"] == "SUCCESS"

    # Root tables must explicitly leave referential_integrity_pct as NaN (not fabricated 100%)
    m1_pat = sc[(sc["source_stage"] == "M1_INGESTION_DQ") & (sc["dataset_name"] == "patient_master")].iloc[0]
    assert pd.isna(m1_pat["referential_integrity_pct"])
    assert "root table" in str(m1_pat["unavailable_dimensions_note"])

    reasons = extract_rejection_reasons(bundle.quarantine_tables)
    assert not reasons.empty
    assert int(reasons["count"].sum()) >= 43
