"""Objective 2 Phase 4 - five simulator verification gates (Assam). Writes results/phase4_simulator_verification_report.txt"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
from src.verify.gates import run_all_gates
if __name__ == "__main__":
    run_all_gates("assam", include_stale_winners=False, o1_roster=True)
