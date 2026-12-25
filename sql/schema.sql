-- Customer Data Integration Pipeline — Normalised MySQL Schema
-- MySQL 8.0+

CREATE DATABASE IF NOT EXISTS customer_pipeline
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE customer_pipeline;

-- 1. Tracks every ingested file batch for idempotent re-runs
CREATE TABLE IF NOT EXISTS ingestion_batches (
  batch_id        INT AUTO_INCREMENT PRIMARY KEY,
  file_name       VARCHAR(255) NOT NULL,
  file_hash       CHAR(64) NOT NULL,
  source_type     ENUM('csv', 'json') NOT NULL,
  total_rows      INT NOT NULL DEFAULT 0,
  loaded_rows     INT NOT NULL DEFAULT 0,
  duplicate_rows  INT NOT NULL DEFAULT 0,
  rejected_rows   INT NOT NULL DEFAULT 0,
  status          ENUM('started', 'completed', 'failed') NOT NULL DEFAULT 'started',
  started_at      TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  completed_at    TIMESTAMP NULL,
  UNIQUE KEY uq_file_hash (file_hash)
) ENGINE=InnoDB;

-- 2. Reference table for countries (normalised 3NF lookup)
CREATE TABLE IF NOT EXISTS countries (
  country_id      INT AUTO_INCREMENT PRIMARY KEY,
  country_name    VARCHAR(100) NOT NULL,
  UNIQUE KEY uq_country_name (country_name)
) ENGINE=InnoDB;

-- 3. Core customer entity
CREATE TABLE IF NOT EXISTS customers (
  customer_id     INT AUTO_INCREMENT PRIMARY KEY,
  external_id     VARCHAR(64) NOT NULL,
  full_name       VARCHAR(150) NOT NULL,
  email           VARCHAR(255) NOT NULL,
  phone           VARCHAR(20) NULL,
  signup_date     DATE NOT NULL,
  status          ENUM('active', 'inactive', 'pending') NOT NULL DEFAULT 'active',
  country_id      INT NOT NULL,
  source_batch_id INT NOT NULL,
  created_at      TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at      TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  UNIQUE KEY uq_external_id (external_id),
  UNIQUE KEY uq_email (email),
  CONSTRAINT fk_customers_country
    FOREIGN KEY (country_id) REFERENCES countries (country_id),
  CONSTRAINT fk_customers_batch
    FOREIGN KEY (source_batch_id) REFERENCES ingestion_batches (batch_id)
) ENGINE=InnoDB;

-- 4. Customer address entity (1-to-1/1-to-many ready)
CREATE TABLE IF NOT EXISTS customer_addresses (
  address_id      INT AUTO_INCREMENT PRIMARY KEY,
  customer_id     INT NOT NULL,
  city            VARCHAR(100) NOT NULL,
  postal_code     VARCHAR(20) NULL,
  country_id      INT NOT NULL,
  updated_at      TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  UNIQUE KEY uq_customer_primary_addr (customer_id),
  CONSTRAINT fk_addresses_customer
    FOREIGN KEY (customer_id) REFERENCES customers (customer_id) ON DELETE CASCADE,
  CONSTRAINT fk_addresses_country
    FOREIGN KEY (country_id) REFERENCES countries (country_id)
) ENGINE=InnoDB;

-- 5. Quarantine table for rejected records (never silently dropped)
CREATE TABLE IF NOT EXISTS quarantine_records (
  quarantine_id   INT AUTO_INCREMENT PRIMARY KEY,
  batch_id        INT NOT NULL,
  source_row_num  INT NOT NULL,
  raw_payload     JSON NOT NULL,
  error_reason    TEXT NOT NULL,
  quarantined_at  TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_quarantine_batch
    FOREIGN KEY (batch_id) REFERENCES ingestion_batches (batch_id)
) ENGINE=InnoDB;

-- 6. Plain-language batch summary reports
CREATE TABLE IF NOT EXISTS batch_error_reports (
  report_id       INT AUTO_INCREMENT PRIMARY KEY,
  batch_id        INT NOT NULL,
  report_text     TEXT NOT NULL,
  report_path     VARCHAR(500) NULL,
  generated_at    TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_report_batch
    FOREIGN KEY (batch_id) REFERENCES ingestion_batches (batch_id)
) ENGINE=InnoDB;
