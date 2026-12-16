"""
src/o3/env.py - Objective 3 (Assam): hourly-step environment on the FROZEN O2 physics (sim_v1_assam).

The substep physics is the same code path as src/simulation/tank_model.run_year (single-node lumped tank, HWB collector,
active tank loss, enthalpy PCM node, safety shield 72 C water / 62 C PCM, differential-pump re-solve). The ONLY change is that
two controllable levers are exposed once per hour:
    pump_on  in {0,1}  : allow the collector loop to circulate (the differential rule + water shield can still stop it)
    pcm_mode in {0..3} : 0 = PCM bed bypassed (UA = 0); 1 = min flow; 2 = nominal flow; 3 = max flow   (flow envelope of the contract)
Hard safety overrides are NOT controllable: water shield (pump stops at >= 72 C) and PCM charge block (>= 62 C) stay on, so the
controller can never exceed the contract's hard limits through its own action.
Regression: with action (pump_on=1, pcm_mode=2) over a full year this reproduces run_case's annual numbers (test in tests/test_o3_env.py).
"""
from dataclasses import replace as _dc_replace

import numpy as np

from src.design.schema import DesignVector
from src.design.constraints import check_design
from src.io_utils import (load_system_config, load_design_bounds, get_regime, get_pcm_properties, load_demand_profile, drop_leap_day)
from src.simulation.capsule_enthalpy import (pcm_props_from_record, PCMThermalProps, enthalpy_of_temperature,
                                             temperature_and_liquid_fraction_of_enthalpy)
from src.simulation.capsule_mass import capsule_masses, wall_cp_per_kg_pcm
from src.simulation.collector_model import collector_linear_coeffs, apply_flow_dependent_fr
from src.simulation.cfd_closure import apply_closure
from src.simulation.demand_profile import load_demand_model
from src.simulation.heat_transfer import ua_eff_total_w_k

STATE = "assam"
MEDOID = {0: "ASP_0003", 1: "ASP_0036", 2: "ASP_0080"}
J_PER_WH = 3600.0
FLOW_LEVELS = None  # filled per design from the contract: [None(bypass), min, nominal, max]


def _demand_hour(row, i):
    return int(row["local_hour"]) if "local_hour" in row else i % 24


