"""
twin/core.py - Objective 4 (Assam) software-in-the-loop digital twin, pure numpy.

An INDEPENDENT re-implementation of the frozen Objective 2 single-node plant (tank + PCM node + HWB collector + shield), the sensor model,
the observation builder, the frozen Objective 3 policies (PPO / SAC / DQN, forward passes from exported weights) and the safety interlock.
It reads only export/r{k}/*.json|csv; it imports nothing from the Objective 2 / 3 code. The MATLAB twin of the other states is replaced by
this Python twin (MATLAB is not installed here); the method is the same: sensors -> observation -> policy -> interlock -> plant.
"""
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

TREF = 0.0
EXPORT = Path(__file__).resolve().parents[1] / "export"


# ----------------------------------------------------------------------------------------------- parameters
def load_params(cid, pcm_override=None, flow_mult=1.0):
    P = json.load(open(EXPORT / f"r{cid}" / "plant_params.json"))
    if pcm_override:
        P["pcm"].update(pcm_override)
    if flow_mult != 1.0:
        P["flows"] = [f * flow_mult if i else 0.0 for i, f in enumerate(P["flows"])]
        P["flows"][1], P["flows"][3] = P["flows"][1], P["flows"][3]
    P["weather"] = pd.read_csv(EXPORT / f"r{cid}" / "weather_2023.csv")
    return P


def load_policy(cid, algo):
    return json.load(open(EXPORT / f"r{cid}" / f"policy_{algo}.json"))


# ----------------------------------------------------------------------------------------------- policies (numpy forward passes)
def _lin(x, l):
    return np.asarray(l["W"]) @ x + np.asarray(l["b"])


def policy_action(pol, obs):
    """-> (pump_on, pcm_mode) exactly as the training wrappers decode them."""
    x = np.asarray(obs, dtype=np.float64)
    if pol["algo"] == "ppo":
        for l in pol["hidden"]:
            x = np.tanh(_lin(x, l))
        z = _lin(x, pol["out"])
        return int(np.argmax(z[:2])), int(np.argmax(z[2:6]))
    if pol["algo"] == "dqn":
        for l in pol["layers"]:
            x = np.maximum(_lin(x, l), 0.0)
        a = int(np.argmax(_lin(x, pol["out"])))
        return a // 4, a % 4
    for l in pol["hidden"]:
        x = np.maximum(_lin(x, l), 0.0)
    a = np.tanh(_lin(x, pol["out"]))
    return int(a[0] > 0), int(np.clip((a[1] + 1.0) / 2.0 * 4.0, 0, 3.999))


# ----------------------------------------------------------------------------------------------- PCM enthalpy
class PCM:
    def __init__(self, p):
        self.Tm, self.L = p["Tm_C"], p["latent_J_kg"]
        self.cs, self.cl, self.k, self.rho = p["cp_s"], p["cp_l"], p["k"], p["rho"]
        self.hw, self.wcp = p["half_width_K"], p["wall_cp"]
        self.Ts, self.Tl = self.Tm - self.hw, self.Tm + self.hw
        self.hs = (self.cs + self.wcp) * (self.Ts - TREF)
        self.span = self.L + self.wcp * (self.Tl - self.Ts)
        self.hl = self.hs + self.span

    def h_of_T(self, T):
        if T < self.Ts:
            return (self.cs + self.wcp) * (T - TREF)
        if T <= self.Tl:
            return self.hs + (T - self.Ts) / (self.Tl - self.Ts) * self.span
        return self.hl + (self.cl + self.wcp) * (T - self.Tl)

    def T_f_of_h(self, h):
        if h < self.hs:
            return TREF + h / (self.cs + self.wcp), 0.0
        if h <= self.hl:
            f = min(max((h - self.hs) / self.span, 0.0), 1.0)
            return self.Ts + f * (self.Tl - self.Ts), f
        return self.Tl + (h - self.hl) / (self.cl + self.wcp), 1.0


def mu_water(t_c=40.0):
    return 2.414e-5 * 10 ** (247.8 / (t_c + 273.15 - 140.0))


