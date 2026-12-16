"""Objective 4 (Assam) figures from the MATLAB result tables: results_matlab/*.csv -> results_matlab/plots/*.png.   python scripts/o4_plots.py"""
import sys
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
R = ROOT / "results_matlab"
OUT = R / "plots"; OUT.mkdir(parents=True, exist_ok=True)
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
plt.rcParams.update({"font.size": 9, "axes.grid": True, "grid.alpha": .25, "axes.spines.top": False, "axes.spines.right": False})
ARMS = ["water_only_B0", "pcm_B0", "pcm_ppo", "pcm_sac", "pcm_dqn"]
LAB = {"water_only_B0": "water-only, B0", "pcm_B0": "PCM, B0", "pcm_ppo": "PCM + PPO", "pcm_sac": "PCM + SAC", "pcm_dqn": "PCM + DQN"}
COL = {"water_only_B0": "#999999", "pcm_B0": "#000000", "pcm_ppo": "#D55E00", "pcm_sac": "#009E73", "pcm_dqn": "#0072B2"}


def save(fig, name):
    fig.tight_layout(); fig.savefig(OUT / f"{name}.png", dpi=150); plt.close(fig); print("  wrote", name)


def f(name):
    p = R / name
    return pd.read_csv(p) if p.exists() else None


A = f("arms_2023.csv")
if A is not None:
    A = A[A.sensors == "ideal"]
    fig, ax = plt.subplots(1, 3, figsize=(14, 4))
    for k, (col, ttl) in enumerate((("delivered_kWh", "Delivered energy (kWh/yr)"), ("shield_substeps", "Shield activations (sub-steps/yr)"), ("window_18_09_kWh", "Night window 18:00-09:00 (kWh/yr)"))):
        for j, a in enumerate(ARMS):
            g = A[A.arm == a].sort_values("regime")
            ax[k].bar(np.arange(3) + (j - 2) * 0.16, g[col], 0.16, color=COL[a], label=LAB[a])
        ax[k].set_xticks(range(3)); ax[k].set_xticklabels([f"Regime {r}" for r in range(3)]); ax[k].set_title(ttl)
        if k != 1:
            ax[k].set_ylim(A[col].min() * 0.93, A[col].max() * 1.02)
    ax[0].legend(frameon=False, fontsize=7); fig.suptitle("Objective 4 (Assam): arms compared on the SIL twin, replay year 2023", fontweight="bold")
    save(fig, "o4_01_arms_2023")

H = f("hold_test_summary.csv")
if H is not None:
    fig, ax = plt.subplots(1, 2, figsize=(11, 4))
    for k, t in enumerate((45, 40)):
        col = [c for c in H.columns if c.startswith("mean_hold_") and c.endswith(f"{t}C_h")][0]
        for j, a in enumerate(["water_only_B0", "pcm_B0", "pcm_ppo"]):
            g = H[H.arm == a].sort_values("regime"); ax[k].bar(np.arange(3) + (j - 1) * 0.26, g[col], 0.26, color=COL[a], label=LAB[a])
        ax[k].set_xticks(range(3)); ax[k].set_xticklabels([f"Regime {r}" for r in range(3)]); ax[k].set_ylabel("Hours above threshold after 18:00 (72 h cap)"); ax[k].set_title(f"Hold time at {t} C")
    ax[0].set_ylim(0, ax[0].get_ylim()[1] * 1.15); ax[1].set_ylim(0, ax[1].get_ylim()[1] * 1.15); ax[0].legend(frameon=False, fontsize=8, ncol=3, loc="upper center")
    save(fig, "o4_02_hold_time")

E = f("edge_cases.csv")
if E is not None:
    p = E.pivot_table(index=["case"], columns=["regime", "arm"], values="delivered_kWh")
    fig, ax = plt.subplots(1, 3, figsize=(15, 4.6), sharey=True)
    for r in range(3):
        for j, a in enumerate(ARMS[:4]):
            ax[r].barh(np.arange(len(p.index)) + (j - 1.5) * 0.2, p[(r, a)].values, 0.2, color=COL[a], label=LAB[a])
        ax[r].set_yticks(range(len(p.index))); ax[r].set_yticklabels(p.index); ax[r].set_title(f"Regime {r}"); ax[r].set_xlabel("Delivered energy over 72 h (kWh)")
    ax[0].legend(frameon=False, fontsize=7)
    save(fig, "o4_03_edge_cases")
    v = E.groupby("arm").violation_substeps.sum()
    print("edge-case violations by arm:", v.to_dict())

S = f("sensor_faults_summary.csv")
if S is not None:
    mean_col = [c for c in S.columns if c.startswith("mean_delivered")][0]; std_col = [c for c in S.columns if c.startswith("std_delivered")][0]
    fig, ax = plt.subplots(figsize=(8, 4))
    cases = ["healthy", "dead_pyranometer", "stuck_pyranometer", "blackout_12h"]
    for r in range(3):
        g = S[S.regime == r].set_index("case").loc[cases]
        ax.bar(np.arange(4) + (r - 1) * 0.26, g[mean_col], 0.26, yerr=g[std_col] / np.sqrt(20), capsize=3, label=f"Regime {r}")
    ax.set_xticks(range(4)); ax.set_xticklabels(cases); ax.set_ylabel("Delivered kWh in 10 days (mean +- s.e., 20 seeds)"); ax.legend(frameon=False)
    ax.set_title("Sensor faults, PPO")
    save(fig, "o4_04_sensor_faults")

V = f("validation_matlab_vs_python.csv")
if V is not None:
    print(V.round(12).to_string())

D = None
try:
    d = pd.read_csv(R / "hourly_2023_r0_pcm_ppo.csv"); b = pd.read_csv(R / "hourly_2023_r0_pcm_B0.csv"); w = pd.read_csv(R / "hourly_2023_r0_water_only_B0.csv")
    i6 = int(np.where(d.hod.values == 6)[0][0])      # first local 06:00 (the weather file starts at 05:00 local)
    h0 = 120 * 24 + i6; sl = slice(h0, h0 + 72)
    fig, ax = plt.subplots(3, 1, figsize=(11, 7.5), sharex=True)
    x = np.arange(72)
    ax[0].plot(x, d.GHI.values[sl], color="#E69F00"); ax[0].set_ylabel("GHI (W/m2)"); ax[0].set_title("Three days, regime 0, 2023 (day 120): PPO vs always charge")
    ax[1].plot(x, d.T_w.values[sl], color="#D55E00", label="water, PPO"); ax[1].plot(x, b.T_w.values[sl], "--", color="#000", label="water, B0"); ax[1].plot(x, w.T_w.values[sl], ":", color="#999", label="water-only tank")
    ax[1].plot(x, d.T_p.values[sl], color="#0072B2", lw=1, label="PCM, PPO"); ax[1].axhline(45, color="g", lw=.7); ax[1].set_ylabel("Temperature (C)"); ax[1].legend(frameon=False, fontsize=8, ncol=4)
    ax[2].step(x, d["mode"].values[sl], where="post", color="#D55E00", label="PCM-loop mode (0 = bypass)"); ax[2].step(x, d.pump.values[sl] * 3.2, where="post", color="#555", lw=.8, label="pump on (x3.2)")
    ax[2].set_xlabel("Hours from 06:00 of day 120"); ax[2].legend(frameon=False, fontsize=8)
    save(fig, "o4_05_three_day_trace")
except Exception as e:
    print("trace skipped:", e)
print("done")
