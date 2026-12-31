"""
Member 3 - Mission D: Healthcare Data Engineering ETL Package.

Provides a modular, idempotent, restartable Python ETL framework supporting:
- Automated CSV discovery and extraction
- Schema standardization, validation, and rejection tracking
- SQLAlchemy + MySQL Connector database pooling and transactions
- Full-load and hybrid incremental loading (watermark + SHA-256 record_hash)
- Persistent run control (etl_run_control) and watermark state (etl_watermarks)
- Structured logging with credential redaction
"""

__all__ = [
    "config",
    "logger",
    "database",
    "extract",
    "validation",
    "transform",
    "watermark",
    "run_control",
    "incremental",
    "load",
    "pipeline",
]

__version__ = "1.0.0"
