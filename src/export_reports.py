import csv
import os
import re
from pathlib import Path
import mysql.connector
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
OUT = ROOT / "reports"
OUT.mkdir(exist_ok=True)
config = dict(host=os.getenv("DB_HOST","localhost"), port=int(os.getenv("DB_PORT","3306")),
              user=os.environ["DB_USER"], password=os.environ["DB_PASSWORD"],
              database=os.getenv("DB_NAME","healthcare_dwh"))
def export(cur, name):
    rows = cur.fetchall()
    path = OUT / (name + ".csv")
    with path.open("w", newline="", encoding="utf-8") as f:
        w=csv.writer(f); w.writerow(cur.column_names); w.writerows(rows)
    print(f"{path.name}: {len(rows)} rows")
def main():
    conn=mysql.connector.connect(**config)
    try:
        cur=conn.cursor()
        # Analytics first creates views required by reconciliation.
        for filename in ("07_analytical_queries.sql","08_reconciliation.sql"):
            source=(ROOT/"sql"/filename).read_text(encoding="utf-8")
            source=re.sub(r"--[^\n]*","",source)
            statements=[s.strip() for s in source.split(";") if s.strip()]
            names=[m.group(1) for m in re.finditer(r"--\s*(\d{2}_\w+)",(ROOT/"sql"/filename).read_text(encoding="utf-8"))]
            index=0
            for statement in statements:
                cur.execute(statement)
                if cur.with_rows:
                    if filename.startswith("07"):
                        name=names[index]; index+=1
                    else:
                        name=["reconciliation_counts","reconciliation_exceptions","reconciliation_conflicts"][index]; index+=1
                    export(cur,name)
        cur.close()
    finally:
        conn.close()
if __name__=="__main__":
    main()
