
"""
Assam Objective 2 - Phase 5A
Automated water-only verification runner.

Outputs:
  phase5a_results.csv
  phase5a_execution.log

Run from objective2-assam-fpc:
  python phase5a/run_phase5a_tests.py
"""

import csv
import io
import math
import traceback
import sys
from contextlib import redirect_stdout, redirect_stderr
from datetime import datetime
from pathlib import Path

# Add project root before importing src
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.config_loader import load_config
from src.io_weather import load_regime_weather
from src.demand import load_demand
from src.tank_mixed import Tank, WaterProps, tank_geometry, step
from src.collector_fpc import CollectorParams, collector_from_config
from src.tank_mixed import tank_from_config
from src.simulate import run_with_spinup, spinup_settings_from_config
ROOT = Path(__file__).resolve().parent
RESULTS_FILE = ROOT / "phase5a_results.csv"
LOG_FILE = ROOT / "phase5a_execution.log"

COMMAND = "python phase5a/run_phase5a_tests.py"

CP = 4186.0
RHO = 1000.0
DT = 300.0
TOL = 1e-6

results = []


def make_tank(u=0.0):
    volume = 500.0
    h_over_d = 2.0
    geometry = tank_geometry(volume, h_over_d)
    water = WaterProps(cp_J_kgK=CP, rho_kg_m3=RHO)

    return Tank(
        volume_L=volume,
        h_over_d=h_over_d,
        u_W_m2K=u,
        water=water,
        geometry=geometry,
    )


def make_collector():
    return CollectorParams(
        area_m2=2.0,
        fr_tau_alpha=0.75,
        fr_ul_W_m2K=4.5,
        g_min_Wm2=10.0,
    )


def check(condition, message):
    if not condition:
        raise AssertionError(message)


def close(actual, expected, tolerance=TOL):
    return abs(actual - expected) <= tolerance


def run_step(
    T_old,
    G,
    ambient,
    mains,
    mdot,
    dt,
    tank,
    collector=None,
    theta=0.5,
    Tmax=75.0,
):
    return step(
        T_old_C=T_old,
        G_Wm2=G,
        T_amb_C=ambient,
        T_mains_C=mains,
        mdot_kg_s=mdot,
        dt_s=dt,
        tank=tank,
        collector=collector or make_collector(),
        T_max_C=Tmax,
        T_env_C=None,
        theta=theta,
    )


def test_1_zero_energy_transfer():
    r = run_step(
        30, 0, 20, 20, 0, 300,
        make_tank(0)
    )

    check(close(r.T_new_C, 30), "Tank temperature changed")
    check(close(r.Q_u_W, 0), "Unexpected collector heat")
    check(close(r.Q_load_W, 0), "Unexpected load")
    check(close(r.Q_loss_W, 0), "Unexpected heat loss")
    check(not r.pump_on, "Pump should be OFF")

    print("T_new_C:", r.T_new_C)
    print("Q_store_W:", r.Q_store_W)
    print("PASS: No energy transfer")


def test_2_heat_loss_only():
    tank = make_tank(0.8)

    r = run_step(
        60, 0, 20, 20, 0, 300,
        tank
    )

    ua = 0.8 * tank.geometry.area_total_m2
    capacity = 500 * CP

    exact = 20 + 40 * math.exp(-ua * 300 / capacity)
    error = abs(r.T_new_C - exact)

    check(error < 1e-5, f"Heat-loss error too large: {error}")
    check(r.Q_loss_W > 0, "Expected positive heat loss")

    print("Simulated temperature:", r.T_new_C)
    print("Analytical temperature:", exact)
    print("Absolute error (K):", error)
    print("PASS: Heat-loss verification")


def test_3_draw_mixing_only():
    r = run_step(
        60, 0, 20, 20, 10 / 300, 300,
        make_tank(0)
    )

    exact = 20 + 40 * math.exp(-10 / 500)
    error = abs(r.T_new_C - exact)

    check(error < 1e-4, f"Draw-mixing error too large: {error}")
    check(r.Q_load_W > 0, "Expected positive load energy")

    print("Simulated temperature:", r.T_new_C)
    print("Analytical temperature:", exact)
    print("Absolute error (K):", error)
    print("PASS: Draw-mixing verification")


