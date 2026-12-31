-- ============================================================================
-- Member 3 - Mission D: ETL Run Control, Watermarks & Rejected Records DDL
-- Target Database: healthcare_dwh (MySQL 8.0+)
-- Safe to run repeatedly (CREATE TABLE IF NOT EXISTS)
-- ============================================================================

USE healthcare_dwh;

-- ----------------------------------------------------------------------------
-- 1. ETL Run Control Table (per dataset execution audit trail)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS etl_run_control (
    run_id               VARCHAR(64)   NOT NULL,
    batch_id             VARCHAR(64)   NOT NULL,
    dataset_name         VARCHAR(100)  NOT NULL,
    load_type            VARCHAR(20)   NOT NULL,
    start_time           DATETIME(3)   NOT NULL,
    end_time             DATETIME(3)   NULL,
    run_status           VARCHAR(30)   NOT NULL,
    source_record_count  INT           NOT NULL DEFAULT 0,
    inserted_count       INT           NOT NULL DEFAULT 0,
    updated_count        INT           NOT NULL DEFAULT 0,
    rejected_count       INT           NOT NULL DEFAULT 0,
    failed_count         INT           NOT NULL DEFAULT 0,
    watermark_start      VARCHAR(64)   NULL,
    watermark_end        VARCHAR(64)   NULL,
    error_message        TEXT          NULL,
    source_file          VARCHAR(255)  NULL,
    duration_seconds     DECIMAL(10,3) NULL,
    PRIMARY KEY (run_id),
    INDEX idx_etl_run_batch (batch_id),
    INDEX idx_etl_run_dataset_status (dataset_name, run_status),
    INDEX idx_etl_run_start_time (start_time)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


-- ----------------------------------------------------------------------------
-- 2. Persistent Watermark State Table (incremental load recovery)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS etl_watermarks (
    dataset_name           VARCHAR(100) NOT NULL,
    watermark_column       VARCHAR(100) NOT NULL,
    last_watermark_value   VARCHAR(64)  NULL,
    last_successful_run_id VARCHAR(64)  NULL,
    last_batch_id          VARCHAR(64)  NULL,
    strategy               VARCHAR(64)  NOT NULL DEFAULT 'hybrid_watermark_and_hash',
    total_records_tracked  INT          NOT NULL DEFAULT 0,
    updated_at             DATETIME(3)  NOT NULL,
    PRIMARY KEY (dataset_name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


-- ----------------------------------------------------------------------------
-- 3. ETL Rejected Records Audit Table (preserves bad rows with reason)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS etl_rejected_records (
    rejection_id       BIGINT AUTO_INCREMENT PRIMARY KEY,
    run_id             VARCHAR(64)   NOT NULL,
    batch_id           VARCHAR(64)   NOT NULL,
    dataset_name       VARCHAR(100)  NOT NULL,
    source_file        VARCHAR(255)  NULL,
    source_row_number  INT           NULL,
    business_key       VARCHAR(100)  NULL,
    rejection_reason   TEXT          NOT NULL,
    raw_payload        TEXT          NULL,
    rejected_at        DATETIME(3)   NOT NULL,
    INDEX idx_rej_batch (batch_id),
    INDEX idx_rej_dataset (dataset_name),
    INDEX idx_rej_run (run_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
