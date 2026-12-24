
import os
import zipfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"
ZIP_PATH = ROOT / "data" / "tomato_ads.zip"
DB_PATH = ROOT / "tomato_ads.duckdb"

DATA_URL = (
    "https://d2ufls9ug2ki79.cloudfront.net/"
    "uploaded/1797832535136-tomato_ads_v1.zip"
)

def prepare_database():
    RAW_DIR.mkdir(parents=True, exist_ok=True)

    csv_files = list(RAW_DIR.glob("*.csv"))

    if len(csv_files) < 7:
        print("Downloading challenge dataset...")
        urllib.request.urlretrieve(DATA_URL, ZIP_PATH)

        print("Extracting dataset...")
        with zipfile.ZipFile(ZIP_PATH, "r") as archive:
            for member in archive.infolist():
                if member.filename.lower().endswith(".csv"):
                    filename = Path(member.filename).name
                    if filename:
                        target = RAW_DIR / filename
                        with archive.open(member) as source, open(target, "wb") as dest:
                            dest.write(source.read())

        ZIP_PATH.unlink(missing_ok=True)

    if not DB_PATH.exists():
        print("Building DuckDB database...")
        os.system("python scripts/build_database.py")

    print("Deployment data preparation complete.")

if __name__ == "__main__":
    prepare_database()
