"""Automated tests for KPI calculations, SQLite warehouse integration, and dashboard loading."""

from __future__ import annotations

from pathlib import Path

from src.analytics.database import (
    AnalyticsDBConfig,
    AnalyticsDatabaseManager,
    load_analytics_bundle,
    seed_sqlite_from_clean_csvs,
)
from src.analytics.kpi_calculations import (
    KPI_REGISTRY,
    compute_executive_kpis,
    get_kpi_definitions_dataframe,
)


def test_kpi_registry_traceability_completeness() -> None:
    df = get_kpi_definitions_dataframe()
    assert len(df) >= 10
    required_cols = {
        "kpi_id",
        "name",
        "business_meaning",
        "formula",
        "source_tables",
        "sql_reference",
        "refresh_frequency",
        "limitations",
    }
    assert required_cols.issubset(set(df.columns))
    for item in KPI_REGISTRY:
        assert item["formula"].strip()
        assert item["sql_reference"].strip()


def test_executive_kpis_and_sqlite_roundtrip(tmp_path: Path) -> None:
    # Seed isolated SQLite DB from actual clean CSVs (never touches MySQL)
    sqlite_file = tmp_path / "analytics_test.db"
    seed_sqlite_from_clean_csvs(sqlite_file)

    cfg = AnalyticsDBConfig(dialect="sqlite", sqlite_path=str(sqlite_file))
    bundle = load_analytics_bundle(prefer_live_db=True, db_config=cfg)
    assert bundle.source_meta["is_live_db"] is True
    assert bundle.source_meta["mode"] == "sqlite"

    kpis = compute_executive_kpis(bundle)
    assert kpis["canonical_patients"] == 180
    assert kpis["appointments"]["total_appointments"] == 320
    assert kpis["total_visits"] == 260
    assert kpis["waiting_time"]["metric_basis"] == "appointment_to_visit_proxy"
    assert kpis["billing"]["total_billed_amount"] == 923033.71
    assert kpis["billing"]["total_successful_payments"] == 492548.72
    assert kpis["pharmacy"]["dispensing_completion_rate_pct"] == 67.39
    assert kpis["data_quality"]["m1_rejected_records"] == 43
    assert kpis["freshness"]["is_live_db"] is True

    # Verify parameterized SQL query execution on SQLite staging warehouse
    mgr = AnalyticsDatabaseManager(cfg)
    try:
        df = mgr.execute_query(
            """
            SELECT COUNT(DISTINCT COALESCE(canonical_patient_id, patient_id)) AS canon_patients
            FROM stg_patient
            WHERE status = :st
            """,
            params={"st": "Active"},
        )
        assert int(df.iloc[0]["canon_patients"]) > 0

        # Query 10 logic: successful payment collections only
        pay_df = mgr.execute_query(
            """
            SELECT ROUND(SUM(amount_paid), 2) AS collected
            FROM stg_payment
            WHERE UPPER(status) IN ('COMPLETED', 'SUCCESS', 'SUCCESSFUL')
            """
        )
        assert float(pay_df.iloc[0]["collected"]) == 492548.72
    finally:
        mgr.dispose()


def test_offline_fallback_handles_invalid_db_gracefully() -> None:
    bad_cfg = AnalyticsDBConfig(dialect="mysql", host="127.0.0.1", port=3306, user="", password="")
    bundle = load_analytics_bundle(prefer_live_db=True, db_config=bad_cfg)
    assert bundle.source_meta["is_live_db"] is False
    assert bundle.source_meta["mode"] == "csv_offline"
    assert "DB_USER" in str(bundle.source_meta["fallback_reason"])
    assert len(bundle.tables["patient_master"]) == 198
