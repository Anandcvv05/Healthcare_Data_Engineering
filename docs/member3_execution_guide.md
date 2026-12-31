# Member 3 – Pipeline Execution Guide

## 1. Prerequisites & Environment Setup

```bash
# Install dependencies (from repository root)
pip install -r requirements.txt

# Copy environment template and configure MySQL credentials
copy .env.example .env
```

Edit `.env` with your MySQL credentials (**never commit `.env`**):

```env
DB_DIALECT=mysql
DB_HOST=localhost
DB_PORT=3306
DB_USER=your_mysql_user
DB_PASSWORD=your_mysql_password
DB_NAME=healthcare_dwh
```

---

## 2. Initialize MySQL Database & ETL Tables

Run Member 2's database script followed by Member 3's idempotent DDL scripts:

```sql
SOURCE sql/01_create_database.sql;
SOURCE sql/create_etl_run_control.sql;
SOURCE sql/create_staging_tables.sql;
```

Test connectivity (does not expose passwords):

```bash
python main_etl.py --test-connection
```

---

## 3. Standard Execution Commands

```bash
# 1. Full load for all 10 datasets
python main_etl.py --mode full

# 2. Incremental load (appointments & visits)
python main_etl.py --mode incremental

# 3. Full load followed by incremental verification/sync pass
python main_etl.py --mode all

# 4. Single dataset full load
python main_etl.py --mode full --dataset appointments

# 5. Single dataset incremental load
python main_etl.py --mode incremental --dataset visits

# 6. Multiple specific datasets
python main_etl.py --mode full --dataset department_master --dataset patient_master

# 7. Dry-run (extract, transform, validate, report — NO database writes)
python main_etl.py --mode full --dry-run

# 8. Process raw dirty datasets (cleans valid rows & persists all rejects)
python main_etl.py --mode full --source-dir data/raw

# 9. Stop immediately on first error
python main_etl.py --mode full --fail-fast
```

---

## 4. Isolated Offline Demo Mode (SQLite)

To demonstrate the full end-to-end ETL pipeline without modifying a MySQL server:

```bash
python main_etl.py --mode full --dialect sqlite --sqlite-path data/etl_demo/healthcare_dwh_demo.db
python main_etl.py --mode incremental --dialect sqlite --sqlite-path data/etl_demo/healthcare_dwh_demo.db
python main_etl.py --mode full --dataset appointments --dialect sqlite --sqlite-path data/etl_demo/healthcare_dwh_demo.db
python main_etl.py --mode incremental --dataset visits --dialect sqlite --sqlite-path data/etl_demo/healthcare_dwh_demo.db
```

---

## 5. Run Automated Tests

```bash
# Unit + isolated integration + all 10 idempotency tests
python -m pytest -v

# Enable live MySQL connectivity test once .env is configured
set MYSQL_TEST_ENABLED=1
python -m pytest -v tests/test_pipeline.py -k mysql
```

---

## 6. Inspecting Outputs

- **Logs:** `logs/etl_pipeline_YYYYMMDD.log`
- **Batch Summaries (JSON/CSV):** `reports/etl/etl_summary_<BATCH_ID>.json`, `reports/etl/etl_latest_summary.json`, `reports/etl/etl_latest_summary.csv`
- **Rejected Records (when present):** `reports/etl/rejected/<dataset>_rejected_<BATCH_ID>.csv` and DB table `etl_rejected_records`
- **Run History (SQL):** `SELECT * FROM etl_run_control ORDER BY start_time DESC;`
- **Watermarks (SQL):** `SELECT * FROM etl_watermarks ORDER BY dataset_name;`
