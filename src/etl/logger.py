"""
Structured logging utility with secret redaction and ETL context fields.

Writes readable rotating log files under logs/ and mirrors concise status
messages to the console while ensuring passwords or connection secrets
never appear in logs.
"""

from __future__ import annotations

import logging
import os
import re
from datetime import datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Iterable


_SECRET_PATTERNS = [
    re.compile(r"(password\s*[:=]\s*)([^\s,;'\"]+)", re.IGNORECASE),
    re.compile(r"(pwd\s*[:=]\s*)([^\s,;'\"]+)", re.IGNORECASE),
    re.compile(r"(mysql\+mysqlconnector://[^:/\s]+:)([^@\s]+)(@)", re.IGNORECASE),
    re.compile(r"(mysql://[^:/\s]+:)([^@\s]+)(@)", re.IGNORECASE),
]


def redact_secrets(text: str, extra_secrets: Iterable[str] | None = None) -> str:
    """Mask sensitive credentials in any log message or error string."""
    if not text:
        return text
    sanitized = str(text)
    for secret in extra_secrets or ():
        if secret and len(secret) >= 2:
            sanitized = sanitized.replace(secret, "***REDACTED***")
    for pattern in _SECRET_PATTERNS:
        if pattern.groups == 3:
            sanitized = pattern.sub(r"\1***REDACTED***\3", sanitized)
        else:
            sanitized = pattern.sub(r"\1***REDACTED***", sanitized)
    return sanitized


class SecretRedactionFilter(logging.Filter):
    """Logging filter that strips passwords/tokens from emitted records."""

    def __init__(self, extra_secrets: Iterable[str] | None = None) -> None:
        super().__init__()
        self.extra_secrets = tuple(s for s in (extra_secrets or ()) if s)

    def add_secret(self, value: str | None) -> None:
        if value and value not in self.extra_secrets:
            self.extra_secrets = (*self.extra_secrets, value)

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            rendered = record.getMessage()
            clean_msg = redact_secrets(rendered, self.extra_secrets)
            if clean_msg != rendered:
                record.msg = clean_msg
                record.args = ()
        except Exception:
            pass
        if record.exc_info and record.exc_text:
            record.exc_text = redact_secrets(record.exc_text, self.extra_secrets)
        return True


class ETLContextFilter(logging.Filter):
    """Inject default batch_id, run_id, and dataset fields onto every record."""

    def __init__(
        self,
        batch_id: str = "-",
        run_id: str = "-",
        dataset: str = "-",
    ) -> None:
        super().__init__()
        self.batch_id = batch_id
        self.run_id = run_id
        self.dataset = dataset

    def filter(self, record: logging.LogRecord) -> bool:
        if not hasattr(record, "batch_id"):
            record.batch_id = self.batch_id
        if not hasattr(record, "run_id"):
            record.run_id = self.run_id
        if not hasattr(record, "dataset"):
            record.dataset = self.dataset
        return True


class ETLContextAdapter(logging.LoggerAdapter):
    """LoggerAdapter carrying batch_id, run_id, and dataset_name."""

    def process(self, msg, kwargs):
        extra = dict(self.extra)
        if "extra" in kwargs and isinstance(kwargs["extra"], dict):
            extra.update(kwargs["extra"])
        kwargs["extra"] = extra
        return msg, kwargs


def _collect_env_secrets() -> list[str]:
    secrets = []
    for key in ("DB_PASSWORD", "MYSQL_PWD", "MYSQL_PASSWORD"):
        val = os.getenv(key)
        if val:
            secrets.append(val)
    return secrets


def setup_logger(
    name: str = "healthcare_etl",
    logs_dir: str | Path = "logs",
    level: str = "INFO",
    console: bool = True,
    file_prefix: str = "etl_pipeline",
    max_bytes: int = 5 * 1024 * 1024,
    backup_count: int = 5,
    extra_secrets: Iterable[str] | None = None,
) -> logging.Logger:
    """Configure and return a rotating file + console logger."""
    logger = logging.getLogger(name)
    numeric_level = getattr(logging, level.upper(), logging.INFO)
    logger.setLevel(numeric_level)
    logger.propagate = False

    # Avoid duplicate handlers if setup_logger is called repeatedly
    if logger.handlers:
        for handler in logger.handlers:
            handler.setLevel(numeric_level)
        return logger

    logs_path = Path(logs_dir)
    logs_path.mkdir(parents=True, exist_ok=True)
    log_date = datetime.now().strftime("%Y%m%d")
    log_file = logs_path / f"{file_prefix}_{log_date}.log"

    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | batch=%(batch_id)s | run=%(run_id)s | dataset=%(dataset)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    all_secrets = list(extra_secrets or ()) + _collect_env_secrets()
    ctx_filter = ETLContextFilter()
    secret_filter = SecretRedactionFilter(all_secrets)

    file_handler = RotatingFileHandler(
        log_file,
        maxBytes=max_bytes,
        backupCount=backup_count,
        encoding="utf-8",
    )
    file_handler.setLevel(numeric_level)
    file_handler.setFormatter(formatter)
    file_handler.addFilter(ctx_filter)
    file_handler.addFilter(secret_filter)
    logger.addHandler(file_handler)

    if console:
        console_handler = logging.StreamHandler()
        console_handler.setLevel(numeric_level)
        console_handler.setFormatter(formatter)
        console_handler.addFilter(ctx_filter)
        console_handler.addFilter(secret_filter)
        logger.addHandler(console_handler)

    return logger


def with_context(
    logger: logging.Logger | logging.LoggerAdapter,
    batch_id: str = "-",
    run_id: str = "-",
    dataset: str = "-",
) -> ETLContextAdapter:
    """Wrap a logger with batch/run/dataset context for structured tracking."""
    base_logger = logger.logger if isinstance(logger, logging.LoggerAdapter) else logger
    return ETLContextAdapter(
        base_logger,
        {"batch_id": batch_id, "run_id": run_id, "dataset": dataset},
    )


def register_secret(logger: logging.Logger | logging.LoggerAdapter, secret: str | None) -> None:
    """Register an additional secret string to redact from all handlers."""
    if not secret:
        return
    base_logger = logger.logger if isinstance(logger, logging.LoggerAdapter) else logger
    for handler in base_logger.handlers:
        for flt in handler.filters:
            if isinstance(flt, SecretRedactionFilter):
                flt.add_secret(secret)
