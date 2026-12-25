"""Main CLI entrypoint for the Customer Data Integration Pipeline."""

from __future__ import annotations


import argparse
import json
import logging
from pathlib import Path
from typing import Any

from src.config import DatabaseConfig, LOGS_DIR, REPORTS_DIR, RetryConfig
from src.db import get_connection, run_with_retry
from src.ingest import compute_file_hash, load_records
from src.report import build_error_report, save_report
from src.validator import CleanCustomer, validate_record


def configure_logging() -> Path:
    """Configure console and file logging showing row-level failures."""
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    log_file = LOGS_DIR / "pipeline.log"

    root_logger = logging.getLogger()
    root_logger.setLevel(logging.INFO)
    if root_logger.handlers:
        root_logger.handlers.clear()

    fmt = logging.Formatter("%(asctime)s | %(levelname)-7s | %(name)s | %(message)s")

    file_handler = logging.FileHandler(log_file, encoding="utf-8")
    file_handler.setFormatter(fmt)

    console_handler = logging.StreamHandler()
    console_handler.setFormatter(fmt)

    root_logger.addHandler(file_handler)
    root_logger.addHandler(console_handler)
    return log_file


def _get_or_create_country(cursor, country_name: str) -> int:
    cursor.execute("SELECT country_id FROM countries WHERE country_name = %s", (country_name,))
    row = cursor.fetchone()
    if row:
        return row[0]
    cursor.execute("INSERT INTO countries (country_name) VALUES (%s)", (country_name,))
    return cursor.lastrowid


