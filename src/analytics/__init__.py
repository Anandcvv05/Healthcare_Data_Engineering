"""Member 4 – Healthcare Operations & Patient Journey Analytics Package.

Submodules are imported lazily or directly (e.g.
`from src.analytics.patient_journey import build_patient_journey_detail`) so
CLI execution via `python -m src.analytics.patient_journey` runs cleanly
without RuntimeWarning.
"""

__all__ = [
    "billing_reconciliation",
    "data_quality",
    "database",
    "department_analytics",
    "kpi_calculations",
    "laboratory_analytics",
    "operational_metrics",
    "patient_journey",
    "pharmacy_reconciliation",
]
