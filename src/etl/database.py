"""
SQLAlchemy + MySQL Connector database manager with pooling, transactions,
safe schema initialization, and credential-redacted error reporting.

Supports:
- Primary target: MySQL 8.0+ via mysql+mysqlconnector:// with QueuePool
- Isolated test/demo target: SQLite via sqlite:/// (used by automated tests
  and offline demos without touching any team MySQL database)
"""

from __future__ import annotations

import logging
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from sqlalchemy import (
    BigInteger,
    Column,
    Date,
    DateTime,
    Engine,
    Index,
    Integer,
    MetaData,
    Numeric,
    String,
    Table,
    Text,
    create_engine,
    inspect,
    text,
)
from sqlalchemy.engine import Connection, URL
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.pool import StaticPool

from src.etl.config import DatabaseSettings
from src.etl.logger import redact_secrets


class DatabaseConnectionError(RuntimeError):
    """Raised when the ETL pipeline cannot establish or verify a DB connection."""


def build_etl_metadata(
    run_control_table: str = "etl_run_control",
    watermarks_table: str = "etl_watermarks",
    rejected_table: str = "etl_rejected_records",
) -> MetaData:
    """Define ETL control, staging, and rejection tables in SQLAlchemy Core."""
    meta = MetaData()

    # 1. ETL Run Control Table
    Table(
        run_control_table,
        meta,
        Column("run_id", String(64), primary_key=True, nullable=False),
        Column("batch_id", String(64), nullable=False),
        Column("dataset_name", String(100), nullable=False),
        Column("load_type", String(20), nullable=False),
        Column("start_time", DateTime, nullable=False),
        Column("end_time", DateTime, nullable=True),
        Column("run_status", String(30), nullable=False),
        Column("source_record_count", Integer, nullable=False, default=0),
        Column("inserted_count", Integer, nullable=False, default=0),
        Column("updated_count", Integer, nullable=False, default=0),
        Column("rejected_count", Integer, nullable=False, default=0),
        Column("failed_count", Integer, nullable=False, default=0),
        Column("watermark_start", String(64), nullable=True),
        Column("watermark_end", String(64), nullable=True),
        Column("error_message", Text, nullable=True),
        Column("source_file", String(255), nullable=True),
        Column("duration_seconds", Numeric(10, 3), nullable=True),
        Index(f"idx_{run_control_table}_batch", "batch_id"),
        Index(f"idx_{run_control_table}_dataset_status", "dataset_name", "run_status"),
        Index(f"idx_{run_control_table}_start_time", "start_time"),
    )

    # 2. Persistent Watermark Table
    Table(
        watermarks_table,
        meta,
        Column("dataset_name", String(100), primary_key=True, nullable=False),
        Column("watermark_column", String(100), nullable=False),
        Column("last_watermark_value", String(64), nullable=True),
        Column("last_successful_run_id", String(64), nullable=True),
        Column("last_batch_id", String(64), nullable=True),
        Column("strategy", String(64), nullable=False, default="hybrid_watermark_and_hash"),
        Column("total_records_tracked", Integer, nullable=False, default=0),
        Column("updated_at", DateTime, nullable=False),
    )

    # 3. Rejected Records Audit Table
    Table(
        rejected_table,
        meta,
        Column(
            "rejection_id",
            BigInteger().with_variant(Integer, "sqlite"),
            primary_key=True,
            autoincrement=True,
        ),
        Column("run_id", String(64), nullable=False),
        Column("batch_id", String(64), nullable=False),
        Column("dataset_name", String(100), nullable=False),
        Column("source_file", String(255), nullable=True),
        Column("source_row_number", Integer, nullable=True),
        Column("business_key", String(100), nullable=True),
        Column("rejection_reason", Text, nullable=False),
        Column("raw_payload", Text, nullable=True),
        Column("rejected_at", DateTime, nullable=False),
        Index(f"idx_{rejected_table}_batch", "batch_id"),
        Index(f"idx_{rejected_table}_dataset", "dataset_name"),
        Index(f"idx_{rejected_table}_run", "run_id"),
    )

    # Shared ETL audit columns for all 10 staging tables
    def _audit_cols() -> list[Column]:
        return [
            Column("record_hash", String(64), nullable=False),
            Column("source_file", String(255), nullable=True),
            Column("etl_batch_id", String(64), nullable=True),
            Column("etl_run_id", String(64), nullable=True),
            Column("etl_loaded_at", DateTime, nullable=False),
            Column("etl_updated_at", DateTime, nullable=False),
        ]

    # 1. stg_department
    Table(
        "stg_department",
        meta,
        Column("department_id", String(32), primary_key=True, nullable=False),
        Column("department_name", String(150), nullable=True),
        Column("building_block", String(100), nullable=True),
        Column("head_of_department", String(150), nullable=True),
        Column("bed_capacity", Integer, nullable=True),
        Column("status", String(50), nullable=True),
        Column("created_date", Date, nullable=True),
        *_audit_cols(),
    )

    # 2. stg_patient
    Table(
        "stg_patient",
        meta,
        Column("patient_id", String(32), primary_key=True, nullable=False),
        Column("first_name", String(100), nullable=True),
        Column("last_name", String(100), nullable=True),
        Column("date_of_birth", Date, nullable=True),
        Column("gender", String(20), nullable=True),
        Column("phone_number", String(32), nullable=True),
        Column("email", String(150), nullable=True),
        Column("national_id", String(64), nullable=True),
        Column("city", String(100), nullable=True),
        Column("state", String(100), nullable=True),
        Column("blood_group", String(10), nullable=True),
        Column("insurance_provider", String(150), nullable=True),
        Column("status", String(50), nullable=True),
        Column("registered_date", Date, nullable=True),
        Column("canonical_patient_id", String(32), nullable=True),
        *_audit_cols(),
        Index("idx_stg_patient_canonical", "canonical_patient_id"),
    )

    # 3. stg_appointment
    Table(
        "stg_appointment",
        meta,
        Column("appointment_id", String(32), primary_key=True, nullable=False),
        Column("patient_id", String(32), nullable=False),
        Column("department_id", String(32), nullable=False),
        Column("doctor_id", String(32), nullable=True),
        Column("appointment_datetime", DateTime, nullable=True),
        Column("appointment_type", String(100), nullable=True),
        Column("status", String(50), nullable=True),
        Column("reason_for_visit", String(255), nullable=True),
        Column("canonical_patient_id", String(32), nullable=True),
        *_audit_cols(),
        Index("idx_stg_appt_dt", "appointment_datetime"),
        Index("idx_stg_appt_patient", "patient_id"),
    )

    # 4. stg_visit
    Table(
        "stg_visit",
        meta,
        Column("visit_id", String(32), primary_key=True, nullable=False),
        Column("appointment_id", String(32), nullable=False),
        Column("patient_id", String(32), nullable=False),
        Column("department_id", String(32), nullable=False),
        Column("doctor_id", String(32), nullable=True),
        Column("visit_datetime", DateTime, nullable=True),
        Column("visit_type", String(50), nullable=True),
        Column("diagnosis", String(255), nullable=True),
        Column("icd10_code", String(32), nullable=True),
        Column("consultation_minutes", Integer, nullable=True),
        Column("chief_complaint", String(255), nullable=True),
        Column("canonical_patient_id", String(32), nullable=True),
        *_audit_cols(),
        Index("idx_stg_visit_dt", "visit_datetime"),
        Index("idx_stg_visit_patient", "patient_id"),
    )

    # 5. stg_lab_order
    Table(
        "stg_lab_order",
        meta,
        Column("lab_order_id", String(32), primary_key=True, nullable=False),
        Column("visit_id", String(32), nullable=False),
        Column("patient_id", String(32), nullable=False),
        Column("department_id", String(32), nullable=False),
        Column("test_name", String(150), nullable=True),
        Column("test_category", String(100), nullable=True),
        Column("order_datetime", DateTime, nullable=True),
        Column("result_datetime", DateTime, nullable=True),
        Column("result_value", String(255), nullable=True),
        Column("status", String(50), nullable=True),
        Column("canonical_patient_id", String(32), nullable=True),
        *_audit_cols(),
        Index("idx_stg_lab_visit", "visit_id"),
    )

    # 6. stg_prescription
    Table(
        "stg_prescription",
        meta,
        Column("prescription_id", String(32), primary_key=True, nullable=False),
        Column("visit_id", String(32), nullable=False),
        Column("patient_id", String(32), nullable=False),
        Column("department_id", String(32), nullable=False),
        Column("medication_name", String(150), nullable=True),
        Column("dosage_form", String(100), nullable=True),
        Column("dosage_instructions", String(255), nullable=True),
        Column("quantity_prescribed", Integer, nullable=True),
        Column("duration_days", Integer, nullable=True),
        Column("prescribed_date", Date, nullable=True),
        Column("status", String(50), nullable=True),
        Column("canonical_patient_id", String(32), nullable=True),
        *_audit_cols(),
        Index("idx_stg_rx_visit", "visit_id"),
    )

    # 7. stg_pharmacy_dispensing
    Table(
        "stg_pharmacy_dispensing",
        meta,
        Column("dispense_id", String(32), primary_key=True, nullable=False),
        Column("prescription_id", String(32), nullable=False),
        Column("patient_id", String(32), nullable=False),
        Column("medication_name", String(150), nullable=True),
        Column("dispensed_datetime", DateTime, nullable=True),
        Column("quantity_dispensed", Integer, nullable=True),
        Column("unit_price", Numeric(12, 2), nullable=True),
        Column("total_cost", Numeric(12, 2), nullable=True),
        Column("pharmacist_id", String(32), nullable=True),
        Column("status", String(50), nullable=True),
        Column("canonical_patient_id", String(32), nullable=True),
        *_audit_cols(),
        Index("idx_stg_disp_rx", "prescription_id"),
    )

    # 8. stg_bill
    Table(
        "stg_bill",
        meta,
        Column("bill_id", String(32), primary_key=True, nullable=False),
        Column("visit_id", String(32), nullable=False),
        Column("patient_id", String(32), nullable=False),
        Column("department_id", String(32), nullable=False),
        Column("bill_date", Date, nullable=True),
        Column("consultation_fee", Numeric(12, 2), nullable=True),
        Column("lab_fee", Numeric(12, 2), nullable=True),
        Column("pharmacy_fee", Numeric(12, 2), nullable=True),
        Column("room_fee", Numeric(12, 2), nullable=True),
        Column("total_amount", Numeric(12, 2), nullable=True),
        Column("discount_amount", Numeric(12, 2), nullable=True),
        Column("net_amount", Numeric(12, 2), nullable=True),
        Column("status", String(50), nullable=True),
        Column("canonical_patient_id", String(32), nullable=True),
        *_audit_cols(),
        Index("idx_stg_bill_visit", "visit_id"),
    )

    # 9. stg_payment
    Table(
        "stg_payment",
        meta,
        Column("payment_id", String(32), primary_key=True, nullable=False),
        Column("bill_id", String(32), nullable=False),
        Column("patient_id", String(32), nullable=False),
        Column("payment_datetime", DateTime, nullable=True),
        Column("amount_paid", Numeric(12, 2), nullable=True),
        Column("payment_method", String(50), nullable=True),
        Column("transaction_ref", String(100), nullable=True),
        Column("status", String(50), nullable=True),
        Column("canonical_patient_id", String(32), nullable=True),
        *_audit_cols(),
        Index("idx_stg_pay_bill", "bill_id"),
    )

    # 10. stg_admission
    Table(
        "stg_admission",
        meta,
        Column("admission_id", String(32), primary_key=True, nullable=False),
        Column("visit_id", String(32), nullable=False),
        Column("patient_id", String(32), nullable=False),
        Column("department_id", String(32), nullable=False),
        Column("ward", String(100), nullable=True),
        Column("bed_number", String(50), nullable=True),
        Column("admission_type", String(50), nullable=True),
        Column("admission_datetime", DateTime, nullable=True),
        Column("discharge_datetime", DateTime, nullable=True),
        Column("discharge_summary", Text, nullable=True),
        Column("status", String(50), nullable=True),
        Column("canonical_patient_id", String(32), nullable=True),
        *_audit_cols(),
        Index("idx_stg_adm_visit", "visit_id"),
    )

    return meta