def _upsert_customer(cursor, cust: CleanCustomer, batch_id: int) -> bool:
    """Insert customer & address, or return False if duplicate already exists."""
    cursor.execute(
        "SELECT customer_id FROM customers WHERE external_id = %s OR email = %s",
        (cust.external_id, cust.email),
    )
    if cursor.fetchone():
        return False

    country_id = _get_or_create_country(cursor, cust.country)
    cursor.execute(
        """
        INSERT INTO customers
          (external_id, full_name, email, phone, signup_date, status, country_id, source_batch_id)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (
            cust.external_id,
            cust.full_name,
            cust.email,
            cust.phone,
            cust.signup_date,
            cust.status,
            country_id,
            batch_id,
        ),
    )
    customer_id = cursor.lastrowid

    cursor.execute(
        """
        INSERT INTO customer_addresses (customer_id, city, postal_code, country_id)
        VALUES (%s, %s, %s, %s)
        ON DUPLICATE KEY UPDATE
          city = VALUES(city),
          postal_code = VALUES(postal_code),
          country_id = VALUES(country_id)
        """,
        (customer_id, cust.city, cust.postal_code, country_id),
    )
    return True


def _validate_batch(
    raw_rows: list[tuple[int, dict[str, Any]]],
    logger: logging.Logger,
) -> tuple[list[CleanCustomer], list[dict[str, Any]], int]:
    """Validate all rows and deduplicate within the same batch."""
    valid_records: list[CleanCustomer] = []
    rejected_items: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    seen_emails: set[str] = set()
    duplicates = 0

    for row_num, raw in raw_rows:
        cleaned, errors = validate_record(raw)
        if errors or cleaned is None:
            reason = "; ".join(errors)
            logger.warning("Row %d REJECTED: %s", row_num, reason)
            rejected_items.append(
                {
                    "source_row_num": row_num,
                    "raw_payload": raw,
                    "errors": errors,
                }
            )
            continue

        if cleaned.external_id in seen_ids or cleaned.email in seen_emails:
            duplicates += 1
            logger.info(
                "Row %d SKIPPED (duplicate in batch): external_id=%s, email=%s",
                row_num,
                cleaned.external_id,
                cleaned.email,
            )
            continue

        seen_ids.add(cleaned.external_id)
        seen_emails.add(cleaned.email)
        valid_records.append(cleaned)

    return valid_records, rejected_items, duplicates


def run_pipeline(file_path: Path, dry_run: bool = False) -> dict[str, Any]:
    """Run ingestion, validation, deduplication, MySQL load, and reporting."""
    logger = logging.getLogger("pipeline")
    if not file_path.is_file():
        raise FileNotFoundError(f"Input file not found: {file_path}")

    file_hash = compute_file_hash(file_path)
    source_type, raw_rows = load_records(file_path)
    logger.info(
        "Starting batch for '%s' (%s, %d rows, sha256=%s...)",
        file_path.name,
        source_type.upper(),
        len(raw_rows),
        file_hash[:12],
    )

    valid_records, rejected_items, batch_duplicates = _validate_batch(raw_rows, logger)

    if dry_run:
        report_text = build_error_report(
            file_name=file_path.name,
            source_type=source_type,
            total_rows=len(raw_rows),
            loaded_rows=len(valid_records),
            duplicate_rows=batch_duplicates,
            rejected_items=rejected_items,
            batch_id="dry-run",
        )
        report_path = save_report(report_text, REPORTS_DIR, file_path.stem)
        logger.info("Dry run complete. Report saved to %s", report_path)
        print("\n" + report_text)
        return {
            "status": "dry-run",
            "total_rows": len(raw_rows),
            "loaded_rows": len(valid_records),
            "duplicate_rows": batch_duplicates,
            "rejected_rows": len(rejected_items),
            "report_path": str(report_path),
        }

    db_cfg = DatabaseConfig()
    retry_cfg = RetryConfig()
    conn = get_connection(db_cfg, retry_cfg)
    batch_id: int | None = None

    try:
        cursor = conn.cursor()

        # Idempotency check: skip files already loaded cleanly
        cursor.execute(
            "SELECT batch_id, status FROM ingestion_batches WHERE file_hash = %s",
            (file_hash,),
        )
        existing = cursor.fetchone()
        if existing and existing[1] == "completed":
            logger.info(
                "File '%s' was already processed in batch %d. Skipping for idempotency.",
                file_path.name,
                existing[0],
            )
            return {
                "status": "skipped_duplicate_file",
                "batch_id": existing[0],
                "total_rows": len(raw_rows),
                "loaded_rows": 0,
                "duplicate_rows": len(raw_rows),
                "rejected_rows": 0,
            }

        cursor.execute(
            """
            INSERT INTO ingestion_batches (file_name, file_hash, source_type, total_rows, status)
            VALUES (%s, %s, %s, %s, 'started')
            ON DUPLICATE KEY UPDATE status = 'started', total_rows = VALUES(total_rows)
            """,
            (file_path.name, file_hash, source_type, len(raw_rows)),
        )
        batch_id = cursor.lastrowid
        if not batch_id:
            cursor.execute("SELECT batch_id FROM ingestion_batches WHERE file_hash = %s", (file_hash,))
            batch_id = cursor.fetchone()[0]
        conn.commit()

        loaded_count = 0
        db_duplicates = 0

        for cust in valid_records:
            def _load_one(c=cust):
                inserted = _upsert_customer(cursor, c, batch_id)
                conn.commit()
                return inserted

            if run_with_retry(_load_one, retry_cfg, label=f"load customer {cust.external_id}"):
                loaded_count += 1
            else:
                db_duplicates += 1
                logger.info(
                    "Customer %s (%s) already exists in database — skipped.",
                    cust.external_id,
                    cust.email,
                )

        for item in rejected_items:
            reason = "; ".join(item["errors"])
            cursor.execute(
                """
                INSERT INTO quarantine_records (batch_id, source_row_num, raw_payload, error_reason)
                VALUES (%s, %s, %s, %s)
                """,
                (
                    batch_id,
                    item["source_row_num"],
                    json.dumps(item["raw_payload"], ensure_ascii=False),
                    reason,
                ),
            )

        total_duplicates = batch_duplicates + db_duplicates
        report_text = build_error_report(
            file_name=file_path.name,
            source_type=source_type,
            total_rows=len(raw_rows),
            loaded_rows=loaded_count,
            duplicate_rows=total_duplicates,
            rejected_items=rejected_items,
            batch_id=batch_id,
        )
        report_path = save_report(report_text, REPORTS_DIR, file_path.stem)

        cursor.execute(
            """
            INSERT INTO batch_error_reports (batch_id, report_text, report_path)
            VALUES (%s, %s, %s)
            """,
            (batch_id, report_text, str(report_path)),
        )
        cursor.execute(
            """
            UPDATE ingestion_batches
            SET loaded_rows = %s,
                duplicate_rows = %s,
                rejected_rows = %s,
                status = 'completed',
                completed_at = CURRENT_TIMESTAMP
            WHERE batch_id = %s
            """,
            (loaded_count, total_duplicates, len(rejected_items), batch_id),
        )
        conn.commit()

        logger.info("Batch %d complete. Report saved to %s", batch_id, report_path)
        print("\n" + report_text)
        return {
            "status": "completed",
            "batch_id": batch_id,
            "total_rows": len(raw_rows),
            "loaded_rows": loaded_count,
            "duplicate_rows": total_duplicates,
            "rejected_rows": len(rejected_items),
            "report_path": str(report_path),
        }

    except Exception:
        conn.rollback()
        if batch_id is not None:
            try:
                cur = conn.cursor()
                cur.execute(
                    "UPDATE ingestion_batches SET status = 'failed' WHERE batch_id = %s",
                    (batch_id,),
                )
                conn.commit()
            except Exception:
                pass
        raise
    finally:
        conn.close()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Ingest messy customer CSV/JSON files into a normalised MySQL database."
    )
    parser.add_argument("input_file", type=Path, help="Path to a .csv or .json customer file.")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate records and generate the error report without connecting to MySQL.",
    )
    args = parser.parse_args()

    configure_logging()
    run_pipeline(args.input_file, dry_run=args.dry_run)


if __name__ == "__main__":
    main()
