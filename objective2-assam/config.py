"""Shared paths for the Assam Objective-2 pipeline (all relative to this folder)."""
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
CONFIGS_DIR = BASE_DIR / "configs"
DATA_DIR = BASE_DIR / "data"
RESULTS_DIR = BASE_DIR / "results"
O1_REPO_DIR = BASE_DIR.parent          # PCM-Selection-Assam (Objective 1 repository)
STATE = "assam"