class DatabaseManager:
    """Reusable SQLAlchemy connection, pooling, and transaction manager."""

    def __init__(
        self,
        settings: DatabaseSettings,
        logger: logging.Logger | logging.LoggerAdapter | None = None,
    ) -> None:
        self.settings = settings
        self.logger = logger
        self._engine: Engine | None = None
        self.metadata = build_etl_metadata(
            run_control_table=settings.run_control_table,
            watermarks_table=settings.watermarks_table,
            rejected_table=settings.rejected_table,
        )

    @property
    def dialect_name(self) -> str:
        return self.settings.dialect

    def _build_engine(self) -> Engine:
        s = self.settings
        if s.dialect == "mysql":
            if not s.user:
                raise DatabaseConnectionError(
                    "DB_USER environment variable is required for MySQL connections. "
                    "Copy .env.example to .env and configure DB_HOST, DB_PORT, DB_USER, "
                    "DB_PASSWORD, and DB_NAME."
                )
            url = URL.create(
                drivername="mysql+mysqlconnector",
                username=s.user,
                password=s.password or None,
                host=s.host,
                port=s.port,
                database=s.database,
                query={"charset": "utf8mb4"},
            )
            return create_engine(
                url,
                pool_size=s.pool_size,
                max_overflow=s.max_overflow,
                pool_timeout=s.pool_timeout,
                pool_recycle=s.pool_recycle,
                pool_pre_ping=True,
                echo=s.echo_sql,
                future=True,
            )

        if s.dialect == "sqlite":
            if not s.sqlite_path or s.sqlite_path == ":memory:":
                return create_engine(
                    "sqlite:///:memory:",
                    connect_args={"check_same_thread": False},
                    poolclass=StaticPool,
                    echo=s.echo_sql,
                    future=True,
                )
            db_path = Path(s.sqlite_path)
            db_path.parent.mkdir(parents=True, exist_ok=True)
            return create_engine(
                f"sqlite:///{db_path.as_posix()}",
                connect_args={"check_same_thread": False},
                pool_pre_ping=True,
                echo=s.echo_sql,
                future=True,
            )

        raise DatabaseConnectionError(
            f"Unsupported DB_DIALECT '{s.dialect}'. Supported values: 'mysql', 'sqlite'."
        )

    @property
    def engine(self) -> Engine:
        if self._engine is None:
            self._engine = self._build_engine()
        return self._engine

    def sanitize_error(self, error: Exception | str) -> str:
        return redact_secrets(
            str(error),
            extra_secrets=[self.settings.password] if self.settings.password else None,
        )

    def test_connection(self) -> dict[str, Any]:
        """Verify connectivity with a lightweight SELECT 1 probe."""
        try:
            with self.engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            info = {"connected": True, **self.settings.safe_summary()}
            if self.logger:
                self.logger.info("Database connection verified: %s", self.settings.safe_summary())
            return info
        except (SQLAlchemyError, Exception) as exc:
            safe_msg = self.sanitize_error(exc)
            if self.logger:
                self.logger.error("Database connection failed: %s", safe_msg)
            raise DatabaseConnectionError(
                f"Failed to connect to database ({self.settings.safe_summary()}): {safe_msg}"
            ) from exc

    @contextmanager
    def transaction(self) -> Iterator[Connection]:
        """Provide a transactional SQLAlchemy connection with auto commit/rollback."""
        conn = self.engine.connect()
        trans = conn.begin()
        try:
            yield conn
            trans.commit()
        except Exception:
            trans.rollback()
            raise
        finally:
            conn.close()

    def ensure_schema(self) -> list[str]:
        """Create ETL control, watermark, rejection, and staging tables if absent."""
        try:
            self.metadata.create_all(self.engine)
            tables = sorted(inspect(self.engine).get_table_names())
            if self.logger:
                self.logger.info("Schema verified (%d tables available)", len(tables))
            return tables
        except SQLAlchemyError as exc:
            safe_msg = self.sanitize_error(exc)
            raise DatabaseConnectionError(f"Failed to initialize ETL schema: {safe_msg}") from exc

    def get_table(self, table_name: str) -> Table:
        if table_name not in self.metadata.tables:
            raise KeyError(f"Table '{table_name}' not registered in ETL metadata")
        return self.metadata.tables[table_name]

    def table_exists(self, table_name: str) -> bool:
        return inspect(self.engine).has_table(table_name)

    def get_table_columns(self, table_name: str) -> list[str]:
        if not self.table_exists(table_name):
            return []
        cols = inspect(self.engine).get_columns(table_name)
        return [c["name"] for c in cols]

    def get_row_count(self, table_name: str, conn: Connection | None = None) -> int:
        if not self.table_exists(table_name):
            return 0
        sql = text(f"SELECT COUNT(*) FROM {table_name}")
        if conn is not None:
            return int(conn.execute(sql).scalar_one())
        with self.engine.connect() as active_conn:
            return int(active_conn.execute(sql).scalar_one())

    def dispose(self) -> None:
        if self._engine is not None:
            self._engine.dispose()
            self._engine = None
