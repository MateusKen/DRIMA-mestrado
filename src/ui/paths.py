import sys
from pathlib import Path


def project_root():
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[2]


DATA_DIR = project_root() / "data"
CONFIG_PATH = DATA_DIR / "drima.json"
WORLDS_DIR = DATA_DIR / "worlds"
EXPORTS_DIR = DATA_DIR / "exports"


def ensure_data_dirs():
    for folder in (DATA_DIR, WORLDS_DIR, EXPORTS_DIR):
        folder.mkdir(parents=True, exist_ok=True)
