"""Objective 4 (Assam) - freeze everything the software-in-the-loop twin needs, as plain files (no import of O2/O3 code by the twin).
Writes export/r{k}/plant_params.json, weather_2023.csv, policies_{ppo,sac,dqn}.json, reference_2023.csv  and  export/pcm_alternatives.json.
Run from this folder:  python export_from_python.py"""
import json, sys, shutil
from pathlib import Path
import numpy as np, pandas as pd, torch
ROOT = Path(__file__).resolve().parent
O2 = ROOT.parent / "objective2-assam"
sys.path.insert(0, str(O2)); sys.stdout.reconfigure(encoding="utf-8", errors="replace")
from stable_baselines3 import PPO, DQN, SAC
from src.o3.common import make_core, load_contract, design_of, rollout, weather
from src.io_utils import get_pcm_properties, load_system_config

REPLAY_YEAR = 2023            # an O3 validation year (O3 selected checkpoints on 2021-2023); a fidelity check, not an unbiased performance figure
SEEDS = {"ppo": {0: 1, 1: 1, 2: 1}, "sac": {0: 2, 1: 2, 2: 2}, "dqn": {0: 1, 1: 1, 2: 2}}   # best-validation seeds from O3 (agent_comparison_test.csv)
CLS = {"ppo": PPO, "dqn": DQN, "sac": SAC}


def lin(l): return {"W": l.weight.detach().numpy().tolist(), "b": l.bias.detach().numpy().tolist()}


def export_policy(algo, model):
    p = model.policy
    if algo == "ppo":
        net = [m for m in p.mlp_extractor.policy_net if isinstance(m, torch.nn.Linear)]
        return {"algo": "ppo", "hidden": [lin(l) for l in net], "act": "tanh", "out": lin(p.action_net), "heads": [2, 4]}
    if algo == "dqn":
        net = [m for m in p.q_net.q_net if isinstance(m, torch.nn.Linear)]
        return {"algo": "dqn", "layers": [lin(l) for l in net[:-1]], "act": "relu", "out": lin(net[-1])}
    net = [m for m in p.actor.latent_pi if isinstance(m, torch.nn.Linear)]
    return {"algo": "sac", "hidden": [lin(l) for l in net], "act": "relu", "out": lin(p.actor.mu)}


def main():
    cfg = load_system_config()
    for cid in (0, 1, 2):
        out = ROOT / "export" / f"r{cid}"; out.mkdir(parents=True, exist_ok=True)
        c = load_contract(cid); d = design_of(c)
        core = make_core(cid, REPLAY_YEAR); plain = make_core(cid, REPLAY_YEAR, plain=True)
        pr = core.props
        P = {
            "regime": cid, "pcm_name": c["pcm"]["name"], "arrangement": d["arrangement"], "design": d, "replay_year": REPLAY_YEAR,
            "n_caps": core.n_caps, "d_m": core.d, "area_m2": core.area, "A_x_m2": core.A_x, "a_tank_m2": core.a_tank, "u_tank": core.u_tank,
            "m_w_kg": core.m_w, "m_pcm_kg": core.m_pcm, "m_w_plain_kg": plain.m_w, "a_tank_plain_m2": plain.a_tank, "A_x_plain_m2": plain.A_x,
            "pcm": {"Tm_C": pr.Tm_C, "latent_J_kg": pr.latent_heat_J_kg, "cp_s": pr.cp_solid_J_kgK, "cp_l": pr.cp_liquid_J_kgK, "k": pr.conductivity_W_mK,
                    "rho": pr.density_kg_m3, "half_width_K": pr.melting_half_width_K, "wall_cp": pr.wall_cp_J_kgK},
            "collector": cfg["collector"] | {}, "pcm_integration": cfg["pcm_integration"],
            "water": {"cp": core.cp_w, "rho": core.rho_w, "k": cfg["water"]["conductivity_W_mK"], "pr": cfg["water"]["prandtl"]},
            "target_C": core.target, "max_water_C": core.max_w, "max_pcm_C": core.max_p, "shield_water_C": core.byp_w, "shield_pcm_C": core.byp_p,
            "dt_s": core.dt, "nsub_band": core.nsub_band, "band_margin_K": core.band_margin, "mains_C": core.mains,
            "init_water_C": cfg["solver"]["initial_water_temp_C"], "flows": core.flows,
            "demand_kg_per_hour": [core.demand.draw_mass_kg_for_hour(h) for h in range(24)],
        }
        P["collector"] = {k: cfg["collector"][k] for k in ("area_m2", "fr_tau_alpha", "fr_ul_W_m2K", "min_irradiance_cutoff_Wm2")}
        P["pcm_integration"] = {k: cfg["pcm_integration"][k] for k in ("capsule_wall_thickness_m", "capsule_wall_conductivity_W_mK", "liquid_convection_enhancement")}
        json.dump(P, open(out / "plant_params.json", "w"), indent=1)
        w = weather(cid, REPLAY_YEAR).copy()
        from src.io_utils import drop_leap_day
        w = drop_leap_day(w)[["GHI_Wm2", "T_amb_C"] + (["local_hour"] if "local_hour" in w else [])].reset_index(drop=True)
        w.to_csv(out / "weather_2023.csv", index=False)
        for algo in ("ppo", "sac", "dqn"):
            sd = SEEDS[algo][cid]; m = CLS[algo].load(str(O2 / "results/o3" / f"{algo}_regime{cid}_seed{sd}" / "best_model"), device="cpu")
            js = export_policy(algo, m); js["source"] = f"{algo}_regime{cid}_seed{sd}/best_model.zip"; json.dump(js, open(out / f"policy_{algo}.json", "w"))
        # python reference: PPO closed loop (true observations) and B0 / plain, hourly traces for the twin validation
        from src.o3.gym_env import decode_action
        m = PPO.load(str(O2 / "results/o3" / f"ppo_regime{cid}_seed{SEEDS['ppo'][cid]}" / "best_model"), device="cpu")
        rows = []
        for nm, cr, pol in (("ppo", core, lambda k: decode_action("multidiscrete", m.predict(k.obs(), deterministic=True)[0])), ("b0", make_core(cid, REPLAY_YEAR), lambda k: (1, 2)), ("plain", plain, lambda k: (1, 2))):
            cr.reset(0)
            for h in range(cr.n_hours):
                a = pol(cr); o = cr.step(*a)
                rows.append({"arm": nm, "hour": h, "pump": a[0], "mode": a[1], "T_w": cr.T_w, "T_p": cr.T_p, "f": cr.f, "q_load_J": o["q_load"], "q_unmet_J": o["q_unmet"], "q_coll_J": o["q_coll"], "sh_w": o["sh_w"], "viol": o["viol"], "edel_J": o["edel"], "draw": o["draw"]})
        pd.DataFrame(rows).to_csv(out / "reference_2023.csv", index=False)
        print("regime", cid, "exported", flush=True)
    alts = {n: get_pcm_properties("assam", n) for n in ("savE® OM46", "savE® OM49", "RT50", "n-Tricosane (C23)") if _has(n)}
    json.dump({k: {kk: (None if isinstance(vv, float) and vv != vv else vv) for kk, vv in v.items() if isinstance(vv, (int, float, str, bool, type(None)))} for k, v in alts.items()}, open(ROOT / "export" / "pcm_alternatives.json", "w"), indent=1, default=str)


def _has(n):
    try:
        get_pcm_properties("assam", n); return True
    except Exception:
        return False


if __name__ == "__main__":
    main()