class Plant:
    """One hour of tank + PCM + collector + shield physics (Objective 2 `sim_v1_assam`, single node), advanced by backward Euler sub-steps."""

    def __init__(self, P, plain=False):
        self.P, self.plain = P, plain
        self.pcm = PCM(P["pcm"])
        self.n = 0 if plain else P["n_caps"]
        self.m_w = P["m_w_plain_kg"] if plain else P["m_w_kg"]
        self.a_tank = P["a_tank_plain_m2"] if plain else P["a_tank_m2"]
        self.A_x = P["A_x_plain_m2"] if plain else P["A_x_m2"]
        self.m_pcm = 0.0 if plain else P["m_pcm_kg"]
        self.cp_w, self.rho_w = P["water"]["cp"], P["water"]["rho"]
        self.mu = mu_water()
        self.cp_min = min(self.pcm.cs, self.pcm.cl) + self.pcm.wcp
        self.demand = P["demand_kg_per_hour"]
        self._ua = {}

    # -- conductance
    def ua(self, vel, f):
        if self.n <= 0:
            return 0.0
        P = self.P
        key = (round(vel, 12), f >= 0.5)
        if key in self._ua:
            return self._ua[key]
        d, area = P["d_m"], P["area_m2"]
        re = max(self.rho_w * vel * d / self.mu, 1e-6)
        h_w = (2.0 + 1.1 * re ** 0.6 * P["water"]["pr"] ** (1 / 3)) * P["water"]["k"] / d
        r_conv = 1.0 / (h_w * area)
        t_w, k_w = P["pcm_integration"]["capsule_wall_thickness_m"], P["pcm_integration"]["capsule_wall_conductivity_W_mK"]
        r_wall = t_w / (k_w * area)
        k_eff = self.pcm.k * (P["pcm_integration"]["liquid_convection_enhancement"] if f >= 0.5 else 1.0)
        r_in = d / 2 - t_w
        a_in = 4 * math.pi * r_in ** 2
        r_pcm = r_in / (5.0 * k_eff * a_in)
        out = self.n / (r_conv + r_wall + r_pcm)
        self._ua[key] = out
        return out

    # -- state
    def reset(self, T_w=None, T_p=None):
        P = self.P
        self.T_w = P["init_water_C"] if T_w is None else T_w
        if self.plain:
            self.h, self.T_p, self.f = 0.0, self.T_w, 0.0
        else:
            Tp = (self.pcm.Ts - 5.0) if T_p is None else T_p
            self.h = self.pcm.h_of_T(Tp)
            self.T_p, self.f = self.pcm.T_f_of_h(self.h)
        return self

    def get_state(self):
        return (self.T_w, self.T_p, self.h, self.f)

    def set_state(self, s):
        self.T_w, self.T_p, self.h, self.f = s

    def stored_J(self):
        """Stored energy relative to 0 C (for the energy balance)."""
        return self.m_w * self.cp_w * self.T_w + (0.0 if self.plain else self.m_pcm * self.h)

    def hour(self, I, T_amb, hour_of_day, pump_on, mode, mains, vol_mult=1.0):
        P = self.P
        col = P["collector"]
        cutoff, A_c, frta, frul = col["min_irradiance_cutoff_Wm2"], col["area_m2"], col["fr_tau_alpha"], col["fr_ul_W_m2K"]
        dt = P["dt_s"]
        nsub_h = int(round(3600 / dt))
        draw_sub = self.demand[int(hour_of_day)] * vol_mult / nsub_h
        flow = P["flows"][mode] if (self.n > 0) else 0.0
        vel = flow / self.rho_w / self.A_x if flow > 0 else 0.0
        pcm_on = self.n > 0 and mode > 0
        o = dict(q_coll=0.0, q_load=0.0, q_pcm=0.0, q_loss=0.0, q_unmet=0.0, draw=0.0, edel=0.0, sh_w=0, sh_p=0, viol=0, Tmax_w=self.T_w, Tmax_p=self.T_p)
        u_tank = P["u_tank"]
        for _ in range(nsub_h):
            in_band = self.n > 0 and (self.pcm.Ts - P["band_margin_K"] <= self.T_p <= self.pcm.Tl + P["band_margin_K"])
            nsub = P["nsub_band"] if in_band else 1
            if pcm_on:
                uap = self.ua(vel, self.f)
                if uap > 0:
                    tau = self.m_pcm * self.cp_min / uap
                    nsub = min(max(nsub, max(1, int(math.ceil(dt / (0.5 * tau))))), 60)
            dts = dt / nsub
            for _s in range(nsub):
                draw = draw_sub / nsub
                m_rate = draw / dts if dts > 0 else 0.0
                if I <= cutoff:
                    a_c, b_c, circ = 0.0, 0.0, False
                else:
                    a_c, b_c, circ = A_c * (frta * I + frul * T_amb), A_c * frul, True
                if not pump_on:
                    circ = False
                if self.T_w >= P["shield_water_C"]:
                    circ = False; o["sh_w"] += 1
                if pcm_on:
                    ua = self.ua(vel, self.f)
                    if self.T_p >= P["shield_pcm_C"] and self.T_w > self.T_p:
                        ua = 0.0; o["sh_p"] += 1
                else:
                    ua = 0.0
                base_c = self.m_w * self.cp_w / dts + m_rate * self.cp_w + ua + u_tank * self.a_tank
                base_r = self.m_w * self.cp_w * self.T_w / dts + m_rate * self.cp_w * mains + ua * self.T_p + u_tank * self.a_tank * T_amb
                Tn = None
                if circ:
                    c = base_c + b_c; rhs = base_r + a_c
                    Tt = rhs / c
                    if a_c - b_c * Tt < 0:
                        circ = False
                    else:
                        Tn = Tt
                if not circ:
                    Tn = base_r / base_c
                qc = max(a_c - b_c * Tn, 0.0) if circ else 0.0
                ql = max(m_rate * self.cp_w * (Tn - mains), 0.0)
                qu = m_rate * self.cp_w * max(P["target_C"] - Tn, 0.0) if m_rate > 0 else 0.0
                qp = ua * (Tn - self.T_p) if self.n > 0 else 0.0
                qlos = u_tank * self.a_tank * (Tn - T_amb)
                if self.n > 0:
                    hn = self.h + qp * dts / self.m_pcm
                    Tpn, fn = self.pcm.T_f_of_h(hn)
                else:
                    hn, Tpn, fn = 0.0, Tn, 0.0
                if Tn > P["max_water_C"] or (self.n > 0 and Tpn > P["max_pcm_C"]):
                    o["viol"] += 1
                if draw > 0:
                    o["draw"] += draw
                    o["edel"] += draw * self.cp_w * max(min(Tn, P["target_C"]) - mains, 0.0)
                o["q_coll"] += qc * dts; o["q_load"] += ql * dts; o["q_pcm"] += qp * dts; o["q_loss"] += qlos * dts; o["q_unmet"] += qu * dts
                self.T_w, self.T_p, self.h, self.f = Tn, Tpn, hn, fn
                o["Tmax_w"] = max(o["Tmax_w"], Tn); o["Tmax_p"] = max(o["Tmax_p"], Tpn)
        return o


