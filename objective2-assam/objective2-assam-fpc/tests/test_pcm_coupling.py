"""Phase 5B-2 tests: implicit water + PCM coupling in `tank_mixed.step` (PROVISIONAL, energy-only research model).

Groups: golden bit-identity of the water-only path; argument validation; the signed root bracket and the monotone
structure it rests on; charging / discharging / reversals / equilibrium; phase transitions and hysteresis in the tank;
full water+PCM energy balance (collector, draws, losses, water energy change, PCM enthalpy change); UA sensitivity;
stiffness and timestep refinement; pump-off and high-limit interaction; non-mutation of the caller's PCM node.

Synthetic PCM properties appear ONLY in these tests (labelled SYN); the source code has no PCM defaults.
Real OM46/OM49 values come from the evidence file through `tests.test_pcm_node.evidence_props`.
"""
import csv
import importlib.util
import io
import json
import math
import random
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from src import tank_mixed
from src.collector_fpc import CollectorParams
from src.energy_balance import EnergyLedger
from src.pcm_node import FREEZING, LIQUID, MELTING, SOLID, PCMNode, PCMProperties
from src.tank_mixed import PCMCouplingError, Tank, WaterProps, _water_core, step
from tests.test_pcm_node import evidence_props

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = ROOT / "tests" / "data" / "golden_water_only_5a.json"
DT = 300.0
WATER = WaterProps(4186.0, 1000.0)
# SYN: sensible-only synthetic PCM (Tm far above any water temperature) for closed-form checks. Test-only values.
SYN = PCMProperties("SYN-sensible", 100.0, 200.0, 2.0, 2.0e5, 2500.0, 2700.0)
# SYNL: low-melting synthetic PCM (Tm 10 C) so that LIQUID states at 20-75 C are valid; sensible-only in that range.
SYNL = PCMProperties("SYN-liquid", 100.0, 10.0, 2.0, 2.0e5, 2500.0, 2700.0)


def col(area=2.0):
    return CollectorParams(area_m2=area, fr_tau_alpha=0.75, fr_ul_W_m2K=4.5, g_min_Wm2=10.0)


def tank(volume_L=100.0, u=0.0):
    return Tank(volume_L, 2.0, u, WATER)


def iso(Tw, pc, UA, dt=DT, theta=1.0, tk=None):
    """One step of an ISOLATED tank (no sun, no draw, no loss): pure water <-> PCM exchange."""
    return step(Tw, 0.0, 20.0, 15.0, 0.0, dt, tk or tank(), col(), 75.0, None, theta, pcm=pc, UA_pcm_W_K=UA)


def fx(s):
    return float.fromhex(s)


def f_of(X, args, pc, UA, theta=1.0):
    """Residual f(X) = X - dt*UA*D(X) evaluated independently of the solver."""
    dt = args[5]
    r = _water_core(*args, theta, X / dt, False)
    Tp_new = pc.peek_temperature_after(X)
    D = r.T_mean_C - (theta * Tp_new + (1 - theta) * pc.T_C)
    return X - dt * UA * D, D


