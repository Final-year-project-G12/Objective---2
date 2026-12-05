"""Node-model side of THIS criteria (1. MAX of every parameter): objective values, gates, funnel verdict, one-day time behaviour.
Run from the project root: python ansys/regime0/criteria_1_max_all/run_node_model.py
(re-simulates the optimum too, because every number is reported against it)."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "criteria_common"))
import run_node_model
run_node_model.main(only="criteria_1_max_all")