class TankEnvCore:
    """Hourly stepper. Construct once per (regime, design, weather year); reset(start_hour, state) then step(action)."""

    def __init__(self, cluster_id: int, design: dict, pcm_name, weather, mains_C=None, volume_multiplier=1.0, timing_shift_hours=0.0):
        cfg = load_system_config()
        cfg = apply_closure(cfg)
        self.cfg = apply_flow_dependent_fr(cfg, design["flow_kg_s"])
        bounds = load_design_bounds()
        dv = DesignVector(float(design["d"]), int(design["n"]), float(design["flow_kg_s"]), design["arrangement"])
        if pcm_name is None:                       # plain water-only tank (the O2 baseline design)
            dv = DesignVector(0.08, 20, float(design["flow_kg_s"]), "staggered")
        geom = check_design(dv, self.cfg, bounds)
        assert geom["valid"], geom["reason"]
        self.geom = geom
        self.cid = cluster_id
        self.mains = mains_C if mains_C is not None else get_regime(STATE, cluster_id)["T_mains_est_C"]
        rec = get_pcm_properties(STATE, pcm_name) if pcm_name else None
        self.has_pcm = rec is not None
        if self.has_pcm:
            self.props = pcm_props_from_record(rec, self.cfg["pcm_integration"]["melting_half_width_K"])
            self.n_caps = geom["n_capsule"]
        else:
            self.props = PCMThermalProps(Tm_C=57.0, latent_heat_J_kg=0.0, cp_solid_J_kgK=2000.0, cp_liquid_J_kgK=2000.0,
                                         conductivity_W_mK=0.2, density_kg_m3=800.0)
            self.n_caps = 0
        wall = self.cfg["pcm_integration"]["capsule_wall_thickness_m"]
        rho_w = self.cfg["water"]["density_kg_m3"]
        self.cp_w = self.cfg["water"]["cp_J_kgK"]
        if self.n_caps:
            ms = capsule_masses(self.n_caps, geom["capsule_diameter_m"], wall, self.props.density_kg_m3)
            self.m_pcm = ms["m_pcm_kg"]; v_disp = ms["v_outer_total_m3"]
            self.props = _dc_replace(self.props, wall_cp_J_kgK=wall_cp_per_kg_pcm(ms))
            self.cp_min = min(self.props.cp_solid_J_kgK, self.props.cp_liquid_J_kgK) + self.props.wall_cp_J_kgK
        else:
            self.m_pcm, v_disp, self.cp_min = 0.0, 0.0, None
        self.m_w = max(geom["tank_volume_m3"] - v_disp, 1e-6) * rho_w
        self.rho_w = rho_w
        self.A_x = geom["tank_cross_section_area_m2"]
        self.a_tank = geom["tank_surface_area_m2"]
        self.u_tank = self.cfg["tank"]["U_tank_W_m2K"]
        self.target = self.cfg["delivery"]["target_temp_C"]
        self.max_w = self.cfg["safety"]["max_water_temp_C"]; self.max_p = self.cfg["safety"]["max_pcm_temp_C"]
        sh = self.cfg.get("safety_shield", {})
        self.shield = bool(sh.get("enabled", False))
        self.byp_w = sh.get("bypass_water_C", self.max_w - 3.0); self.byp_p = sh.get("bypass_pcm_C", self.max_p - 3.0)
        solver = self.cfg["solver"]
        self.dt = solver["timestep_s"]; self.nsub_h = int(round(3600 / self.dt))
        self.nsub_band = solver["substeps_in_melt_band"]; self.band_margin = solver["melt_band_margin_K"]
        w = drop_leap_day(weather)
        self.rows = w.to_dict("records")
        self.n_hours = len(self.rows)
        self.demand = load_demand_model(load_demand_profile(STATE), volume_multiplier, timing_shift_hours)
        nom = float(design["flow_kg_s"])
        self.flows = [0.0, 0.010, nom, 0.050]       # pcm_mode 0..3 (0 = bypass)
        self.d = geom["capsule_diameter_m"]; self.area = geom["capsule_surface_area_m2"]
        self.h_ref_mains = enthalpy_of_temperature(self.mains, self.props) if self.has_pcm else 0.0

    # ---- state ----
    def reset(self, start_hour=0, T_w=None, T_pcm=None):
        self.i = int(start_hour)
        self.T_w = self.cfg["solver"]["initial_water_temp_C"] if T_w is None else T_w
        if self.has_pcm:
            Tp = (self.props.Ts_C - 5.0) if T_pcm is None else T_pcm
            self.h = enthalpy_of_temperature(Tp, self.props)
            self.T_p, self.f = temperature_and_liquid_fraction_of_enthalpy(self.h, self.props)
        else:
            self.h, self.T_p, self.f = 0.0, self.T_w, 0.0
        return self.obs()

    def _row(self, k):
        return self.rows[min(k, self.n_hours - 1)]

    def obs(self):
        r = self._row(self.i)
        hod = _demand_hour(r, self.i)
        f1, f2, f3 = (float(self._row(self.i + j)["GHI_Wm2"]) for j in (1, 2, 3))
        draw_next = self.demand.draw_mass_kg_for_hour(hod)
        return np.array([
            (self.T_w - 40.0) / 20.0, (self.T_p - 40.0) / 20.0, self.f,
            float(r["GHI_Wm2"]) / 1000.0, (float(r["T_amb_C"]) - 25.0) / 10.0, (self.mains - 25.0) / 10.0,
            np.sin(2 * np.pi * hod / 24), np.cos(2 * np.pi * hod / 24), draw_next / 20.0,
            f1 / 1000.0, f2 / 1000.0, f3 / 1000.0, float(self.T_w >= self.byp_w - 2.0)], dtype=np.float32)

    # ---- one hour ----
    def step(self, pump_on: int, pcm_mode: int):
        r = self._row(self.i)
        I_t, T_amb = float(r["GHI_Wm2"]), float(r["T_amb_C"])
        hod = _demand_hour(r, self.i)
        draw_h = self.demand.draw_mass_kg_for_hour(hod)
        draw_sub = draw_h / self.nsub_h
        flow = self.flows[pcm_mode] if self.has_pcm else 0.0
        sup_v = flow / self.rho_w / self.A_x if (flow > 0 and self.A_x > 0) else 0.0
        pcm_on = self.has_pcm and pcm_mode > 0
        o = dict(q_coll=0.0, q_load=0.0, q_pcm=0.0, q_loss=0.0, q_unmet=0.0, draw=0.0, edel=0.0, vol_ok=0.0,
                 sh_w=0, sh_p=0, viol=0, Tmax_w=self.T_w, Tmax_p=self.T_p)
        for _ in range(self.nsub_h):
            in_band = self.has_pcm and (self.props.Ts_C - self.band_margin <= self.T_p <= self.props.Tl_C + self.band_margin)
            n_sub = self.nsub_band if in_band else 1
            if pcm_on:
                ua_probe = ua_eff_total_w_k(self.n_caps, self.d, self.area, sup_v, self.props, self.f, self.cfg)
                if ua_probe > 0:
                    tau = self.m_pcm * self.cp_min / ua_probe
                    n_sub = min(max(n_sub, max(1, int(np.ceil(self.dt / (0.5 * tau))))), 60)
            dts = self.dt / n_sub
            for _s in range(n_sub):
                draw = draw_sub / n_sub
                m_rate = draw / dts if dts > 0 else 0.0
                a_c, b_c, circ = collector_linear_coeffs(I_t, T_amb, self.cfg)
                if not pump_on:
                    circ = False
                if self.shield and self.T_w >= self.byp_w:
                    circ = False; o["sh_w"] += 1
                if pcm_on:
                    ua = ua_eff_total_w_k(self.n_caps, self.d, self.area, sup_v, self.props, self.f, self.cfg)
                    if self.shield and self.T_p >= self.byp_p and self.T_w > self.T_p:
                        ua = 0.0; o["sh_p"] += 1
                else:
                    ua = 0.0
                base_c = self.m_w * self.cp_w / dts + m_rate * self.cp_w + ua + self.u_tank * self.a_tank
                base_r = (self.m_w * self.cp_w * self.T_w / dts + m_rate * self.cp_w * self.mains
                          + ua * self.T_p + self.u_tank * self.a_tank * T_amb)
                if circ:
                    c = base_c + b_c; rhs = base_r + a_c
                    Tt = rhs / c if c > 0 else self.T_w
                    if a_c - b_c * Tt < 0:
                        circ = False
                    else:
                        Tn = Tt
                if not circ:
                    c = base_c; rhs = base_r
                    Tn = rhs / c if c > 0 else self.T_w
                qc = max(a_c - b_c * Tn, 0.0) if circ else 0.0
                ql = max(m_rate * self.cp_w * (Tn - self.mains), 0.0)
                qu = m_rate * self.cp_w * max(self.target - Tn, 0.0) if m_rate > 0 else 0.0
                qp = ua * (Tn - self.T_p) if self.has_pcm else 0.0
                qlos = self.u_tank * self.a_tank * (Tn - T_amb)
                if self.has_pcm:
                    hn = self.h + qp * dts / self.m_pcm
                    Tpn, fn = temperature_and_liquid_fraction_of_enthalpy(hn, self.props)
                else:
                    hn, Tpn, fn = 0.0, Tn, 0.0
                if Tn > self.max_w or (self.has_pcm and Tpn > self.max_p):
                    o["viol"] += 1
                if draw > 0:
                    o["draw"] += draw
                    o["vol_ok"] += draw if Tn >= self.target else 0.0
                    o["edel"] += draw * self.cp_w * max(min(Tn, self.target) - self.mains, 0.0)
                o["q_coll"] += qc * dts; o["q_load"] += ql * dts; o["q_pcm"] += qp * dts; o["q_loss"] += qlos * dts; o["q_unmet"] += qu * dts
                self.T_w, self.T_p, self.h, self.f = Tn, Tpn, hn, fn
                o["Tmax_w"] = max(o["Tmax_w"], Tn); o["Tmax_p"] = max(o["Tmax_p"], Tpn)
        self.i += 1
        o["hour_of_day"] = hod
        return o