# ======================================================================================================== golden
class TestGoldenWaterOnly(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.g = json.loads(GOLDEN.read_text(encoding="utf-8"))

    def test_golden_is_nonvacuous(self):
        res = [s["res"] for s in self.g["steps"]]
        self.assertGreater(len(res), 1000)
        self.assertGreater(sum(1 for r in res if r.get("limited_by_Tmax")), 20)          # high-limit hold exercised
        self.assertGreater(sum(1 for r in res if r.get("pump_on") is False and fx(r["Q_u_W"]) == 0.0), 100)
        self.assertGreater(sum(1 for r in res if r.get("pump_on")), 100)
        self.assertGreater(sum(1 for r in res if fx(r["Q_load_W"]) > 0.0), 100)
        self.assertTrue(all(self.g["phase5a_reference_output_identical"].values()))

    def test_step_grid_bit_identical(self):
        n = 0
        for rec in self.g["steps"]:
            a, want = rec["inp"], rec["res"]
            tk = Tank(500.0, 2.0, fx(a["u"]), WATER)
            c = CollectorParams(area_m2=fx(a["area"]), fr_tau_alpha=0.75, fr_ul_W_m2K=4.5, g_min_Wm2=10.0)
            T_env = None if a["T_env"] is None else fx(a["T_env"])
            args = (fx(a["T_old"]), fx(a["G"]), fx(a["T_amb"]), fx(a["T_mains"]), fx(a["mdot"]), fx(a["dt"]), tk, c, 75.0, T_env)
            if "error" in want:
                with self.assertRaises(Exception) as cm:
                    step(*args, theta=fx(a["theta"]))
                self.assertEqual(f"{type(cm.exception).__name__}: {cm.exception}", want["error"])
                continue
            r = step(*args, theta=fx(a["theta"]))                                      # pcm=None
            for k, v in want.items():
                got = r.residual_W if k == "residual_W" else getattr(r, k)
                if isinstance(v, bool):
                    self.assertIs(got, v, (n, k))
                else:
                    self.assertEqual(got, fx(v), (n, k, a))                              # exact ==, not isclose
            self.assertEqual((r.Q_pcm_W, r.pcm, r.pcm_solver_evals), (0.0, None, 0))
            n += 1
        self.assertEqual(n + self.g["meta"]["n_step_errors"], self.g["meta"]["n_step_cases"])

    def test_integration_30d_three_regimes_bit_identical(self):
        import hashlib
        import numpy as np
        from src.collector_fpc import collector_from_config
        from src.config_loader import load_config
        from src.demand import load_demand
        from src.io_weather import load_regime_weather
        from src.simulate import run_with_spinup, spinup_settings_from_config
        cfg = load_config("configs/system_assam_fpc.yaml")
        for want in self.g["integrations"]:
            cid = {"C0": 0, "C1": 1, "C2": 2}[want["regime"]]
            w = load_regime_weather(cid, cfg)
            res = run_with_spinup(w.data, tank_mixed.tank_from_config(cfg, volume_L=500), collector_from_config(cfg, area_m2=2),
                                  load_demand(cfg), start_date="2016-01-02", n_days=30, dt_s=300, T_max_C=75,
                                  settings=spinup_settings_from_config(cfg), initial_mode="first_day_mains", theta=1.0,
                                  target_C=50, tol_K=0, T_env_C=None, require_convergence=True)
            h = hashlib.sha256()
            for c in ("T_w_C", "T_out_C", "Q_u_W", "Q_avail_W", "Q_curtailed_W", "Q_load_W", "Q_loss_W", "Q_store_W"):
                h.update(np.ascontiguousarray(res.records[c].to_numpy(dtype="float64")).tobytes())
            with self.subTest(regime=want["regime"]):
                self.assertEqual(h.hexdigest(), want["records_sha256"])
                self.assertEqual(res.metrics["SF"], fx(want["SF"]))
                self.assertEqual(res.T_end_C, fx(want["T_end_C"]))
                self.assertEqual(set(res.closure), set(want["closure"]))                 # no PCM keys leak into water-only
                for k, v in want["closure"].items():
                    self.assertEqual(res.closure[k], fx(v), k)

    def test_golden_equals_phase5a_reference_csv(self):
        txt = {}
        with open(ROOT / "phase5a" / "phase5a_results.csv", newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                txt[row["test_name"]] = row["output"]
        for want, name in zip(self.g["integrations"], ("Test 9 - C0 integration", "Test 10 - C1 integration", "Test 11 - C2 integration")):
            out = txt[name]
            self.assertIn("Solar fraction: " + repr(fx(want["SF"])), out)
            self.assertIn("Collector energy (kWh): " + repr(fx(want["closure"]["E_collector_kWh"])), out)
            self.assertIn("Heat loss (kWh): " + repr(fx(want["closure"]["E_loss_kWh"])), out)
            self.assertIn("Relative energy residual: " + repr(fx(want["closure"]["residual_rel"])), out)

    def test_phase5a_runner_tests_1_to_8_reproduce_reference_output(self):
        spec = importlib.util.spec_from_file_location("phase5a_runner_ro", ROOT / "phase5a" / "run_phase5a_tests.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        ref = {}
        with open(ROOT / "phase5a" / "phase5a_results.csv", newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                ref[row["test_name"]] = row["output"].replace("\r\n", "\n").strip()
        for name, fn in mod.TESTS[:8]:
            buf = io.StringIO()
            with redirect_stdout(buf):
                print("TEST:", name)
                fn()
            with self.subTest(name):
                self.assertEqual(buf.getvalue().replace("\r\n", "\n").strip(), ref[name])


# ======================================================================================================== validation
class TestValidation(unittest.TestCase):
    def setUp(self):
        self.pc = PCMNode.solid_at(SYN, 20.0)

    def call(self, **kw):
        return step(60.0, 0.0, 20.0, 15.0, 0.0, DT, tank(), col(), 75.0, None, 1.0, **kw)

    def test_ua_required_with_pcm_no_default(self):
        with self.assertRaisesRegex(ValueError, "UA_pcm_W_K is required"):
            self.call(pcm=self.pc)

    def test_bad_ua_rejected(self):
        for bad in (-1.0, float("nan"), float("inf")):
            with self.assertRaises(ValueError, msg=str(bad)):
                self.call(pcm=self.pc, UA_pcm_W_K=bad)

    def test_ua_without_pcm_rejected_not_ignored(self):
        with self.assertRaisesRegex(ValueError, "without a pcm node"):
            self.call(UA_pcm_W_K=100.0)

    def test_wrong_pcm_type_rejected(self):
        with self.assertRaises(TypeError):
            self.call(pcm=object(), UA_pcm_W_K=100.0)

    def test_new_arguments_are_keyword_only(self):
        with self.assertRaises(TypeError):
            step(60.0, 0.0, 20.0, 15.0, 0.0, DT, tank(), col(), 75.0, None, 1.0, self.pc, 100.0)

    def test_existing_validation_still_applies_with_pcm(self):
        with self.assertRaises(ValueError):
            step(60.0, 0.0, 20.0, 15.0, 0.0, DT, tank(), col(), 75.0, None, 0.4, pcm=self.pc, UA_pcm_W_K=100.0)
        with self.assertRaises(ValueError):
            step(80.0, 0.0, 20.0, 15.0, 0.0, DT, tank(), col(), 75.0, None, 1.0, pcm=self.pc, UA_pcm_W_K=100.0)

    def test_ua_zero_is_exactly_water_only(self):
        a = step(60.0, 400.0, 20.0, 15.0, 0.03, DT, tank(500.0, 0.8), col(), 75.0, None, 1.0)
        b = step(60.0, 400.0, 20.0, 15.0, 0.03, DT, tank(500.0, 0.8), col(), 75.0, None, 1.0, pcm=self.pc, UA_pcm_W_K=0.0)
        for k in ("T_new_C", "T_mean_C", "Q_u_W", "Q_load_W", "Q_loss_W", "Q_store_W"):
            self.assertEqual(getattr(a, k), getattr(b, k), k)
        self.assertEqual(b.Q_pcm_W, 0.0)
        self.assertEqual(b.pcm.H_J, self.pc.H_J)


# ======================================================================================================== signed bracket
def random_states(n, seed):
    rnd = random.Random(seed)
    out = []
    pr = {k: evidence_props(k, m) for k in ("OM46", "OM49") for m in (50.0, 100.0)}
    for _ in range(n):
        key = rnd.choice(("OM46", "OM49"))
        p = evidence_props(key, rnd.choice((50.0, 75.0, 100.0)), rnd.choice((1.0, 2.0, 3.5, 6.0)))
        kind = rnd.choice(("solid", "liquid", "melting", "freezing"))
        if kind == "solid":
            pc = PCMNode.solid_at(p, rnd.uniform(8.0, p.Tm_C - 0.5))
        elif kind == "liquid":
            pc = PCMNode.liquid_at(p, rnd.uniform(p.T_freeze_C + 0.5, 74.0))
        elif kind == "melting":
            pc = PCMNode.melting_at(p, rnd.uniform(0.05, 0.95))
        else:
            pc = PCMNode.freezing_at(p, rnd.uniform(0.05, 0.95))
        tk = tank(rnd.choice((100.0, 300.0, 500.0)), rnd.choice((0.0, 0.8)))
        c = col(rnd.choice((2.0, 5.0, 7.0)))
        args = (rnd.uniform(10.0, 74.9), rnd.choice((0.0, 5.0, 150.0, 600.0, 950.0)), rnd.uniform(0.0, 38.0), rnd.uniform(10.0, 25.0),
                rnd.choice((0.0, 100.0 / 3600.0)), rnd.choice((60.0, 300.0)), tk, c, 75.0, None)
        UA = rnd.choice((50.0, 150.0, 300.0, 800.0, 2500.0)) * rnd.choice((0.5, 1.0))
        out.append((args, pc, UA))
    return out


class TestSignedBracket(unittest.TestCase):
    def test_charging_root_in_zero_to_Xe(self):
        pc = PCMNode.solid_at(SYN, 20.0)
        r = iso(70.0, pc, 500.0)
        D0 = iso(70.0, pc, 0.0).T_mean_C - 20.0
        Xe = DT * 500.0 * D0
        X = r.Q_pcm_W * DT
        self.assertTrue(0.0 < X <= Xe, (X, Xe))
        self.assertGreater(r.pcm.H_J, pc.H_J)

    def test_discharging_root_in_Xe_to_zero(self):
        pc = PCMNode.liquid_at(SYNL, 70.0)
        r = iso(20.0, pc, 500.0)
        D0 = 20.0 - 70.0
        Xe = DT * 500.0 * D0
        X = r.Q_pcm_W * DT
        self.assertTrue(Xe <= X < 0.0, (X, Xe))                                         # NOT clamped to zero
        self.assertLess(r.pcm.H_J, pc.H_J)
        self.assertGreater(r.T_new_C, 20.0)                                              # the water was heated by the PCM

    def test_equal_temperatures_give_exactly_zero_and_no_iteration(self):
        pc = PCMNode.solid_at(SYN, 40.0)
        r = iso(40.0, pc, 500.0)
        self.assertEqual(r.Q_pcm_W, 0.0)
        self.assertEqual(r.pcm.H_J, pc.H_J)
        self.assertEqual(r.pcm_solver_evals, 1)
        self.assertEqual(r.T_new_C, 40.0)

    def test_bracket_endpoint_has_the_required_sign_and_root_is_inside_random_states(self):
        n_pos = n_neg = 0
        for args, pc, UA in random_states(250, 11):
            for theta in (1.0, 0.5):
                dt = args[5]
                if theta < 1.0 and (1.0 - theta) * 1e9 < 0:      # (placeholder keeps the loop symmetric)
                    continue
                try:
                    _water_core(*args, theta, 0.0, False)
                except ValueError:
                    continue                                       # time-centred step too large for the tank: not a coupling case
                f0, D0 = f_of(0.0, args, pc, UA, theta)
                Xe = dt * UA * D0
                if abs(Xe) < 1e-6:
                    continue
                fe, _ = f_of(Xe, args, pc, UA, theta)
                tol = 1e-7 * abs(Xe) + 1e-6
                if Xe > 0:
                    n_pos += 1
                    self.assertLess(f0, 0.0)
                    self.assertGreaterEqual(fe, -tol, (Xe, fe))
                else:
                    n_neg += 1
                    self.assertGreater(f0, 0.0)
                    self.assertLessEqual(fe, tol, (Xe, fe))
                r = step(*args, theta=theta, pcm=pc, UA_pcm_W_K=UA)
                X = r.Q_pcm_W * dt
                self.assertTrue(min(0.0, Xe) - tol <= X <= max(0.0, Xe) + tol, (X, Xe))
                self.assertLessEqual(abs(r.pcm_solver_residual_J), 1e-6 * max(abs(Xe), 1.0))
        self.assertGreater(n_pos, 100)
        self.assertGreater(n_neg, 100)                                                  # both directions really exercised

    def test_f_strictly_increasing_with_slope_at_least_one(self):
        rnd = random.Random(3)
        for args, pc, UA in random_states(150, 23):
            dt = args[5]
            xs = sorted(rnd.uniform(-4e6, 4e6) for _ in range(30))
            prev = None
            for X in xs:
                f, _ = f_of(X, args, pc, UA)
                if prev is not None:
                    tol = 1e-9 * (abs(f) + abs(prev[1])) + 1e-7
                    self.assertGreaterEqual(f - prev[1], (X - prev[0]) * (1 - 1e-9) - tol, (X, prev))
                prev = (X, f)

    def test_water_and_pcm_maps_are_monotone_across_regimes(self):
        for args, pc, UA in random_states(120, 31):
            xs = [-3e6 + i * 2e5 for i in range(31)]
            Tw = [_water_core(*args, 1.0, X / args[5], False).T_mean_C for X in xs]
            Tp = [pc.peek_temperature_after(X) for X in xs]
            self.assertTrue(all(b <= a + 1e-9 for a, b in zip(Tw, Tw[1:])), "water mean must not increase with X")
            self.assertTrue(all(b >= a - 1e-9 for a, b in zip(Tp, Tp[1:])), "PCM temperature must not decrease with X")

    def test_continuity_at_phase_boundaries(self):
        p = evidence_props("OM46", 50.0, 2.0)
        args = (45.0, 0.0, 20.0, 15.0, 0.0, DT, tank(100.0, 0.0), col(), 75.0, None)
        cases = [(PCMNode.solid_at(p, 40.0), p.H_solid_at_Tm - PCMNode.solid_at(p, 40.0).H_J),        # solid -> melting
                 (PCMNode.melting_at(p, 0.5), p.H_liquid_at_Tm - PCMNode.melting_at(p, 0.5).H_J),     # melting -> liquid
                 (PCMNode.melting_at(p, 0.5), -(PCMNode.melting_at(p, 0.5).H_J - p.H_solid_at_Tm)),   # re-freezing -> solid
                 (PCMNode.liquid_at(p, 60.0), -(PCMNode.liquid_at(p, 60.0).H_J - p.H_liquid_at_Tf)),  # liquid -> freezing
                 (PCMNode.freezing_at(p, 0.5), -(PCMNode.freezing_at(p, 0.5).H_J - p.H_solid_at_Tf)),  # freezing -> solid
                 (PCMNode.freezing_at(p, 0.5), p.H_liquid_at_Tf - PCMNode.freezing_at(p, 0.5).H_J)]   # re-melting -> liquid
        for pc, Xb in cases:
            fa, _ = f_of(Xb - 1e-3, args, pc, 150.0)
            fb, _ = f_of(Xb + 1e-3, args, pc, 150.0)
            self.assertLess(abs(fb - fa), 1e-2, (pc.mode, Xb))

    def test_solver_work_is_small(self):
        worst = 0
        for args, pc, UA in random_states(300, 47):
            r = step(*args, pcm=pc, UA_pcm_W_K=UA)
            worst = max(worst, r.pcm_solver_evals)
        self.assertLessEqual(worst, 60)

    def test_late_time_near_equilibrium_does_not_stall_the_solver(self):
        # regression: with a tolerance floor below the rounding noise of f, steps near equilibrium (D ~ 1e-7 K) failed to converge
        for theta in (1.0, 0.5):
            for UA in (150.0, 5000.0):
                pc, Tw = PCMNode.solid_at(SYN, 20.0), 70.0
                for _ in range(1500):
                    r = iso(Tw, pc, UA, 18.75, theta)
                    Tw, pc = r.T_new_C, r.pcm
                self.assertLess(abs(Tw - pc.T_C), 1e-6)


# ======================================================================================================== directions / reversals
class TestChargingDischargingReversals(unittest.TestCase):
    def run_seq(self, Tw, pc, UA, forcing, tk, area=2.0, T_max=75.0):
        """forcing: list of (G, mdot, T_mains, T_amb). Returns per-step records."""
        rows = []
        for G, md, Tm, Ta in forcing:
            r = step(Tw, G, Ta, Tm, md, DT, tk, col(area), T_max, None, 1.0, pcm=pc, UA_pcm_W_K=UA)
            rows.append(r)
            Tw, pc = r.T_new_C, r.pcm
        return rows

    def test_charging_to_discharging_reversal(self):
        pc = PCMNode.solid_at(SYN, 20.0)
        f = [(0.0, 0.0, 15.0, 20.0)] * 6 + [(0.0, 2.0, 15.0, 20.0)] * 6                  # hot water, then a big cold draw
        rows = self.run_seq(60.0, pc, 500.0, f, tank(100.0, 0.0))
        X = [r.Q_pcm_W for r in rows]
        self.assertGreater(min(X[:3]), 0.0)
        self.assertLess(min(X[6:]), 0.0)                                                 # the PCM then gives heat back
        self.assertEqual(sum(1 for a, b in zip(X, X[1:]) if a * b < 0), 1)             # exactly one reversal

    def test_discharging_to_charging_reversal(self):
        pc = PCMNode.liquid_at(SYNL, 60.0)
        f = [(0.0, 0.0, 15.0, 20.0)] * 1 + [(0.0, 3.0, 15.0, 20.0)] * 4 + [(900.0, 0.0, 15.0, 20.0)] * 12
        rows = self.run_seq(20.0, pc, 500.0, f, tank(100.0, 0.0), area=7.0)
        X = [r.Q_pcm_W for r in rows]
        self.assertLess(X[0], 0.0)
        self.assertGreater(max(X[8:]), 0.0)
        self.assertGreaterEqual(sum(1 for a, b in zip(X, X[1:]) if a * b < 0), 1)

    def test_reversal_inside_melting_plateau_keeps_plateau_temperature(self):
        p = evidence_props("OM46", 50.0, 2.0)
        pc, Tw = PCMNode.melting_at(p, 0.5), 60.0
        tk = tank(1000.0, 0.0)
        for _ in range(3):                                                               # hot water: melts further
            r = iso(Tw, pc, 150.0, tk=tk)
            self.assertEqual(r.pcm.mode, MELTING)
            self.assertEqual(r.pcm.T_C, p.Tm_C)
            self.assertGreater(r.pcm.liquid_fraction, pc.liquid_fraction)
            Tw, pc = r.T_new_C, r.pcm
        lf = pc.liquid_fraction
        r = iso(30.0, pc, 150.0, tk=tk)                                                  # cold water: re-freezes at Tm
        self.assertEqual(r.pcm.mode, MELTING)
        self.assertEqual(r.pcm.T_C, p.Tm_C)
        self.assertLess(r.pcm.liquid_fraction, lf)
        self.assertLess(r.Q_pcm_W, 0.0)

    def test_reversal_inside_freezing_plateau_keeps_plateau_temperature(self):
        p = evidence_props("OM46", 50.0, 2.0)
        pc = PCMNode.freezing_at(p, 0.5)
        tk = tank(1000.0, 0.0)
        r = iso(30.0, pc, 150.0, tk=tk)                                                  # cold water: keeps freezing at Tf
        self.assertEqual((r.pcm.mode, r.pcm.T_C), (FREEZING, p.T_freeze_C))
        self.assertLess(r.pcm.liquid_fraction, pc.liquid_fraction)
        r2 = iso(60.0, r.pcm, 150.0, tk=tk)                                              # hot water: re-melts at Tf
        self.assertEqual((r2.pcm.mode, r2.pcm.T_C), (FREEZING, p.T_freeze_C))
        self.assertGreater(r2.pcm.liquid_fraction, r.pcm.liquid_fraction)

    def equilibrium_T(self, Tw0, pc, C_w):
        """Independent reference: bisection on the total-energy balance using only the PCM node's enthalpy map."""
        lo, hi = -1e9, 1e9
        for _ in range(200):
            X = 0.5 * (lo + hi)
            if Tw0 - X / C_w - pc.peek_temperature_after(X) > 0:
                lo = X
            else:
                hi = X
        return Tw0 - 0.5 * (lo + hi) / C_w, 0.5 * (lo + hi)

    def approach(self, Tw, pc, UA, tk, n=600, theta=1.0):
        Tp_hist, Tw_hist, D = [], [], []
        for _ in range(n):
            r = iso(Tw, pc, UA, DT, theta, tk)
            Tw, pc = r.T_new_C, r.pcm
            Tw_hist.append(Tw)
            D.append(r.T_mean_C - (theta * pc.T_C + (1 - theta) * Tp_hist[-1] if Tp_hist else r.T_mean_C - pc.T_C))
            Tp_hist.append(pc.T_C)
        return Tw, pc, D

    def test_equilibrium_from_water_hotter_side(self):
        tk = tank(100.0, 0.0)
        pc0 = PCMNode.solid_at(SYN, 20.0)
        Teq, Xeq = self.equilibrium_T(70.0, pc0, tk.capacity_J_K)
        Tw, pc, _ = self.approach(70.0, pc0, 300.0, tk)
        self.assertAlmostEqual(Tw, Teq, places=6)
        self.assertAlmostEqual(pc.T_C, Teq, places=6)
        self.assertAlmostEqual(pc.H_J - pc0.H_J, Xeq, delta=1e-3)

    def test_equilibrium_from_pcm_hotter_side(self):
        tk = tank(100.0, 0.0)
        pc0 = PCMNode.liquid_at(SYNL, 70.0)
        Teq, Xeq = self.equilibrium_T(20.0, pc0, tk.capacity_J_K)
        Tw, pc, _ = self.approach(20.0, pc0, 300.0, tk)
        self.assertAlmostEqual(Tw, Teq, places=6)
        self.assertAlmostEqual(pc.T_C, Teq, places=6)
        self.assertAlmostEqual(pc.H_J - pc0.H_J, Xeq, delta=1e-3)
        self.assertLess(Xeq, 0.0)

    def test_equilibrium_on_the_melting_plateau_from_both_sides(self):
        p = evidence_props("OM46", 100.0, 2.0)
        tk = tank(100.0, 0.0)
        # (a) hot water melts part of the PCM and ends on the plateau; (b) a half-melted PCM with cold water refreezes partly
        for Tw0, pc0, expect_sign in ((70.0, PCMNode.solid_at(p, 20.0), +1), (30.0, PCMNode.melting_at(p, 0.5), -1)):
            Teq, Xeq = self.equilibrium_T(Tw0, pc0, tk.capacity_J_K)
            Tw, pc, _ = self.approach(Tw0, pc0, 300.0, tk, n=1500)
            with self.subTest(Tw0=Tw0):
                self.assertEqual(pc.mode, MELTING)
                self.assertAlmostEqual(Teq, p.Tm_C, places=9)
                self.assertAlmostEqual(Tw, p.Tm_C, places=6)
                self.assertAlmostEqual(pc.H_J - pc0.H_J, Xeq, delta=1e-2)
                self.assertEqual(math.copysign(1, Xeq), expect_sign)

    def test_difference_never_changes_sign_within_a_step_and_shrinks(self):
        for args, pc, UA in random_states(250, 59):
            r = step(*args, pcm=pc, UA_pcm_W_K=UA)
            _, D0 = f_of(0.0, args, pc, UA)
            D1 = r.T_mean_C - r.pcm.T_C
            if abs(D0) < 1e-9:
                continue
            self.assertGreaterEqual(D0 * D1, -1e-9)                                      # same sign (no overshoot, theta=1)
            self.assertLessEqual(abs(D1), abs(D0) + 1e-9)
            self.assertAlmostEqual(D1, r.Q_pcm_W / UA, delta=1e-6 * max(1.0, abs(D0)))  # D(X*) = X*/(dt*UA)


# ======================================================================================================== full energy balance
def independent_balance(tk, area, UA_p, T_max, rows):
    """Re-derive every energy term from the recorded temperatures and the physical formulas (not from StepResult sums).

    rows: list of (args_used, StepResult). Returns J totals: collector, load, loss, curtailed-identity gap."""
    c = col(area)
    cp = tk.water.cp_J_kgK
    E_col = E_load = E_loss = gap = 0.0
    for (G, Ta, Tmn, md, T_env), r in rows:
        Tth = r.T_mean_C
        if r.limited_by_Tmax:
            Qu = r.Q_u_W                                         # controller-modulated: delivered power is the hold power
        elif r.pump_on:
            Qu = area * (0.75 * G - 4.5 * (Tth - Ta))             # HWB at the tank mean temperature
            assert abs(Qu - r.Q_u_W) <= 1e-9 * max(1.0, abs(Qu)), (Qu, r.Q_u_W)
        else:
            Qu = 0.0
        E_col += Qu * DT
        E_load += md * cp * (Tth - Tmn) * DT
        E_loss += tk.UA_W_K * (Tth - (Ta if T_env is None else T_env)) * DT
        gap += (r.Q_avail_W - r.Q_u_W - r.Q_curtailed_W) * DT
    return E_col, E_load, E_loss, gap


def diurnal(h, day_draws=True):
    G = 900.0 * max(0.0, math.sin(math.pi * (h % 24 - 6.0) / 12.0)) if 6.0 <= h % 24 <= 18.0 else 0.0
    md = 100.0 / 3600.0 if day_draws and ((6.5 <= h % 24 < 7.5) or (18.5 <= h % 24 < 19.5)) else 0.0
    return G, 25.0 + 6.0 * math.sin(math.pi * (h % 24 - 9.0) / 12.0), 18.0, md


def run_ledgered(pc, UA, area, hours, T0=20.0, tk=None, T_max=75.0, h0=0.0):
    tk = tk or tank(500.0, 0.8)
    led, Tw, rows, nodes = EnergyLedger(), T0, [], [pc]
    for i in range(int(hours * 3600 / DT)):
        G, Ta, Tmn, md = diurnal(h0 + i * DT / 3600.0)
        r = step(Tw, G, Ta, Tmn, md, DT, tk, col(area), T_max, None, 1.0, pcm=pc, UA_pcm_W_K=UA)
        led.add_step(r, DT)
        rows.append(((G, Ta, Tmn, md, None), r))
        Tw, pc = r.T_new_C, r.pcm
        nodes.append(pc)
    return led, tk, T0, Tw, rows, nodes


class TestFullEnergyBalance(unittest.TestCase):
    """Safeguard 2: closure of collector - draw - loss = d(water) + d(PCM enthalpy), with every term obtained independently
    of the water<->PCM exchange (PCM enthalpy change from the NODE, other terms recomputed from temperatures)."""

    def check_balance(self, pc0, UA, area, hours, T0=20.0, h0=0.0, tk=None, T_max=75.0):
        led, tk, T0, T_end, rows, nodes = run_ledgered(pc0, UA, area, hours, T0, tk, T_max, h0)
        dH = nodes[-1].H_J - nodes[0].H_J                                                # from the node, not from sum(X)
        cl = led.closure(tk.capacity_J_K, T0, T_end, dH_pcm_J=dH)
        E_col, E_load, E_loss, gap = independent_balance(tk, area, UA, T_max, rows)
        dU = tk.capacity_J_K * (T_end - T0)
        indep_resid = E_col - E_load - E_loss - dU - dH
        scale = max(abs(E_col), abs(E_load) + abs(E_loss), abs(dH), 1.0)
        return dict(cl=cl, indep_resid=indep_resid, rel=abs(indep_resid) / scale, dH=dH, dU=dU, E_col=E_col, E_load=E_load,
                    E_loss=E_loss, rows=rows, nodes=nodes, led=led, gap=gap)

    def test_three_day_balance_with_both_directions(self):
        p = evidence_props("OM46", 50.0, 2.0)
        res = self.check_balance(PCMNode.solid_at(p, 20.0), 3.0 * 50.0, 5.0, 72.0)
        X = [r.Q_pcm_W for _, r in res["rows"]]
        self.assertGreater(sum(1 for x in X if x > 0), 100)                              # charging happened
        self.assertGreater(sum(1 for x in X if x < 0), 100)                              # discharging happened
        self.assertLess(res["rel"], 1e-12)
        self.assertLess(res["cl"]["residual_rel"], 1e-12)
        self.assertLess(abs(res["cl"]["pcm_ledger_gap_J"]), 1e-4)                        # ledger's sum(X) == node enthalpy change
        self.assertLess(res["led"].max_step_residual_W, 1e-8)
        self.assertGreater(res["E_col"], 1e8)                                            # the balance is not vacuous
        self.assertGreater(res["E_load"], 1e7)
        self.assertGreater(res["E_loss"], 1e6)
        self.assertGreater(abs(res["dH"]), 1e5)
        res["nodes"][-1].check_consistency()
        n = res["nodes"][-1]
        self.assertAlmostEqual(n.E_in_J - n.E_out_J, res["dH"], delta=1e-3)             # node counters agree too

    def test_charging_window_balance(self):
        p = evidence_props("OM46", 50.0, 2.0)
        res = self.check_balance(PCMNode.solid_at(p, 20.0), 150.0, 5.0, 10.0, h0=6.0)   # 06:00-16:00 sun + a morning draw
        self.assertGreater(res["dH"], 1e6)                                               # net charging (more than 1 MJ)
        self.assertGreater(sum(1 for _, r in res["rows"] if r.Q_pcm_W > 0), 50)
        self.assertLess(res["rel"], 1e-12)
        self.assertLess(res["cl"]["residual_rel"], 1e-12)

    def test_discharging_window_balance(self):
        p = evidence_props("OM46", 50.0, 2.0)
        # first charge for a day, then start from that state and run the evening/night with draws and no sun
        led, tk, T0, Tw, rows, nodes = run_ledgered(PCMNode.solid_at(p, 20.0), 150.0, 5.0, 16.0, h0=6.0)   # until 22:00
        res = self.check_balance(nodes[-1], 150.0, 5.0, 8.0, T0=Tw, h0=22.0)            # 22:00-06:00: no sun, no draw
        self.assertLess(res["dH"], -1e5)                                                 # net discharge
        self.assertGreater(sum(1 for _, r in res["rows"] if r.Q_pcm_W < 0), 50)
        self.assertLess(res["rel"], 1e-12)
        self.assertLess(res["cl"]["residual_rel"], 1e-12)

    def test_balance_with_water_hold_and_curtailment(self):
        p = evidence_props("OM46", 100.0, 2.0)
        res = self.check_balance(PCMNode.solid_at(p, 30.0), 300.0, 7.0, 36.0, T0=60.0, tk=tank(150.0, 0.8))
        self.assertGreater(sum(1 for _, r in res["rows"] if r.limited_by_Tmax), 10)      # the 75 C hold really engaged
        self.assertLess(res["rel"], 1e-11)
        self.assertLess(res["cl"]["residual_rel"], 1e-11)
        self.assertLess(abs(res["cl"]["avail_identity_gap_J"]), 1e-3)                    # E_avail = E_collector + E_curtailed
        self.assertLess(abs(res["gap"]), 1e-3)

    def test_balance_closes_whatever_the_solver_tolerance(self):
        p = evidence_props("OM49", 75.0, 3.5)
        old = tank_mixed._PCM_REL_TOL
        try:
            tank_mixed._PCM_REL_TOL = 1e-3                                               # deliberately sloppy root-finding
            res = self.check_balance(PCMNode.solid_at(p, 20.0), 225.0, 5.0, 36.0)
        finally:
            tank_mixed._PCM_REL_TOL = old
        self.assertLess(res["rel"], 1e-12)                                               # one shared X => exact regardless
        self.assertLess(abs(res["cl"]["pcm_ledger_gap_J"]), 1e-4)

    def test_per_step_residual_is_rounding_level_for_random_states(self):
        for args, pc, UA in random_states(250, 71):
            r = step(*args, pcm=pc, UA_pcm_W_K=UA)
            self.assertLess(abs(r.residual_W), 1e-7, (r.residual_W, r.Q_pcm_W))
            self.assertAlmostEqual(r.pcm.H_J - pc.H_J, r.Q_pcm_W * args[5], delta=1e-6,
                                   msg="PCM enthalpy change equals the X removed from the water")

    def test_energy_balance_nonvacuous_mutation_guard(self):
        # the balance must FAIL if PCM enthalpy is left out: here the PCM stored a lot of energy
        p = evidence_props("OM46", 50.0, 2.0)
        res = self.check_balance(PCMNode.solid_at(p, 20.0), 150.0, 5.0, 10.0, h0=6.0)
        without_pcm = abs(res["E_col"] - res["E_load"] - res["E_loss"] - res["dU"])
        self.assertGreater(without_pcm, 1e6)


# ======================================================================================================== phase transitions
class TestPhaseTransitionsInTank(unittest.TestCase):
    def test_melting_sequence_plateau_and_energy_om46(self):
        p = evidence_props("OM46", 50.0, 2.0)
        tk = tank(20000.0, 0.0)                                                          # huge tank: water stays ~ constant
        Tw, pc, modes = 70.0, PCMNode.solid_at(p, 25.0), []
        for _ in range(400):
            r = iso(Tw, pc, 150.0, tk=tk)
            if pc.mode == MELTING and r.pcm.mode == MELTING:
                self.assertEqual(r.pcm.T_C, p.Tm_C)                                      # plateau at Tm exactly
            Tw, pc = r.T_new_C, r.pcm
            modes.append(pc.mode)
            if pc.mode == LIQUID and pc.T_C > p.Tm_C + 1.0:
                break
        order = [m for i, m in enumerate(modes) if i == 0 or m != modes[i - 1]]
        self.assertEqual(order, [SOLID, MELTING, LIQUID])
        self.assertAlmostEqual(pc.latent_charged_J, p.latent_capacity_J, delta=1e-6 * p.latent_capacity_J)

    def test_freezing_sequence_hysteresis_and_latent_release(self):
        p = evidence_props("OM46", 50.0, 2.0)
        tk = tank(20000.0, 0.0)
        pc, Tw, seen_freeze_T = PCMNode.liquid_at(p, 60.0), 30.0, set()
        for _ in range(900):
            r = iso(Tw, pc, 150.0, tk=tk)
            if r.pcm.mode == FREEZING:
                seen_freeze_T.add(r.pcm.T_C)
            Tw, pc = r.T_new_C, r.pcm
            if pc.mode == SOLID:
                break
        self.assertEqual(seen_freeze_T, {p.T_freeze_C})                                  # plateau at Tm - supercooling
        self.assertEqual(pc.mode, SOLID)
        self.assertAlmostEqual(pc.latent_discharged_J, p.latent_heat_freezing_J_kg * p.mass_kg,
                               delta=1e-6 * p.latent_capacity_J)

    def test_hysteresis_band_neither_melts_nor_freezes(self):
        p = evidence_props("OM46", 50.0, 2.0)                                            # band: T_freeze=Tm-2 < T < Tm
        band_T = p.Tm_C - 1.0
        tk = tank(20000.0, 0.0)
        pc, Tw = PCMNode.solid_at(p, 30.0), band_T
        for _ in range(60):
            r = iso(Tw, pc, 150.0, tk=tk)
            Tw, pc = r.T_new_C, r.pcm
        self.assertEqual(pc.mode, SOLID)                                                 # warmed to the band, never melts
        self.assertAlmostEqual(pc.T_C, band_T, delta=0.05)
        pc, Tw = PCMNode.liquid_at(p, 60.0), band_T
        for _ in range(60):
            r = iso(Tw, pc, 150.0, tk=tk)
            Tw, pc = r.T_new_C, r.pcm
        self.assertEqual(pc.mode, LIQUID)                                                # cooled to the band, never freezes
        self.assertGreater(pc.T_C, p.T_freeze_C)

    def test_om49_supercooling_cases_set_the_freezing_plateau(self):
        for sc in (1.0, 3.5, 6.0):
            p = evidence_props("OM49", 75.0, sc)
            tk = tank(20000.0, 0.0)
            pc, Tw, temps = PCMNode.liquid_at(p, 60.0), 20.0, set()
            for _ in range(2000):
                r = iso(Tw, pc, 225.0, tk=tk)
                if r.pcm.mode == FREEZING:
                    temps.add(r.pcm.T_C)
                Tw, pc = r.T_new_C, r.pcm
                if pc.mode == SOLID:
                    break
            with self.subTest(supercooling=sc):
                self.assertEqual(temps, {p.Tm_C - sc})
                self.assertEqual(pc.mode, SOLID)

    def test_full_cycle_in_tank_counts_one_cycle(self):
        p = evidence_props("OM46", 50.0, 2.0)
        tk = tank(20000.0, 0.0)
        pc = PCMNode.solid_at(p, 25.0)
        for Tw in (70.0, 25.0):
            for _ in range(2000):
                r = iso(Tw, pc, 150.0, tk=tk)
                pc = r.pcm
                if (Tw > 60 and pc.mode == LIQUID and pc.T_C > Tw - 0.5) or (Tw < 30 and pc.mode == SOLID and pc.T_C < Tw + 0.5):
                    break
        self.assertEqual(pc.n_complete_cycles, 1)
        pc.check_consistency()

    def test_plateau_exchange_obeys_the_coupling_equation(self):
        p = evidence_props("OM46", 50.0, 2.0)
        tk = tank(500.0, 0.0)
        pc, Tw = PCMNode.melting_at(p, 0.3), 60.0
        r = iso(Tw, pc, 150.0, tk=tk)
        self.assertEqual(r.pcm.mode, MELTING)
        self.assertAlmostEqual(r.Q_pcm_W * DT, DT * 150.0 * (r.T_mean_C - p.Tm_C), delta=1e-6)   # X = dt*UA*(T_w - Tm)


# ======================================================================================================== UA sensitivity
class TestUASensitivity(unittest.TestCase):
    def one_hour(self, p, u, theta=1.0):
        tk = tank(100.0, 0.0)
        pc, Tw, Q = PCMNode.solid_at(p, 25.0), 70.0, 0.0
        for _ in range(12):
            r = iso(Tw, pc, u * p.mass_kg, DT, theta, tk)
            Tw, pc, Q = r.T_new_C, r.pcm, Q + r.Q_pcm_W * DT
        return Tw, pc, Q, tk

    def test_more_conductance_gives_faster_exchange_and_energy_conserved(self):
        for mass in (50.0, 75.0, 100.0):
            p = evidence_props("OM46", mass, 2.0)
            Qs = []
            for u in (1.0, 3.0, 8.0):
                Tw, pc, Q, tk = self.one_hour(p, u)
                Qs.append(Q)
                self.assertAlmostEqual(tk.capacity_J_K * (Tw - 70.0) + (pc.H_J - PCMNode.solid_at(p, 25.0).H_J), 0.0, delta=1e-3)
                self.assertAlmostEqual(Q, pc.H_J - PCMNode.solid_at(p, 25.0).H_J, delta=1e-3)
            with self.subTest(mass=mass):
                self.assertTrue(Qs[0] < Qs[1] < Qs[2], Qs)

    def test_same_long_time_state_for_every_u_including_the_artificial_50(self):
        p = evidence_props("OM46", 50.0, 2.0)
        tk = tank(100.0, 0.0)
        ends = []
        for u in (1.0, 3.0, 8.0, 50.0):
            pc, Tw = PCMNode.solid_at(p, 25.0), 70.0
            for _ in range(2500):
                r = iso(Tw, pc, u * p.mass_kg, DT, 1.0, tk)
                Tw, pc = r.T_new_C, r.pcm
            ends.append((Tw, pc.H_J, pc.mode))
        for e in ends[1:]:
            self.assertEqual(e[2], ends[0][2])
            self.assertAlmostEqual(e[0], ends[0][0], delta=1e-4)
            self.assertAlmostEqual(e[1], ends[0][1], delta=5.0)

    def test_theta_half_is_a_conserving_sensitivity(self):
        p = evidence_props("OM46", 50.0, 2.0)
        for u in (1.0, 3.0, 8.0):
            Tw, pc, Q, tk = self.one_hour(p, u, theta=0.5)
            self.assertAlmostEqual(tk.capacity_J_K * (Tw - 70.0) + (pc.H_J - PCMNode.solid_at(p, 25.0).H_J), 0.0, delta=1e-3)
            Tw1, pc1, Q1, _ = self.one_hour(p, u, theta=1.0)
            with self.subTest(u=u):
                self.assertLess(abs(Q - Q1) / Q1, 0.25)                                  # same physics, different time scheme


# ======================================================================================================== stiffness / refinement
class TestStiffnessAndRefinement(unittest.TestCase):
    def two_body(self, u, dt, theta, T_tot=600.0):
        tk = tank(100.0, 0.0)
        pc, Tw, Q = PCMNode.solid_at(SYN, 20.0), 70.0, 0.0
        for _ in range(int(round(T_tot / dt))):
            r = iso(Tw, pc, u * SYN.mass_kg, dt, theta, tk)
            Tw, pc, Q = r.T_new_C, r.pcm, Q + r.Q_pcm_W * dt
        Cw, Cp = tk.capacity_J_K, SYN.mass_kg * SYN.cp_solid_J_kgK
        lam = u * SYN.mass_kg * (1 / Cw + 1 / Cp)
        Qex = 50.0 * (1 - math.exp(-lam * T_tot)) / (1 / Cw + 1 / Cp)
        return (Q - Qex) / Qex, lam

    def test_backward_euler_matches_its_closed_form_recursion(self):
        tk = tank(100.0, 0.0)
        Cw, Cp = tk.capacity_J_K, SYN.mass_kg * SYN.cp_solid_J_kgK
        for u in (1.0, 3.0, 8.0, 50.0):
            UA = u * SYN.mass_kg
            lam = UA * (1 / Cw + 1 / Cp)
            pc, Tw = PCMNode.solid_at(SYN, 20.0), 70.0
            for k in range(1, 6):
                r = iso(Tw, pc, UA, DT, 1.0, tk)
                Tw, pc = r.T_new_C, r.pcm
                with self.subTest(u=u, k=k):
                    self.assertAlmostEqual((Tw - pc.T_C) / (50.0 / (1 + lam * DT) ** k), 1.0, places=10)

    def test_theta_half_matches_crank_nicolson_recursion(self):
        tk = tank(100.0, 0.0)
        Cw, Cp = tk.capacity_J_K, SYN.mass_kg * SYN.cp_solid_J_kgK
        for u in (1.0, 8.0):
            UA = u * SYN.mass_kg
            lam = UA * (1 / Cw + 1 / Cp)
            fac = (1 - 0.5 * lam * DT) / (1 + 0.5 * lam * DT)
            pc, Tw = PCMNode.solid_at(SYN, 20.0), 70.0
            for k in range(1, 5):
                r = iso(Tw, pc, UA, DT, 0.5, tk)
                Tw, pc = r.T_new_C, r.pcm
                with self.subTest(u=u, k=k):
                    self.assertAlmostEqual((Tw - pc.T_C) / (50.0 * fac ** k), 1.0, places=9)

    def test_refinement_backward_euler_first_order_at_u_1_3_8(self):
        for u in (1.0, 3.0, 8.0):
            errs = [self.two_body(u, dt, 1.0)[0] for dt in (300.0, 150.0, 75.0, 37.5, 18.75)]
            with self.subTest(u=u):
                self.assertTrue(all(e < 0 for e in errs))                                # BE under-transfers heat
                self.assertTrue(all(abs(a) > abs(b) for a, b in zip(errs, errs[1:])))
                order = math.log(abs(errs[-2] / errs[-1]), 2)
                self.assertTrue(0.9 <= order <= 1.1, order)

    def test_refinement_theta_half_second_order_at_u_1_3_8(self):
        for u in (1.0, 3.0, 8.0):
            errs = [self.two_body(u, dt, 0.5)[0] for dt in (300.0, 150.0, 75.0, 37.5, 18.75)]
            with self.subTest(u=u):
                self.assertTrue(all(abs(a) > abs(b) for a, b in zip(errs, errs[1:])))
                order = math.log(abs(errs[-2] / errs[-1]), 2)
                self.assertTrue(1.9 <= order <= 2.1, order)
                self.assertLess(abs(errs[0]), abs(self.two_body(u, 300.0, 1.0)[0]))      # CN more accurate than BE at dt=300

    def test_u50_is_stable_bounded_and_conserving_at_dt_300(self):
        tk = tank(100.0, 0.0)
        Teq = (tk.capacity_J_K * 70.0 + SYN.mass_kg * SYN.cp_solid_J_kgK * 20.0) / (tk.capacity_J_K + SYN.mass_kg * SYN.cp_solid_J_kgK)
        H0 = PCMNode.solid_at(SYN, 20.0).H_J
        for theta in (1.0, 0.5):
            pc, Tw = PCMNode.solid_at(SYN, 20.0), 70.0
            for _ in range(60):
                r = iso(Tw, pc, 50.0 * SYN.mass_kg, DT, theta, tk)
                Tw, pc = r.T_new_C, r.pcm
                with self.subTest(theta=theta):
                    self.assertTrue(math.isfinite(Tw) and -5.0 < Tw < 120.0)             # theta=0.5 oscillates but stays bounded
                    self.assertAlmostEqual(tk.capacity_J_K * (Tw - 70.0) + pc.H_J - H0, 0.0, delta=1e-2)
            self.assertAlmostEqual(Tw, Teq, places=6)

    def latent_run(self, dt, theta, u, T_tot=3600.0):
        p = evidence_props("OM46", 50.0, 2.0)
        tk = tank(100.0, 0.0)
        pc, Tw = PCMNode.solid_at(p, 25.0), 70.0
        for _ in range(int(round(T_tot / dt))):
            r = iso(Tw, pc, u * p.mass_kg, dt, theta, tk)
            Tw, pc = r.T_new_C, r.pcm
        return Tw, pc.liquid_fraction

    def test_refinement_with_phase_change_against_fine_reference(self):
        for u in (1.0, 3.0, 8.0):
            ref = self.latent_run(300.0 / 128.0, 1.0, u)
            errs = [abs(self.latent_run(dt, 1.0, u)[0] - ref[0]) for dt in (300.0, 150.0, 75.0)]
            with self.subTest(u=u):
                self.assertTrue(errs[0] > errs[1] > errs[2], errs)
                self.assertLess(errs[0], 1.0)                                            # water temperature within 1 K at dt=300

    def test_theta_half_with_phase_change_is_conserving_and_close(self):
        for u in (1.0, 3.0, 8.0):
            ref = self.latent_run(300.0 / 128.0, 1.0, u)
            a = self.latent_run(300.0, 0.5, u)
            with self.subTest(u=u):
                self.assertLess(abs(a[0] - ref[0]), 1.0)


# ======================================================================================================== pump-off / hold
class TestPumpOffAndHold(unittest.TestCase):
    def test_hold_engages_with_pcm_and_pcm_reduces_curtailment(self):
        p = evidence_props("OM46", 100.0, 2.0)
        tk = tank(150.0, 0.8)
        pc = PCMNode.liquid_at(p, 60.0)
        base = step(74.9, 950.0, 30.0, 18.0, 0.0, DT, tk, col(7.0), 75.0, None, 1.0)
        r = step(74.9, 950.0, 30.0, 18.0, 0.0, DT, tk, col(7.0), 75.0, None, 1.0, pcm=pc, UA_pcm_W_K=100.0)     # ~1.5 kW into the PCM < ~3.6 kW collector
        self.assertTrue(base.limited_by_Tmax and r.limited_by_Tmax)
        self.assertEqual(r.T_new_C, 75.0)
        self.assertGreater(r.Q_pcm_W, 0.0)
        self.assertGreater(r.Q_u_W, base.Q_u_W)                                          # collector now also feeds the PCM
        self.assertLess(r.Q_curtailed_W, base.Q_curtailed_W)
        self.assertAlmostEqual(r.Q_avail_W - r.Q_u_W - r.Q_curtailed_W, 0.0, delta=1e-9)
        self.assertLess(abs(r.residual_W), 1e-8)

    def test_pump_off_resolve_with_pcm(self):
        p = evidence_props("OM46", 50.0, 2.0)
        pc = PCMNode.solid_at(p, 20.0)
        r = step(60.0, 40.0, 30.0, 18.0, 0.0, DT, tank(150.0, 0.8), col(2.0), 75.0, None, 1.0, pcm=pc, UA_pcm_W_K=150.0)
        self.assertFalse(r.pump_on)
        self.assertEqual(r.Q_u_W, 0.0)
        self.assertGreater(r.Q_pcm_W, 0.0)
        self.assertLess(abs(r.residual_W), 1e-8)

    def test_pump_cut_off_inside_the_solve_stays_continuous(self):
        # weak sun + PCM sink: the pump-on solution becomes negative at large X; the result must still be consistent
        p = evidence_props("OM46", 100.0, 2.0)
        pc = PCMNode.solid_at(p, 15.0)
        for G in (30.0, 60.0, 120.0):
            r = step(55.0, G, 25.0, 18.0, 0.0, DT, tank(100.0, 0.8), col(2.0), 75.0, None, 1.0, pcm=pc, UA_pcm_W_K=300.0)
            with self.subTest(G=G):
                self.assertLess(abs(r.residual_W), 1e-8)
                self.assertGreaterEqual(r.Q_u_W, 0.0)

    def test_discharge_that_would_exceed_the_high_limit_raises_and_does_not_clip(self):
        p = evidence_props("OM46", 100.0, 2.0)
        hot = PCMNode.liquid_at(p, 120.0)                                                # unphysical for this model, forces the case
        H, E_in, E_out = hot.H_J, hot.E_in_J, hot.E_out_J
        with self.assertRaises(PCMCouplingError):
            step(74.0, 0.0, 20.0, 15.0, 0.0, DT, tank(20.0, 0.0), col(), 75.0, None, 1.0, pcm=hot, UA_pcm_W_K=3000.0)
        self.assertEqual((hot.H_J, hot.E_in_J, hot.E_out_J), (H, E_in, E_out))           # caller's node untouched by the failure


# ======================================================================================================== non-corruption
class TestNonMutation(unittest.TestCase):
    def snap(self, n):
        return (n.mode, n.H_J, n.E_in_J, n.E_out_J, n.latent_charged_J, n.latent_discharged_J, n.n_complete_cycles)

    def test_input_node_not_mutated_and_result_is_a_distinct_copy(self):
        p = evidence_props("OM46", 50.0, 2.0)
        for pc in (PCMNode.solid_at(p, 30.0), PCMNode.melting_at(p, 0.5), PCMNode.liquid_at(p, 60.0), PCMNode.freezing_at(p, 0.4)):
            before = self.snap(pc)
            r = iso(55.0, pc, 150.0, tk=tank(100.0, 0.0))
            self.assertEqual(self.snap(pc), before)
            self.assertIsNot(r.pcm, pc)

    def test_counters_booked_once_per_step(self):
        p = evidence_props("OM46", 50.0, 2.0)
        pc = PCMNode.solid_at(p, 30.0)
        r = iso(70.0, pc, 150.0, tk=tank(100.0, 0.0))
        self.assertAlmostEqual(r.pcm.E_in_J - pc.E_in_J, r.Q_pcm_W * DT, delta=1e-6)    # one add_energy, not one per solver trial
        self.assertEqual(r.pcm.E_out_J, pc.E_out_J)
        r2 = iso(15.0, r.pcm, 150.0, tk=tank(100.0, 0.0))
        self.assertAlmostEqual(r2.pcm.E_out_J - r.pcm.E_out_J, -r2.Q_pcm_W * DT, delta=1e-6)

    def test_repeated_calls_are_identical_no_hidden_state(self):
        p = evidence_props("OM46", 50.0, 2.0)
        pc = PCMNode.melting_at(p, 0.5)
        a = iso(55.0, pc, 150.0, tk=tank(100.0, 0.0))
        b = iso(55.0, pc, 150.0, tk=tank(100.0, 0.0))
        self.assertEqual((a.T_new_C, a.Q_pcm_W, a.pcm.H_J, a.pcm_solver_evals), (b.T_new_C, b.Q_pcm_W, b.pcm.H_J, b.pcm_solver_evals))

    def test_failed_step_leaves_the_node_usable(self):
        p = evidence_props("OM46", 50.0, 2.0)
        pc = PCMNode.solid_at(p, 30.0)
        before = self.snap(pc)
        with self.assertRaises(ValueError):
            iso(55.0, pc, -1.0)
        self.assertEqual(self.snap(pc), before)
        self.assertTrue(iso(55.0, pc, 150.0, tk=tank(100.0, 0.0)).Q_pcm_W > 0.0)


if __name__ == "__main__":
    unittest.main()