def test_4_collector_heating_only():
    r = run_step(
        30, 800, 20, 20, 0, 300,
        make_tank(0)
    )

    expected_mean = 30 + 1110 / (2 * (500 * CP / 300) + 9)
    expected_end = 2 * expected_mean - 30
    expected_gain = 1380 - 9 * expected_mean

    check(abs(r.T_mean_C - expected_mean) < 1e-6,
          "Mean temperature mismatch")
    check(abs(r.T_new_C - expected_end) < 1e-6,
          "End temperature mismatch")
    check(abs(r.Q_u_W - expected_gain) < 1e-5,
          "Collector gain mismatch")
    check(r.pump_on, "Pump should be ON")

    print("T_mean_C:", r.T_mean_C)
    print("T_new_C:", r.T_new_C)
    print("Q_u_W:", r.Q_u_W)
    print("PASS: Collector-heating verification")


def test_5_pump_cutoff():
    r = run_step(
        30, 10, 20, 20, 0, 300,
        make_tank(0)
    )

    check(not r.pump_on, "Pump should be OFF at cutoff")
    check(close(r.Q_u_W, 0), "Unexpected collector gain")

    print("Irradiance: 10 W/m2")
    print("Pump:", r.pump_on)
    print("PASS: Pump cutoff verification")


def test_6_high_temperature_limit():
    r = run_step(
        74, 1000, 20, 20, 0, 3600,
        make_tank(0)
    )

    check(r.limited_by_Tmax, "High-temperature limit not activated")
    check(close(r.T_new_C, 75), "Tank did not hold at 75 C")
    check(0 < r.pump_on_frac < 1, "Expected modulated pump fraction")
    check(r.Q_curtailed_W > 0, "Expected curtailed heat")

    print("T_new_C:", r.T_new_C)
    print("Pump fraction:", r.pump_on_frac)
    print("Curtailed heat (W):", r.Q_curtailed_W)
    print("PASS: High-temperature controller")


def test_7_negative_net_gain():
    r = run_step(
        60, 100, 20, 20, 0, 300,
        make_tank(0)
    )

    check(not r.pump_on, "Pump should be OFF")
    check(close(r.T_new_C, 60), "Tank temperature unexpectedly changed")
    check(close(r.Q_u_W, 0), "Negative collector gain was not rejected")

    print("T_new_C:", r.T_new_C)
    print("Pump:", r.pump_on)
    print("PASS: Negative-net-gain protection")



