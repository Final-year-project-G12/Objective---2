"""Regression: the O3 hourly env with (pump_on=1, pcm_mode=nominal) reproduces the frozen O2 simulator over a full year."""
import json, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.o3.env import TankEnvCore, MEDOID, STATE
from src.simulation.run_case import run_case
from src.design.schema import DesignVector
from src.weather import roles

def load_contract(cid):
    return json.load(open(Path(__file__).resolve().parents[1] / "results/phase8" / f"obj3_environment_contract_assam_regime{cid}.json"))

def test_regression(cid=0, year=2021):
    c = load_contract(cid); g = c["geometry"]
    design = {"d": g["capsule_diameter_m"], "n": g["n_capsule"], "arrangement": g["arrangement"], "flow_kg_s": c["flow"]["nominal_kg_s"]}
    w = roles.load_point_year(STATE, cid, MEDOID[cid], year, roles.role_of(year))
    ref = run_case(STATE, cid, c["pcm"]["name"], DesignVector(design["d"], design["n"], design["flow_kg_s"], design["arrangement"]), weather=w, record_hourly=False)["metrics"]
    env = TankEnvCore(cid, design, c["pcm"]["name"], w); env.reset(0)
    t = time.time(); load = unmet = 0.0
    for _ in range(env.n_hours):
        o = env.step(1, 2); load += o["q_load"]; unmet += o["q_unmet"]
    print(f"env {time.time()-t:.1f}s  load {load/3.6e6:.4f} vs {ref['useful_energy_kWh']:.4f}   unmet {unmet/3.6e6:.4f} vs {ref['unmet_energy_kWh']:.4f}")
    assert abs(load/3.6e6 - ref["useful_energy_kWh"]) / ref["useful_energy_kWh"] < 1e-6
    assert abs(unmet/3.6e6 - ref["unmet_energy_kWh"]) / ref["unmet_energy_kWh"] < 1e-6

if __name__ == "__main__":
    test_regression()
    print("PASS")
