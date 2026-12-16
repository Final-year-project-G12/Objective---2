"""Objective 3 figures -> results/plots/fig6x_*.png  (called by make_all_plots.py; reads results/o3/*, replays the saved policies once)."""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
from stable_baselines3 import PPO
from src.o3.common import make_core, rollout, POLICIES
O3 = ROOT / "results/o3"; OUT = ROOT / "results/plots"; OUT.mkdir(exist_ok=True, parents=True)
RC = {0: "#0072B2", 1: "#E69F00", 2: "#009E73"}
plt.rcParams.update({"font.size": 9, "axes.grid": True, "grid.alpha": .25, "axes.spines.top": False, "axes.spines.right": False})
def save(fig, n): fig.tight_layout(); fig.savefig(OUT / f"{n}.png", dpi=150); plt.close(fig); print("  wrote", n)

# fig60 validation curves
fig, ax = plt.subplots(1, 3, figsize=(14, 3.8), sharey=True)
for cid in (0, 1, 2):
    for s, ls in ((1, "-"), (2, "--")):
        c = json.load(open(O3 / f"ppo_regime{cid}_seed{s}/val_curve.json"))
        ax[cid].plot([r["steps"] / 1e3 for r in c], [r["val_unmet_reduction_kWh"] for r in c], ls, marker="o", color=RC[cid], label=f"seed {s}")
    ax[cid].set_title(f"Regime {cid}"); ax[cid].set_xlabel("Training steps (k)"); ax[cid].legend(frameon=False)
ax[0].set_ylabel("Validation unmet-energy reduction\nvs passive PCM (kWh/yr)")
save(fig, "fig60_o3_training_curves")

# fig64 DQN / SAC validation curves
fig, ax = plt.subplots(2, 3, figsize=(14, 6.5), sharey=True)
for k, algo in enumerate(("dqn", "sac")):
    for cid in (0, 1, 2):
        for sd, ls in ((1, "-"), (2, "--")):
            f = O3 / f"{algo}_regime{cid}_seed{sd}/val_curve.json"
            if f.exists():
                c = json.load(open(f)); ax[k, cid].plot([r["steps"] / 1e3 for r in c], [r["val_unmet_reduction_kWh"] for r in c], ls, marker="o", color=RC[cid], label=f"seed {sd}")
                bad = [r for r in c if r["val_violation_substeps"] > 0]
                ax[k, cid].scatter([r["steps"] / 1e3 for r in bad], [r["val_unmet_reduction_kWh"] for r in bad], marker="x", color="red", s=60, zorder=5)
        ax[k, cid].set_title(f"{algo.upper()} regime {cid} (red x = limit violations, checkpoint rejected)", fontsize=8); ax[k, cid].axhline(0, color="k", lw=.6)
    ax[k, 0].set_ylabel("Val. unmet reduction vs passive (kWh/yr)")
ax[1, 1].set_xlabel("Training steps (k)")
save(fig, "fig64_o3_dqn_sac_training_curves")

# fig61 headline comparison on val + test
s = pd.read_csv(O3 / "o3_summary.csv")
ctrl = ["water_only", "passive_pcm", "rule_discharge_only", "rule_water_first", "ppo_seed1", "ppo_seed2"] + [c for c in ("dqn_seed1", "dqn_seed2", "sac_seed1", "sac_seed2") if c in set(s.controller)]
cl = {"water_only": "water-only tank", "passive_pcm": "passive PCM (O2)", "rule_discharge_only": "rule: discharge-only", "rule_water_first": "rule: water-first", "ppo_seed1": "PPO seed 1", "ppo_seed2": "PPO seed 2", "dqn_seed1": "DQN seed 1", "dqn_seed2": "DQN seed 2", "sac_seed1": "SAC seed 1", "sac_seed2": "SAC seed 2"}
fig, axs = plt.subplots(1, 2, figsize=(13, 4.4), sharey=True)
for ax, role in zip(axs, ("val", "test")):
    for j, c in enumerate(ctrl):
        g = s[(s.role == role) & (s.controller == c)].sort_values("cluster_id")
        base = s[(s.role == role) & (s.controller == "passive_pcm")].sort_values("cluster_id").useful_kWh.values
        ax.bar(np.arange(3) + (j - (len(ctrl) - 1) / 2) * (0.8 / len(ctrl)), g.useful_kWh.values - base, 0.8 / len(ctrl), label=cl[c])
    ax.axhline(0, color="k", lw=.8); ax.set_xticks(range(3)); ax.set_xticklabels([f"Regime {r}" for r in range(3)])
    ax.set_title({"val": "Validation years 2021-2023", "test": "UNSEEN test years 2024-2025"}[role])
