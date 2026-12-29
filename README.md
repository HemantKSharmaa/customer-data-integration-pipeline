# Customer Data Integration Pipeline

A Python + MySQL ETL pipeline that ingests messy customer **CSV** and **JSON** exports (inconsistent date formats, duplicates, missing fields, bad formats), validates every field, loads clean data into a **normalised MySQL schema**, quarantines rejected rows, and generates a **plain-language error report** for each batch in dataset into databases.

## Features

- **CSV & JSON ingestion:** Handles both `.csv` and `.json` files (lists or `{"customers": [...]}`) while tracking the exact source row number.
- **Data cleaning & normalisation:** Converts multiple date formats (`YYYY-MM-DD`, `DD/MM/YYYY`, `DD-MM-YYYY`, `DD Mon YYYY`, etc.) to ISO `YYYY-MM-DD`, lowercases emails, title-cases names/locations, and normalises phone numbers.
- **Field-level validation & quarantine:** Rejects invalid records into `quarantine_records` instead of dropping them silently, with clear human-readable explanations.
- **Idempotent re-runs:** Tracks SHA-256 file hashes in `ingestion_batches` and deduplicates customers by `external_id` and `email` so re-running a file never creates duplicate rows.
- **Retry handling:** Automatically retries transient MySQL errors (connection drops, deadlocks, lock timeouts) using exponential backoff.
- **Logging & batch reports:** Logs row-level failures to `logs/pipeline.log` and saves a plain-language report to `reports/` and `batch_error_reports`.

## File Structure

```text
customer-data-integration-pipeline/
├── sql/
│   └── schema.sql               # Normalised MySQL schema
├── data/
│   ├── sample_customers.csv     # Messy sample CSV dataset
│   └── sample_customers.json    # Messy sample JSON dataset
├── src/
│   ├── __init__.py
│   ├── config.py                # Environment-based DB & retry config
│   ├── db.py                    # MySQL connection helper + retry logic
│   ├── ingest.py                # CSV/JSON loader + SHA-256 hashing
│   ├── validator.py             # Validation rules & date/phone cleanup
│   ├── report.py                # Plain-language error report generator
│   └── pipeline.py              # CLI orchestrator (--dry-run supported)
├── tests/
│   └── test_validator.py        # Unit tests
├── logs/
├── reports/
├── .env.example
├── .gitignore
├── requirements.txt
└── README.md
```

## Setup

1. **Create a virtual environment & install dependencies**

   ```bash
   python -m venv .venv
   # Windows
   .venv\Scripts\activate
   # macOS / Linux
   source .venv/bin/activate

   pip install -r requirements.txt
   ```

2. **Create the MySQL schema**

   ```bash
   mysql -u root -p < sql/schema.sql
   ```

3. **Configure environment variables**

   ```bash
   cp .env.example .env
   # Edit .env with your MySQL credentials
   ```

## Example Runs

**Dry run (no MySQL required — great for quick testing):**

```bash
python -m src.pipeline data/sample_customers.csv --dry-run
python -m src.pipeline data/sample_customers.json --dry-run
```

**Full run into MySQL:**

```bash
python -m src.pipeline data/sample_customers.csv
python -m src.pipeline data/sample_customers.json
```

**Re-running the same file (idempotency check):**

```bash
python -m src.pipeline data/sample_customers.csv
# Logs: File 'sample_customers.csv' was already processed in batch 1. Skipping for idempotency.
```

**Run unit tests:**

```bash
python -m unittest discover -s tests -v
```

## Schema Overview

| Table | Purpose |
| --- | --- |
| `ingestion_batches` | Tracks file hash, counts, and status for idempotent batch runs |
| `countries` | Normalised country lookup table |
| `customers` | Core cleaned customer records (`external_id`, `email` unique) |
| `customer_addresses` | Customer address details linked via foreign keys |
| `quarantine_records` | Rejected records with raw JSON payload and plain-language reason |
| `batch_error_reports` | Saved plain-language report per ingestion batch |
