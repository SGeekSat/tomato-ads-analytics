
from pathlib import Path
import duckdb

# Project paths
BASE_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = BASE_DIR / "data" / "raw"
DB_PATH = BASE_DIR / "tomato_ads.duckdb"

# Source files and corresponding raw table names
FILES = {
    "orders": "orders.csv",
    "ad_clicks": "ad_clicks.csv",
    "ad_impressions": "ad_impressions.csv",
    "campaigns": "campaigns.csv",
    "restaurants": "restaurants.csv",
    "sessions": "sessions.csv",
    "calendar": "calendar.csv"
}


def load_raw_data(con):
    print("\nLOADING RAW DATA")

    for table, filename in FILES.items():

        file_path = DATA_DIR / filename

        if not file_path.exists():
            raise FileNotFoundError(
                f"Missing dataset: {file_path}"
            )

        path = file_path.as_posix().replace("'", "''")

        con.execute(f"""
            CREATE OR REPLACE TABLE raw_{table} AS
            SELECT *
            FROM read_csv_auto(
                '{path}',
                header = true,
                sample_size = -1
            )
        """)

        count = con.execute(
            f"SELECT COUNT(*) FROM raw_{table}"
        ).fetchone()[0]

        print(f"{table}: {count:,} rows")


def build_models(con):
    print("\nBUILDING ANALYTICAL MODELS")

    sql_file = BASE_DIR / "sql" / "models.sql"

    if not sql_file.exists():
        raise FileNotFoundError("models.sql not found")

    con.execute(sql_file.read_text(encoding="utf-8"))

    tables = con.execute("""
        SELECT table_name
        FROM information_schema.tables
        WHERE table_schema = 'main'
        ORDER BY table_name
    """).fetchall()

    print("\nDATABASE TABLES")

    for (table,) in tables:
        count = con.execute(
            f'SELECT COUNT(*) FROM "{table}"'
        ).fetchone()[0]

        print(f"{table:25s} {count:>12,}")


def main():
    print("TOMATO ADS ANALYTICS")
    print("===================")

    con = duckdb.connect(str(DB_PATH))

    try:
        load_raw_data(con)
        build_models(con)

        print("\nDATABASE CREATED SUCCESSFULLY")
        print(f"Location: {DB_PATH}")

    finally:
        con.close()


if __name__ == "__main__":
    main()