axs[0].set_ylabel("Useful energy relative to passive PCM (kWh/yr)"); axs[0].legend(frameon=False, fontsize=7)
save(fig, "fig61_o3_controller_comparison")

# fig62 solar fraction
t = s[s.role == "test"]
fig, ax = plt.subplots(figsize=(8, 4))
for j, c in enumerate(ctrl):
    g = t[t.controller == c].sort_values("cluster_id"); ax.bar(np.arange(3) + (j - (len(ctrl) - 1) / 2) * (0.8 / len(ctrl)), g.solar_fraction, 0.8 / len(ctrl), label=cl[c])
ax.set_ylim(.32, .37); ax.set_xticks(range(3)); ax.set_xticklabels([f"Regime {r}" for r in range(3)]); ax.set_ylabel("Solar fraction (test years)"); ax.legend(frameon=False, fontsize=7, ncol=2)
ax.set_title("Solar fraction on unseen test years")
save(fig, "fig62_o3_solar_fraction")

# fig63 behaviour: hour-of-day action usage + a summer-day trace (seed 1, test year 2024)
fig, axs = plt.subplots(2, 3, figsize=(14, 6.5))
for cid in (0, 1, 2):
    m = PPO.load(str(O3 / f"ppo_regime{cid}_seed1/best_model"), device="cpu")
    core = make_core(cid, 2024); core.reset(0)
    acts = np.zeros((24, 4)); pump_off = np.zeros(24); n = np.zeros(24)
    day = {"Tw": [], "Tp": [], "mode": [], "pump": []}; plain = make_core(cid, 2024); plain_p = make_core(cid, 2024); plain_p.reset(0)
    Tw_pass = []
    for h in range(core.n_hours):
        hod = int(core._row(core.i).get("local_hour", h % 24)); a, _ = m.predict(core.obs(), deterministic=True); a = (int(a[0]), int(a[1]))
        acts[hod, a[1]] += 1; pump_off[hod] += (a[0] == 0); n[hod] += 1
        core.step(*a); plain_p.step(1, 2)
        if 4000 <= h < 4000 + 72:
            day["Tw"].append(core.T_w); day["Tp"].append(core.T_p); Tw_pass.append(plain_p.T_w); day["mode"].append(a[1])
    ax = axs[0, cid]; fr = acts / n[:, None]
    for k, lab in enumerate(["PCM bypassed", "min flow", "nominal flow", "max flow"]):
        ax.bar(range(24), fr[:, k], bottom=fr[:, :k].sum(1), label=lab)
    ax.plot(range(24), pump_off / n, "k.-", lw=1, label="collector pump held off"); ax.set_title(f"Regime {cid}: PPO action mix by hour (test 2024)"); ax.set_xlabel("Local hour")
    if cid == 0: ax.legend(frameon=False, fontsize=7, ncol=2); ax.set_ylabel("Share of hours")
    ax = axs[1, cid]; x = np.arange(len(day["Tw"]))
    ax.plot(x, day["Tw"], color=RC[cid], label="water, PPO"); ax.plot(x, Tw_pass, "--", color="#555", label="water, passive PCM"); ax.plot(x, day["Tp"], ":", color="#D55E00", label="PCM, PPO")
    ax.axhline(45, color="g", lw=.8); ax.set_xlabel("Hours from 2024 day-of-year 167 (3 days)"); ax.set_title("Three-day trace")
    if cid == 0: ax.legend(frameon=False, fontsize=7); ax.set_ylabel("Temperature (C)")
save(fig, "fig63_o3_policy_behaviour")
print("done")