# ----------------------------------------------------------------------------------------------- sensors, observation, interlock
class Sensors:
    """Noise + dropouts + faults. Readings are NaN when invalid. Faults: 'blackout' (all NaN in a window), 'dead_pyranometer' (GHI reads 0),
    'stuck_pyranometer' (GHI frozen at the value when the fault starts)."""

    def __init__(self, seed=0, sigma_T=0.3, sigma_ghi_rel=0.02, sigma_ghi_abs=5.0, p_drop=0.005, fault=None):
        self.rng = np.random.default_rng(seed)
        self.sT, self.sGr, self.sGa, self.pd = sigma_T, sigma_ghi_rel, sigma_ghi_abs, p_drop
        self.fault = fault or {}
        self.last = None
        self.stuck = None

    def read(self, truth, h):
        """truth: dict(T_w, T_p, GHI, T_amb); h: hour index. Returns dict of readings (NaN = no valid reading)."""
        r = {"T_w": truth["T_w"] + self.rng.normal(0, self.sT), "T_p": truth["T_p"] + self.rng.normal(0, self.sT),
             "T_amb": truth["T_amb"] + self.rng.normal(0, self.sT),
             "GHI": max(0.0, truth["GHI"] * (1 + self.rng.normal(0, self.sGr)) + self.rng.normal(0, self.sGa))}
        fa = self.fault
        if fa.get("type") == "dead_pyranometer" and h >= fa["start"]:
            r["GHI"] = 0.0
        if fa.get("type") == "stuck_pyranometer" and h >= fa["start"]:
            if self.stuck is None:
                self.stuck = r["GHI"]
            r["GHI"] = self.stuck
        if self.rng.random() < self.pd and self.last is not None:       # random one-hour dropout: hold last reading
            r = dict(self.last)
        if fa.get("type") == "blackout" and fa["start"] <= h < fa["start"] + fa["hours"]:
            r = {k: float("nan") for k in r}
        if not any(math.isnan(v) for v in r.values()):
            self.last = r
        return r


