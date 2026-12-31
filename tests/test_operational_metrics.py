"""Automated tests for Mission F – Operational & Laboratory Metrics."""

from __future__ import annotations

import pandas as pd

from src.analytics.database import load_analytics_bundle
from src.analytics.department_analytics import (
    build_department_daily_metrics,
    build_department_scorecard,
)
from src.analytics.laboratory_analytics import (
    analyze_laboratory,
    build_lab_tat_by_department,
    find_unmatched_lab_orders,
)
from src.analytics.operational_metrics import (
    compute_appointment_metrics,
    compute_consultation_duration_metrics,
    compute_inpatient_los_metrics,
    compute_waiting_time_metrics,
)


def test_appointment_metrics_and_division_by_zero() -> None:
    empty_res = compute_appointment_metrics(pd.DataFrame(), pd.DataFrame())
    assert empty_res["total_appointments"] == 0
    assert empty_res["completion_rate_pct"] is None

    apt = pd.DataFrame(
        [
            {"appointment_id": "A1", "status": "Completed"},
            {"appointment_id": "A2", "status": "No-Show"},
            {"appointment_id": "A3", "status": "Cancelled"},
            {"appointment_id": "A4", "status": "Scheduled"},
        ]
    )
    vis = pd.DataFrame([{"visit_id": "V1", "appointment_id": "A1"}])
    res = compute_appointment_metrics(apt, vis)
    assert res["completion_rate_pct"] == 25.0
    assert res["no_show_rate_pct"] == 25.0
    assert res["conversion_rate_pct"] == 25.0


def test_waiting_time_excludes_negative_and_supports_both_schemas() -> None:
    # Proxy mode (stg_visit + stg_appointment)
    apt = pd.DataFrame(
        [
            {"appointment_id": "A1", "appointment_datetime": "2024-01-01 10:00:00"},
            {"appointment_id": "A2", "appointment_datetime": "2024-01-01 11:00:00"},
            {"appointment_id": "A3", "appointment_datetime": None},
        ]
    )
    vis = pd.DataFrame(
        [
            {"visit_id": "V1", "appointment_id": "A1", "visit_datetime": "2024-01-01 10:30:00"},
            {"visit_id": "V2", "appointment_id": "A2", "visit_datetime": "2024-01-01 10:45:00"},  # negative -15 min
            {"visit_id": "V3", "appointment_id": "A3", "visit_datetime": "2024-01-01 12:00:00"},  # missing apt dt
        ]
    )
    summary, _ = compute_waiting_time_metrics(vis, apt)
    assert summary["metric_basis"] == "appointment_to_visit_proxy"
    assert summary["valid_count"] == 1
    assert summary["excluded_negative_count"] == 1
    assert summary["missing_count"] == 1
    assert summary["avg_wait_minutes"] == 30.0

    # Target Member 2 schema (checkin_time + consultation_start)
    vis_m2 = pd.DataFrame(
        [{"visit_id": "V1", "checkin_time": "2024-01-01 09:50:00", "consultation_start": "2024-01-01 10:10:00"}]
    )
    s2, _ = compute_waiting_time_metrics(vis_m2)
    assert s2["metric_basis"] == "checkin_to_consultation_start"
    assert s2["avg_wait_minutes"] == 20.0


def test_consultation_duration_and_los_exclude_invalid() -> None:
    vis = pd.DataFrame(
        [
            {"visit_id": "V1", "consultation_minutes": 40},
            {"visit_id": "V2", "consultation_minutes": -5},
            {"visit_id": "V3", "consultation_minutes": 0},
            {"visit_id": "V4", "consultation_minutes": None},
        ]
    )
    cs, _ = compute_consultation_duration_metrics(vis)
    assert cs["valid_count"] == 1
    assert cs["excluded_invalid_count"] == 2
    assert cs["missing_count"] == 1
    assert cs["avg_consultation_minutes"] == 40.0

    adm = pd.DataFrame(
        [
            {"admission_id": "AD1", "admission_datetime": "2024-01-01 00:00:00", "discharge_datetime": "2024-01-03 00:00:00", "status": "Discharged"},
            {"admission_id": "AD2", "admission_datetime": "2024-01-05 00:00:00", "discharge_datetime": "2024-01-04 00:00:00", "status": "Discharged"},
            {"admission_id": "AD3", "admission_datetime": "2024-01-06 00:00:00", "discharge_datetime": None, "status": "Admitted"},
        ]
    )
    ls, _ = compute_inpatient_los_metrics(adm)
    assert ls["valid_los_count"] == 1
    assert ls["excluded_negative_count"] == 1
    assert ls["active_admitted_count"] == 1
    assert ls["avg_los_days"] == 2.0


def test_laboratory_tat_and_unmatched() -> None:
    labs = pd.DataFrame(
        [
            {"lab_order_id": "L1", "visit_id": "V1", "patient_id": "P1", "department_id": "D1", "test_name": "CBC", "test_category": "Hem", "order_datetime": "2024-01-01 00:00:00", "result_datetime": "2024-01-01 12:00:00", "status": "Completed"},
            {"lab_order_id": "L2", "visit_id": "V_MISS", "patient_id": "P1", "department_id": "D1", "test_name": "CBC", "test_category": "Hem", "order_datetime": "2024-01-01 00:00:00", "result_datetime": "2024-01-02 12:00:00", "status": "Completed"},
            {"lab_order_id": "L3", "visit_id": "V1", "patient_id": "P1", "department_id": "D1", "test_name": "ECG", "test_category": "Card", "order_datetime": "2024-01-01 10:00:00", "result_datetime": "2024-01-01 08:00:00", "status": "Completed"},  # negative TAT
        ]
    )
    vis = pd.DataFrame([{"visit_id": "V1"}])
    pat = pd.DataFrame([{"patient_id": "P1"}])
    res = analyze_laboratory(labs, visits=vis, patients=pat, sla_hours=24.0)
    assert res["excluded_negative_tat_count"] == 1
    assert res["avg_tat_hours"] == 24.0  # mean(12, 36)
    assert res["delayed_completed_count"] == 1
    assert res["unmatched_orders_count"] == 1
    assert len(find_unmatched_lab_orders(labs, vis, pat)) == 1
    assert not build_lab_tat_by_department(labs).empty


def test_real_dataset_department_analytics() -> None:
    bundle = load_analytics_bundle(prefer_live_db=False)
    score = build_department_scorecard(bundle.tables)
    daily = build_department_daily_metrics(bundle.tables)
    assert len(score) == 10
    assert int(score["total_visits"].sum()) == 260
    assert round(score["total_billed_net"].sum(), 2) == 923033.71
    assert not daily.empty
    assert int(daily["visits"].sum()) == 260
