
import subprocess
import sys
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

REQUIRED_FILES = [
    "orders.csv",
    "ad_clicks.csv",
    "ad_impressions.csv",
    "campaigns.csv",
    "restaurants.csv",
    "sessions.csv",
    "calendar.csv",
]


def prepare_database():
    RAW_DIR.mkdir(parents=True, exist_ok=True)

    missing = [
        filename for filename in REQUIRED_FILES
        if not (RAW_DIR / filename).exists()
    ]

    if missing:
        print("Downloading challenge dataset...")
        urllib.request.urlretrieve(DATA_URL, ZIP_PATH)

        print("Extracting dataset...")
        with zipfile.ZipFile(ZIP_PATH, "r") as archive:
            for member in archive.infolist():
                filename = Path(member.filename).name

                if filename in REQUIRED_FILES:
                    target = RAW_DIR / filename
                    with archive.open(member) as source:
                        target.write_bytes(source.read())

        ZIP_PATH.unlink(missing_ok=True)

    missing = [
        filename for filename in REQUIRED_FILES
        if not (RAW_DIR / filename).exists()
    ]

    if missing:
        raise FileNotFoundError(
            f"Dataset files are missing after extraction: {missing}"
        )

    if not DB_PATH.exists():
        print("Building DuckDB database...")

        subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "build_database.py")],
            cwd=ROOT,
            check=True,
        )

    if not DB_PATH.exists():
        raise FileNotFoundError(
            f"Database was not created at expected location: {DB_PATH}"
        )

    print(f"Database ready: {DB_PATH}")


if __name__ == "__main__":
    prepare_database()
