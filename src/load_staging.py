import os
from pathlib import Path

import pandas as pd
import mysql.connector
from dotenv import load_dotenv


# Project root directory
BASE_DIR = Path(__file__).resolve().parent.parent

# Load database credentials from .env
load_dotenv(BASE_DIR / ".env")

# Clean dataset directory
DATA_DIR = BASE_DIR / "data" / "clean"


# CSV files and corresponding staging tables
FILES = {
    "patient_master.csv": "stg_patient",
}


def get_connection():
    return mysql.connector.connect(
        host=os.getenv("DB_HOST"),
        port=int(os.getenv("DB_PORT", 3306)),
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
        database=os.getenv("DB_NAME"),
    )


def load_data():
    connection = None
    cursor = None

    try:
        connection = get_connection()
        cursor = connection.cursor()

        print("MySQL connection successful!")
        print(f"Database: {os.getenv('DB_NAME')}")

        for filename, table_name in FILES.items():

            file_path = DATA_DIR / filename

            if not file_path.exists():
                print(f"File not found: {file_path}")
                continue

            # Read CSV dataset
            df = pd.read_csv(file_path, dtype=str)

            # Convert missing values to None
            df = df.astype(object).where(pd.notna(df), None)

            # Remove spaces from column names
            df.columns = df.columns.str.strip()

            print(f"\nLoading: {filename}")
            print(f"CSV records: {len(df)}")
            print(f"CSV columns: {list(df.columns)}")

            # Get staging table columns
            cursor.execute(f"DESCRIBE `{table_name}`")
            table_columns = [
                row[0] for row in cursor.fetchall()
            ]

            # Validate column names
            missing_columns = (
                set(df.columns) - set(table_columns)
            )

            if missing_columns:
                print(f"Column mismatch: {missing_columns}")
                continue

            columns = df.columns.tolist()

            column_sql = ", ".join(
                f"`{column}`" for column in columns
            )

            placeholders = ", ".join(
                ["%s"] * len(columns)
            )

            query = (
                f"INSERT INTO `{table_name}` "
                f"({column_sql}) VALUES ({placeholders})"
            )

            records = list(
                df.itertuples(index=False, name=None)
            )

            if not records:
                print("CSV file is empty.")
                continue

            # Insert records into MySQL
            try:
                cursor.executemany(query, records)
                connection.commit()

                cursor.execute(
                    f"SELECT COUNT(*) FROM `{table_name}`"
                )

                total_records = cursor.fetchone()[0]

                print(
                    f"Inserted records: {len(records)}"
                )
                print(
                    f"Total staging records: {total_records}"
                )

            except mysql.connector.Error as error:
                connection.rollback()
                print(f"Insertion failed: {error}")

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