def test_8_timestep_sensitivity():
    total_duration_s = 3600
    timesteps = (300, 150, 60)
    results = {}

    for dt in timesteps:
        tank = make_tank(0)
        temperature_C = 30.0
        total_collector_energy_J = 0.0

        for _ in range(total_duration_s // dt):
            r = run_step(
                temperature_C, 800, 20, 20, 0, dt, tank
            )
            temperature_C = r.T_new_C
            total_collector_energy_J += r.Q_u_W * dt

        results[dt] = {
            "final_temperature_C": temperature_C,
            "collector_energy_kWh": total_collector_energy_J / 3_600_000
        }

    reference = results[60]["final_temperature_C"]

    print("Equal-duration simulation:", total_duration_s, "seconds")

    for dt in timesteps:
        print(
            f"dt={dt}s | Final temperature="
            f"{results[dt]['final_temperature_C']:.8f} C | "
            f"Collector energy="
            f"{results[dt]['collector_energy_kWh']:.8f} kWh"
        )

    for dt in (300, 150):
        error = abs(results[dt]["final_temperature_C"] - reference)
        print(f"Temperature difference: dt={dt}s vs 60s: {error:.8f} K")

    print("INFO: Equal-duration timestep comparison completed.")


def integration_test(cluster_id):
    cfg = load_config("configs/system_assam_fpc.yaml")
    weather = load_regime_weather(cluster_id, cfg)
    demand = load_demand(cfg)

    tank = tank_from_config(cfg, volume_L=500)
    collector = collector_from_config(cfg, area_m2=2)

    result = run_with_spinup(
        weather.data,
        tank,
        collector,
        demand,
        start_date="2016-01-02",
        n_days=30,
        dt_s=300,
        T_max_C=75,
        settings=spinup_settings_from_config(cfg),
        initial_mode="first_day_mains",
        theta=1.0,
        target_C=50,
        tol_K=0,
        T_env_C=None,
        require_convergence=True,
    )

    check(result.spinup.converged, "Spin-up did not converge")
    check(len(result.records) == 8640, "Unexpected record count")
    check(result.closure["residual_rel"] < 1e-9,
          "Energy-balance residual too large")
    check(result.closure["max_step_residual_W"] < 1e-6,
          "Maximum step residual too large")

    print("Regime:", weather.regime)
    print("Medoid:", weather.point_id)
    print("Records:", len(result.records))
    print("Spin-up passes:", result.spinup.n_passes)
    print("Spin-up converged:", result.spinup.converged)
    print("Solar fraction:", result.metrics["SF"])
    print("Event delivery success:", result.metrics["DS_event"])
    print("Mass delivery success:", result.metrics["DS_mass"])
    print("Collector energy (kWh):", result.closure["E_collector_kWh"])
    print("Load energy (kWh):", result.closure["E_load_kWh"])
    print("Heat loss (kWh):", result.closure["E_loss_kWh"])
    print("Relative energy residual:", result.closure["residual_rel"])
    print("Maximum step residual (W):",
          result.closure["max_step_residual_W"])
    print("PASS: Numerical integration and energy closure")


TESTS = [
    ("Test 1 - Zero energy transfer", test_1_zero_energy_transfer),
    ("Test 2 - Heat loss only", test_2_heat_loss_only),
    ("Test 3 - Draw mixing only", test_3_draw_mixing_only),
    ("Test 4 - Collector heating only", test_4_collector_heating_only),
    ("Test 5 - Pump cutoff", test_5_pump_cutoff),
    ("Test 6 - High-temperature limit", test_6_high_temperature_limit),
    ("Test 7 - Negative net gain", test_7_negative_net_gain),
    ("Test 8 - Equal-duration timestep convergence",
     test_8_timestep_sensitivity),
    ("Test 9 - C0 integration", lambda: integration_test(0)),
    ("Test 10 - C1 integration", lambda: integration_test(1)),
    ("Test 11 - C2 integration", lambda: integration_test(2)),
]


def main():
    timestamp = datetime.now().astimezone().isoformat()

    log_lines = [
        "=" * 75,
        "ASSAM OBJECTIVE 2 - PHASE 5A EXECUTION",
        "Started: " + timestamp,
        "Command: " + COMMAND,
        "=" * 75,
        "",
    ]

    for name, function in TESTS:
        buffer = io.StringIO()
        status = "PASS"

        with redirect_stdout(buffer), redirect_stderr(buffer):
            try:
                print("TEST:", name)
                function()
            except Exception:
                status = "FAIL"
                traceback.print_exc()

        output = buffer.getvalue()

        if "preliminary" in name.lower():
            status = "INFO"

        results.append({
            "test_name": name,
            "status": status,
            "output": output.strip(),
            "timestamp": timestamp,
        })

        log_lines.extend([
            "",
            "-" * 75,
            name + " | " + status,
            "-" * 75,
            output,
        ])

        print(f"{status}: {name}")

    with RESULTS_FILE.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=["test_name", "status", "output", "timestamp"],
        )
        writer.writeheader()
        writer.writerows(results)

    passed = sum(x["status"] == "PASS" for x in results)
    failed = sum(x["status"] == "FAIL" for x in results)
    info = sum(x["status"] == "INFO" for x in results)

    log_lines.extend([
        "",
        "=" * 75,
        f"SUMMARY: PASS={passed}, FAIL={failed}, INFO={info}",
        "Finished: " + datetime.now().astimezone().isoformat(),
        "=" * 75,
    ])

    with LOG_FILE.open("a", encoding="utf-8") as f:
        f.write("\n".join(log_lines) + "\n")

    print()
    print(f"SUMMARY: PASS={passed}, FAIL={failed}, INFO={info}")
    print("CSV:", RESULTS_FILE)
    print("LOG:", LOG_FILE)

    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
