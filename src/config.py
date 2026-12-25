"""Environment-based configuration for the Customer Data Integration Pipeline."""

from __future__ import annotations


import os
from dataclasses import dataclass
from pathlib import Path

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    # python-dotenv is optional when environment variables are exported directly.
    pass

PROJECT_ROOT = Path(__file__).resolve().parent.parent
LOGS_DIR = PROJECT_ROOT / "logs"
REPORTS_DIR = PROJECT_ROOT / "reports"


@dataclass(frozen=True)
class DatabaseConfig:
    host: str = os.getenv("DB_HOST", "127.0.0.1")
    port: int = int(os.getenv("DB_PORT", "3306"))
    database: str = os.getenv("DB_NAME", "customer_pipeline")
    user: str = os.getenv("DB_USER", "root")
    password: str = os.getenv("DB_PASSWORD", "")


@dataclass(frozen=True)
class RetryConfig:
    max_retries: int = int(os.getenv("MAX_RETRIES", "3"))
    base_delay_seconds: float = float(os.getenv("RETRY_BASE_DELAY", "1.0"))
