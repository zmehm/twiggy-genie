import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATASET = ROOT / "1797832421911-twiggy_genie_v1" / "twiggy_genie_v1"
CITIES = {
    "Bengaluru": (12.9716, 77.5946),
    "Mumbai": (19.0760, 72.8777),
    "Delhi": (28.6139, 77.2090),
    "Hyderabad": (17.3850, 78.4867),
    "Chennai": (13.0827, 80.2707),
    "Pune": (18.5204, 73.8567),
}


def database_path() -> str:
    return os.getenv("TWIGGY_DB", str(ROOT / "data" / "twiggy.sqlite3"))
