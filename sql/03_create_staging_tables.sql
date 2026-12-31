import os
from pathlib import Path

import pandas as pd
import mysql.connector
from dotenv import load_dotenv


# Project root directory
BASE_DIR = Path(__file__).resolve().parent.parent

# Load database credentials
load_dotenv(BASE_DIR / ".env")

# Clean datasets directory
DATA_DIR = BASE_DIR / "data" / "clean"


# CSV files and corresponding staging tables
FILES = {
    "patient_master.csv": "stg_patient",
    "department_master.csv": "stg_department",
    "appointments.csv": "stg_appointment",
    "visits.csv": "stg_visit",
    "admissions_discharge.csv": "stg_admission",
    "bills.csv": "stg_bill",
    "payments.csv": "stg_payment",
    "lab_orders.csv": "stg_lab_order",
    "prescriptions.csv": "stg_prescription",
    "pharmacy_dispensing.csv": "stg_pharmacy_dispensing",
}


def get_connection():
    return mysql.connector.connect(
        host=os.getenv("DB_HOST"),
        port=int(os.getenv("DB_PORT", 3306)),
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
        database=os.getenv("DB_NAME"),
    )


def get_table_columns(cursor, table_name):
    """Fetch actual columns from MySQL staging table."""

    cursor.execute(
        """
        SELECT COLUMN_NAME
        FROM INFORMATION_SCHEMA.COLUMNS
        WHERE TABLE_SCHEMA = DATABASE()
          AND TABLE_NAME = %s
        ORDER BY ORDINAL_POSITION
        """,
        (table_name,)
    )

    return [
        row[0].strip()
        for row in cursor.fetchall()
    ]


def load_data():

    connection = None
    cursor = None
    results = []

    try:
        connection = get_connection()
        cursor = connection.cursor()

        print("MySQL connection successful!")
        print(f"Database: {os.getenv('DB_NAME')}")

        for filename, table_name in FILES.items():

            print(f"\n{'=' * 55}")
            print(f"Loading: {filename}")
            print(f"Target table: {table_name}")

            file_path = DATA_DIR / filename

            if not file_path.exists():
                print(f"File not found: {file_path}")
                results.append(
                    (table_name, 0, 0, "FILE NOT FOUND")
                )
                continue

            try:
                # Read CSV while preserving text identifiers
                df = pd.read_csv(
                    file_path,
                    dtype=str,
                    keep_default_na=False
                )

                # Clean column names
                df.columns = df.columns.str.strip()

                # Convert blank fields to None
                df = df.astype(object).where(
                    df.ne(""), None
                )

                csv_count = len(df)

                print(f"CSV records: {csv_count}")

                if df.empty:
                    print("CSV file is empty. Skipping.")
                    results.append(
                        (table_name, 0, 0, "EMPTY")
                    )
                    continue

                # Fetch staging table columns
                table_columns = get_table_columns(
                    cursor, table_name
                )

                print(
                    f"Staging table columns: "
                    f"{len(table_columns)}"
                )

                if not table_columns:
                    print("Staging table not found.")
                    results.append(
                        (
                            table_name,
                            csv_count,
                            0,
                            "TABLE NOT FOUND"
                        )
                    )
                    continue

                # Check for missing MySQL columns
                missing_columns = (
                    set(df.columns) - set(table_columns)
                )

                if missing_columns:
                    print(
                        f"Column mismatch: "
                        f"{sorted(missing_columns)}"
                    )
                    results.append(
                        (
                            table_name,
                            csv_count,
                            0,
                            "COLUMN MISMATCH"
                        )
                    )
                    continue

                # Prepare INSERT query
                columns = df.columns.tolist()

                column_sql = ", ".join(
                    f"`{column}`"
                    for column in columns
                )

                placeholders = ", ".join(
                    ["%s"] * len(columns)
                )

                query = (
                    f"INSERT INTO `{table_name}` "
                    f"({column_sql}) "
                    f"VALUES ({placeholders})"
                )

                records = list(
                    df.itertuples(
                        index=False,
                        name=None
                    )
                )

                # Delete previous records to avoid
                # duplicates when rerunning the pipeline
                cursor.execute(
                    f"DELETE FROM `{table_name}`"
                )

                # Insert new records
                cursor.executemany(query, records)

                # Verify records before committing
                cursor.execute(
                    f"SELECT COUNT(*) "
                    f"FROM `{table_name}`"
                )

                total_records = cursor.fetchone()[0]

                if total_records != csv_count:
                    raise ValueError(
                        f"Record count mismatch: "
                        f"CSV={csv_count}, "
                        f"MySQL={total_records}"
                    )

                # Save changes only after verification
                connection.commit()

                print(
                    f"Inserted records: {len(records)}"
                )
                print(
                    f"Total staging records: "
                    f"{total_records}"
                )
                print("Status: SUCCESS")

                results.append(
                    (
                        table_name,
                        csv_count,
                        total_records,
                        "SUCCESS"
                    )
                )

            except Exception as error:

                connection.rollback()

                print(f"Loading failed: {error}")

                results.append(
                    (
                        table_name,
                        csv_count,
                        0,
                        "FAILED"
                    )
                )

        # Final execution summary
        print(f"\n{'=' * 75}")
        print("STAGING LOAD SUMMARY")
        print(f"{'=' * 75}")

        print(
            f"{'Table':<30}"
            f"{'CSV':<10}"
            f"{'MySQL':<10}"
            f"{'Status'}"
        )

        print("-" * 75)

        for table, csv, mysql, status in results:

            print(
                f"{table:<30}"
                f"{csv:<10}"
                f"{mysql:<10}"
                f"{status}"
            )

        successful = sum(
            status == "SUCCESS"
            for _, _, _, status in results
        )

        print(f"\nTotal datasets: {len(FILES)}")
        print(f"Successfully loaded: {successful}")
        print(
            f"Unsuccessful: "
            f"{len(FILES) - successful}"
        )

    except mysql.connector.Error as error:
        print(f"Database error: {error}")

    finally:

        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()
            print("\nMySQL connection closed.")


if __name__ == "__main__":
    load_data()