def build_obs(sensed, f_est, mains, hour_of_day, draw_next, fc):
    """The 13-field observation the controllers were trained on, built from SENSED values; f_est comes from an estimator (not a sensor)."""
    return np.array([(sensed["T_w"] - 40) / 20, (sensed["T_p"] - 40) / 20, f_est, sensed["GHI"] / 1000, (sensed["T_amb"] - 25) / 10, (mains - 25) / 10,
                     math.sin(2 * math.pi * hour_of_day / 24), math.cos(2 * math.pi * hour_of_day / 24), draw_next / 20,
                     fc[0] / 1000, fc[1] / 1000, fc[2] / 1000, float(sensed["T_w"] >= 70.0)], dtype=np.float64)


def estimate_melt_fraction(T_p, pcm):
    """The twin has no melt-fraction sensor: estimate it from the sensed PCM temperature (linear in the melting band)."""
    return float(min(max((T_p - pcm.Ts) / (pcm.Tl - pcm.Ts), 0.0), 1.0))


class Interlock:
    """Independent of the policy. Overrides the action to the safe action (pump on, PCM bypassed) when sensors are stale (> max_stale hours without a
    valid reading) or a fault is latched (a reading outside the plausible range); and it forces the pump off at the shield thresholds on sensed values."""

    def __init__(self, shield_w, shield_p, max_stale=2, fail_safe=(1, 0)):
        self.sw, self.sp, self.ms, self.fs = shield_w, shield_p, max_stale, fail_safe
        self.stale = 0
        self.latched = False
        self.n_override = 0

    def apply(self, action, sensed):
        bad = any(math.isnan(v) for v in sensed.values())
        self.stale = self.stale + 1 if bad else 0
        if not bad and (sensed["T_w"] > 110 or sensed["T_w"] < -10 or sensed["T_p"] > 110 or sensed["T_p"] < -10):
            self.latched = True
        if self.stale > self.ms or self.latched:
            self.n_override += 1
            return self.fs
        pump, mode = action
        if not bad and (sensed["T_w"] >= self.sw or sensed["T_p"] >= self.sp):
            self.n_override += 1
            pump = 0
        return pump, mode


# ----------------------------------------------------------------------------------------------- closed loop
def forecast(w, h, n=3):
    return [float(w.GHI_Wm2.iloc[min(h + j, len(w) - 1)]) for j in range(1, n + 1)]


