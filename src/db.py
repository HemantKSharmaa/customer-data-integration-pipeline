"""MySQL database helper with exponential-backoff retry handling."""

from __future__ import annotations


import logging
import time
from typing import Callable, TypeVar

from src.config import DatabaseConfig, RetryConfig

logger = logging.getLogger(__name__)
T = TypeVar("T")

try:
    import mysql.connector
    from mysql.connector import Error as MySQLError
except ImportError:
    mysql = None
    MySQLError = Exception

# Transient MySQL error codes worth retrying (connection loss, deadlocks, lock timeouts)
RETRYABLE_MYSQL_ERRNOS = {1205, 1213, 2003, 2006, 2013}


def is_retryable_error(exc: Exception) -> bool:
    """Return True if the exception looks like a transient DB error."""
    errno = getattr(exc, "errno", None)
    return errno in RETRYABLE_MYSQL_ERRNOS or isinstance(exc, (ConnectionError, TimeoutError))


def run_with_retry(
    operation: Callable[[], T],
    retry_cfg: RetryConfig,
    label: str = "database operation",
) -> T:
    """Execute a callable with exponential backoff on transient failures."""
    last_exc: Exception | None = None
    for attempt in range(1, retry_cfg.max_retries + 1):
        try:
            return operation()
        except Exception as exc:
            last_exc = exc
            if not is_retryable_error(exc) or attempt == retry_cfg.max_retries:
                logger.error("%s failed permanently on attempt %d/%d: %s", label, attempt, retry_cfg.max_retries, exc)
                raise
            delay = retry_cfg.base_delay_seconds * (2 ** (attempt - 1))
            logger.warning(
                "%s failed (attempt %d/%d): %s — retrying in %.1fs",
                label,
                attempt,
                retry_cfg.max_retries,
                exc,
                delay,
            )
            time.sleep(delay)
    raise RuntimeError(f"{label} failed after {retry_cfg.max_retries} attempts") from last_exc


def get_connection(db_cfg: DatabaseConfig, retry_cfg: RetryConfig):
    """Open a MySQL connection with retry handling."""
    if mysql is None:
        raise RuntimeError(
            "mysql-connector-python is not installed. Run: pip install -r requirements.txt"
        )

    def _connect():
        return mysql.connector.connect(
            host=db_cfg.host,
            port=db_cfg.port,
            database=db_cfg.database,
            user=db_cfg.user,
            password=db_cfg.password,
            autocommit=False,
        )

    return run_with_retry(_connect, retry_cfg, label="MySQL connect")