def run_loop(P, policy=None, plain=False, weather=None, start=0, hours=None, sensors=None, interlock=True, state=None, mains=None,
             vol_mult=1.0, record=True):
    """policy: loaded policy dict or None (= B0, always charge: pump on, nominal flow). Returns (summary dict, hourly DataFrame, final state)."""
    w = P["weather"] if weather is None else weather
    pl = Plant(P, plain=plain)
    pl.reset()
    if state is not None:
        pl.set_state(state)
    mains = P["mains_C"] if mains is None else mains
    sens = sensors or Sensors(seed=0, sigma_T=0.0, sigma_ghi_rel=0.0, sigma_ghi_abs=0.0, p_drop=0.0)
    il = Interlock(P["shield_water_C"] - 1.0, P["shield_pcm_C"] - 1.0) if interlock else None
    n = len(w) - start if hours is None else hours
    tot = dict(load=0.0, unmet=0.0, coll=0.0, draw=0.0, edel=0.0, sh_w=0, sh_p=0, viol=0, Tmw=0.0, Tmp=0.0, pump_h=0, bypass_h=0, melt_cycles=0)
    E0 = pl.stored_J(); rows = []; was_liq = pl.f >= 0.999
    lstate = None
    for k in range(n):
        h = start + k
        row = w.iloc[h]; hod = int(row["local_hour"]) if "local_hour" in w else h % 24
        truth = {"T_w": pl.T_w, "T_p": pl.T_p, "GHI": float(row.GHI_Wm2), "T_amb": float(row.T_amb_C)}
        if policy is None or plain:
            act = (1, 2)
            if sens is not None and interlock:
                sensed = sens.read(truth, h); act = il.apply(act, sensed) if not plain else act
        else:
            sensed = sens.read(truth, h)
            bad = any(math.isnan(v) for v in sensed.values())
            if bad:
                use = lstate if lstate else {"T_w": pl.T_w, "T_p": pl.T_p, "GHI": truth["GHI"], "T_amb": truth["T_amb"]}
            else:
                use = sensed; lstate = sensed
            obs = build_obs(use, estimate_melt_fraction(use["T_p"], pl.pcm), mains, hod, P["demand_kg_per_hour"][hod] * vol_mult, forecast(w, h))
            act = policy_action(policy, obs)
            if interlock:
                act = il.apply(act, sensed)
        o = pl.hour(truth["GHI"], truth["T_amb"], hod, act[0], act[1], mains, vol_mult)
        for a, b in (("load", "q_load"), ("unmet", "q_unmet"), ("coll", "q_coll"), ("draw", "draw"), ("edel", "edel"), ("sh_w", "sh_w"), ("sh_p", "sh_p"), ("viol", "viol")):
            tot[a] += o[b]
        tot["Tmw"] = max(tot["Tmw"], o["Tmax_w"]); tot["Tmp"] = max(tot["Tmp"], o["Tmax_p"])
        tot["pump_h"] += int(act[0] == 1); tot["bypass_h"] += int(act[1] == 0)
        if not plain:
            if pl.f >= 0.999: was_liq = True
            if pl.f <= 0.001 and was_liq: tot["melt_cycles"] += 1; was_liq = False
        if record:
            rows.append({"hour": h, "hod": hod, "GHI": truth["GHI"], "T_amb": truth["T_amb"], "T_w": pl.T_w, "T_p": pl.T_p, "f": pl.f, "pump": act[0], "mode": act[1],
                         "q_load_Wh": o["q_load"] / 3600, "q_unmet_Wh": o["q_unmet"] / 3600, "q_coll_Wh": o["q_coll"] / 3600, "q_loss_Wh": o["q_loss"] / 3600,
                         "q_pcm_Wh": o["q_pcm"] / 3600, "edel_Wh": o["edel"] / 3600, "draw_kg": o["draw"], "sh_w": o["sh_w"], "viol": o["viol"]})
    ideal = tot["draw"] * pl.cp_w * (P["target_C"] - mains)
    summ = {"delivered_kWh": tot["load"] / 3.6e6, "delivered_at_target_kWh": tot["edel"] / 3.6e6, "unmet_kWh": tot["unmet"] / 3.6e6,
            "solar_fraction": float(np.clip(1 - tot["unmet"] / ideal, 0, 1)) if ideal > 0 else float("nan"), "collector_kWh": tot["coll"] / 3.6e6,
            "shield_water_substeps": tot["sh_w"], "shield_pcm_substeps": tot["sh_p"], "violation_substeps": tot["viol"], "max_water_C": tot["Tmw"], "max_pcm_C": tot["Tmp"],
            "pump_hours": tot["pump_h"], "pcm_bypass_hours": tot["bypass_h"], "melt_cycles": tot["melt_cycles"],
            "interlock_overrides": il.n_override if il else 0, "E_initial_J": E0, "E_final_J": pl.stored_J(), "m_pcm_kg": pl.m_pcm,
            "q_loss_kWh": sum(r["q_loss_Wh"] for r in rows) / 1000 if rows else float("nan")}
    return summ, (pd.DataFrame(rows) if record else None), pl.get_state()
