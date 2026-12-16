"""Objective 4 (Assam) videos, set 2: single-arm system schematics (PPO and SAC), 72 h hold videos per regime, and the 72 h retention campaign.
Data: the MATLAB twin's hourly traces (results_matlab/). Output: results_matlab/videos/*.mp4.   python scripts/make_videos2.py [--only name]"""
import sys
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle, Circle, Polygon, FancyArrow
import imageio.v2 as imageio

ROOT = Path(__file__).resolve().parents[1]
R = ROOT / "results_matlab"
OUT = R / "videos"; OUT.mkdir(parents=True, exist_ok=True)
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
CT, CF = plt.get_cmap("coolwarm"), plt.get_cmap("RdYlBu_r")
FPS = 12
ARMC = {"water_only_B0": "#7f7f7f", "pcm_B0": "#000000", "pcm_ppo": "#D55E00", "pcm_sac": "#009E73"}
ARML = {"water_only_B0": "plain tank", "pcm_B0": "PCM + always charge", "pcm_ppo": "PCM + PPO", "pcm_sac": "PCM + SAC"}
MODES = ["PCM bypassed", "PCM low flow", "PCM nominal flow", "PCM high flow"]


def day_axis(ax, n, hod0, label="Simulated time (12 h ticks, local clock)"):
    """12-hour ticks labelled with local clock time and elapsed hours; dashed line at each local midnight, so the days are easy to read."""
    ticks = list(range(0, n, 12))
    if ticks[-1] != n - 1:
        ticks.append(n - 1)
    ax.set_xticks(ticks); ax.set_xticklabels([f"{(hod0 + t) % 24:02d}:00" + chr(10) + f"+{t} h" for t in ticks], fontsize=8)
    for t in range(n):
        if (hod0 + t) % 24 == 0:
            ax.axvline(t, color="#555", lw=0.8, ls="--", alpha=0.6)
            ax.text(t, ax.get_ylim()[1] * 0.985, " midnight", fontsize=7, color="#555", va="top")
    ax.set_xlabel(label, fontsize=9)


def writer(name):
    return imageio.get_writer(str(OUT / name), fps=FPS, codec="libx264", quality=7, macro_block_size=16, pixelformat="yuv420p")


def interp(arr, sub):
    x = np.arange(len(arr)); xs = np.linspace(0, len(arr) - 1, (len(arr) - 1) * sub + 1)
    return np.interp(xs, x, arr)


def draw_tank(ax, x0, y0, w, h, Tw, Tp, f, pcm=True, ncol=6, nrow=8):
    ax.add_patch(Rectangle((x0, y0), w, h, fc=CT(np.clip((Tw - 15) / 60, 0, 1)), ec="#333", lw=2.5))
    if pcm:
        for cx in np.linspace(x0 + 0.12 * w, x0 + 0.88 * w, ncol):
            for cy in np.linspace(y0 + 0.1 * h, y0 + 0.9 * h, nrow):
                ax.add_patch(Circle((cx, cy), 0.055 * w, fc=CF(np.clip(f, 0, 1)), ec="#222", lw=0.7))


# ------------------------------------------------------------------ 1. system schematic, one arm
def schematic(df, arm, title, fname, subtitle, banner=None, sub=4):
    n = len(df); cols = {c: interp(df[c].values, sub) for c in ("T_w", "T_p", "f", "GHI", "T_amb", "draw_kg")}
    cum = interp(np.cumsum(df.q_load_Wh.values) / 1000, sub)
    nf = len(cols["T_w"]); t_h = np.linspace(0, n - 1, nf); hod0 = int(df.hod.values[0]); w = writer(fname)
    for k in range(nf):
        i = t_h[k]; ii = min(int(round(i)), n - 1); pump, mode = int(df.pump.values[ii]), int(df["mode"].values[ii])
        fig = plt.figure(figsize=(12.8, 7.2), dpi=100)
        gs = fig.add_gridspec(2, 1, height_ratios=[2.5, 1], hspace=0.18, left=0.05, right=0.98, top=0.9, bottom=0.08)
        fig.suptitle(f"{title}  |  {subtitle}  |  hour {int(i):02d} of {n - 1}, local {((hod0 + int(i)) % 24):02d}:00", fontsize=12, fontweight="bold", y=0.975)
        ax = fig.add_subplot(gs[0]); ax.set_xlim(0, 16); ax.set_ylim(0, 8.6); ax.axis("off")
        Tw, Tp, f, g, Ta = cols["T_w"][k], cols["T_p"][k], cols["f"][k], cols["GHI"][k], cols["T_amb"][k]
        # collector (tilted panel) and sun
        ax.add_patch(Polygon([[0.6, 4.2], [3.8, 5.6], [3.8, 7.4], [0.6, 6.0]], fc="#1f3b5c", ec="#111", lw=2)); ax.text(2.2, 6.0, "collector\n1.5 m²", ha="center", color="w", fontsize=9)
        ax.add_patch(Circle((1.2, 8.0), 0.5, fc="#f2c94c", ec="#b8860b", alpha=float(np.clip(g / 900, 0.12, 1)))); ax.text(1.2, 8.0, "sun", ha="center", va="center", fontsize=7)
        for r_ in range(3):
            if g > 30:
                ax.add_patch(FancyArrow(1.5 + 0.4 * r_, 7.5, 0.4, -1.1, width=0.04, color="#f2994a", alpha=float(np.clip(g / 900, 0.2, 1)), length_includes_head=True))
        # pump + pipes
        col_pipe = "#d9534f" if pump else "#bbbbbb"
        ax.plot([3.8, 6.0], [5.0, 5.0], color=col_pipe, lw=4); ax.plot([2.2, 2.2, 6.0], [4.25, 2.0, 2.0], color=col_pipe, lw=4)
        ax.add_patch(Circle((4.9, 5.0), 0.42, fc="#2ecc71" if pump else "#e74c3c", ec="#222", lw=2)); ax.text(4.9, 5.0, "P", ha="center", va="center", fontsize=11, fontweight="bold", color="w")
        ax.text(4.9, 4.2, "pump ON" if pump else "pump OFF", ha="center", fontsize=9)
        if pump:
            for q in range(4):
                xx = 3.9 + ((k * 0.12 + q * 0.5) % 2.0); ax.add_patch(Circle((xx, 5.0), 0.07, fc="w", ec="none"))
        # tank + capsules + bypass of the PCM bed
        x0, y0, wd, ht = 6.0, 1.2, 4.2, 6.2
        draw_tank(ax, x0, y0, wd, ht, Tw, Tp, f, pcm=True, ncol=6, nrow=9)
        if mode == 0:
            ax.plot([x0 - 0.15, x0 - 0.15, x0 + wd + 0.15, x0 + wd + 0.15], [y0 + 0.3, y0 - 0.25, y0 - 0.25, y0 + 0.3], color="#2d9cdb", lw=3, ls="--"); ax.text(x0 + wd / 2, y0 - 0.55, "PCM bed bypassed", ha="center", fontsize=9, color="#2d9cdb")
        else:
            ax.text(x0 + wd / 2, y0 - 0.55, MODES[mode], ha="center", fontsize=9, color="#2d9cdb")
        ax.text(x0 + wd / 2, y0 + ht + 0.25, "tank 50 L + savE OM46 capsules", ha="center", fontsize=9)
        # draw-off and mains
        dr = cols["draw_kg"][k]
        ax.plot([x0 + wd, 13.0], [y0 + ht - 0.4, y0 + ht - 0.4], color="#d9534f" if Tw >= 45 else "#e67e22", lw=4); ax.text(13.1, y0 + ht - 0.4, "hot water out", va="center", fontsize=9)
        if dr > 0.01:
            for q in range(3):
                xx = x0 + wd + 0.3 + ((k * 0.15 + q * 0.9) % 2.7); ax.add_patch(FancyArrow(xx, y0 + ht - 0.4, 0.35, 0, width=0.1, color="w", length_includes_head=True))
        ax.plot([x0 + wd, 13.0], [y0 + 0.5, y0 + 0.5], color="#2d9cdb", lw=4); ax.text(13.1, y0 + 0.5, "cold mains in", va="center", fontsize=9)
        # readout
        txt = (f"water   {Tw:5.1f} °C\nPCM     {Tp:5.1f} °C\nmelted  {100 * f:4.0f} %\nsunlight {g:5.0f} W/m²\nambient {Ta:5.1f} °C\n"
               f"delivered {cum[k]:5.2f} kWh\ncontroller: {ARML[arm]}")
        ax.text(10.9, 6.25, txt, fontsize=9.5, family="monospace", va="top", bbox=dict(fc="#f4f4f4", ec="#999", boxstyle="round"))
        if Tw >= 45:
            ax.text(x0 + wd / 2, y0 + ht / 2, "≥ 45 °C", ha="center", fontsize=14, fontweight="bold", color="w", bbox=dict(fc="#1b7f3b", ec="none", alpha=0.8))
        ax2 = fig.add_subplot(gs[1])
        ax2.fill_between(t_h[:k + 1], 0, cols["GHI"][:k + 1] / 900 * 75, color="#f2c94c", alpha=0.35, label="sunlight (scaled)")
        ax2.plot(t_h[:k + 1], cols["T_w"][:k + 1], lw=2, color="#D55E00", label="water"); ax2.plot(t_h[:k + 1], cols["T_p"][:k + 1], lw=1.5, color="#0072B2", label="PCM")
        ax2.axhline(45, color="g", lw=0.8); ax2.set_xlim(0, n - 1); ax2.set_ylim(10, 78); ax2.set_ylabel("°C"); ax2.grid(alpha=0.25); day_axis(ax2, n, hod0); ax2.legend(frameon=False, fontsize=8, ncol=3, loc="upper right")
        if banner and banner[0] <= i < banner[0] + banner[1]:
            ax2.axvspan(banner[0], banner[0] + banner[1], color="#d9534f", alpha=0.15); fig.text(0.5, 0.925, banner[2], ha="center", fontsize=11, color="#b52b27", fontweight="bold")
        fig.canvas.draw(); w.append_data(np.asarray(fig.canvas.buffer_rgba())[:, :, :3]); plt.close(fig)
    w.close(); print("  wrote", fname, flush=True)


def normal_day(arm, d=165):
    h = pd.read_csv(R / f"hourly_2023_r0_{arm}.csv"); i6 = int(np.where(h.hod.values == 6)[0][0]); h0 = d * 24 + i6
    return h.iloc[h0:h0 + 72].reset_index(drop=True)


def edge(arm, case):
    return pd.read_csv(R / "r0" / f"trace_edge_r0_{arm}_{case}.csv")


# ------------------------------------------------------------------ 2. hold video (72 h, no sun, no draw) per regime, four arms
HOLD_ARMS = ["water_only_B0", "pcm_B0", "pcm_ppo", "pcm_sac"]


def hold_video(c, d=165, sub=3):
    data = {a: pd.read_csv(R / f"r{c}" / f"trace_hold_r{c}_{a}_d{d}.csv") for a in HOLD_ARMS}
    n = len(data[HOLD_ARMS[0]]); ser = {a: {k: interp(df[k].values, sub) for k in ("T_w", "T_p", "f")} for a, df in data.items()}
    nf = len(ser[HOLD_ARMS[0]]["T_w"]); t_h = np.linspace(0, n - 1, nf); fname = f"hold_72h_regime{c}.mp4"; w = writer(fname)
    first = {a: {t: next((j for j, v in enumerate(data[a].T_w.values) if v < t), None) for t in (45, 40, 30)} for a in HOLD_ARMS}
    for k in range(nf):
        i = t_h[k]; fig = plt.figure(figsize=(12.8, 7.2), dpi=100)
        gs = fig.add_gridspec(2, 4, height_ratios=[1.1, 1], hspace=0.25, wspace=0.1, left=0.06, right=0.98, top=0.88, bottom=0.08)
        fig.suptitle(f"Assam regime {c}: 72 h hold after 18:00 on day {d}, no sun and no water drawn  |  hour {int(i)} after 18:00", fontsize=12, fontweight="bold", y=0.965)
        for j, a in enumerate(HOLD_ARMS):
            ax = fig.add_subplot(gs[0, j]); ax.set_xlim(0, 10); ax.set_ylim(0, 10); ax.axis("off"); ax.set_title(ARML[a], fontsize=11, color=ARMC[a] if a != "pcm_B0" else "#000")
            Tw, Tp, f = ser[a]["T_w"][k], ser[a]["T_p"][k], ser[a]["f"][k]
            draw_tank(ax, 2.2, 1.6, 5.6, 6.6, Tw, Tp, f, pcm=(a != "water_only_B0"))
            ax.text(5, 0.85, f"water {Tw:4.1f} °C", ha="center", fontsize=11, fontweight="bold")
            if a != "water_only_B0":
                ax.text(5, 0.2, f"PCM {Tp:4.1f} °C · melted {100 * f:3.0f} %", ha="center", fontsize=9)
            if Tw >= 45:
                ax.text(5, 8.7, "≥ 45 °C", ha="center", fontsize=11, color="#1b7f3b", fontweight="bold")
        ax2 = fig.add_subplot(gs[1, :])
        for a in HOLD_ARMS:
            ax2.plot(t_h[:k + 1], ser[a]["T_w"][:k + 1], lw=2, color=ARMC[a], label=ARML[a])
        for t_ in (45, 40, 30):
            ax2.axhline(t_, color="g", lw=0.6, ls=":"); ax2.text(n - 1, t_ + 0.5, f"{t_} °C", ha="right", fontsize=8, color="g")
        for a in HOLD_ARMS:
            for t_ in (45, 40):
                j0 = first[a][t_]
                if j0 is not None and t_h[k] >= j0:
                    ax2.plot([j0], [t_], marker="o", color=ARMC[a], ms=5)
        ax2.set_xlim(0, n - 1); ax2.set_ylim(15, 75); ax2.set_ylabel("Water temperature (°C)"); ax2.grid(alpha=0.25); day_axis(ax2, n, 18, "Time after charging stops at 18:00 (12 h ticks, local clock)"); ax2.legend(frameon=False, fontsize=9, ncol=4, loc="upper right")
        fig.canvas.draw(); w.append_data(np.asarray(fig.canvas.buffer_rgba())[:, :, :3]); plt.close(fig)
    w.close(); print("  wrote", fname, flush=True)


# ------------------------------------------------------------------ 3. retention campaign: all 12 start days, three regimes
def campaign(sub=3):
    days = [int(round(x)) for x in np.linspace(15, 345, 12)]
    D = {c: {a: np.array([pd.read_csv(R / f"r{c}" / f"trace_hold_r{c}_{a}_d{d}.csv").T_w.values for d in days]) for a in HOLD_ARMS} for c in range(3)}
    n = D[0][HOLD_ARMS[0]].shape[1]; xs = np.linspace(0, n - 1, (n - 1) * sub + 1); w = writer("campaign_72h_retention.mp4")
    for k in range(len(xs)):
        fig, axs = plt.subplots(1, 3, figsize=(12.8, 7.2), dpi=100, sharey=True); fig.subplots_adjust(left=0.06, right=0.98, top=0.86, bottom=0.1, wspace=0.08)
        fig.suptitle(f"Assam: 72 h retention campaign (12 start days through the year, 18:00 start, no sun, no draw)  |  hour {xs[k]:.0f}", fontsize=12, fontweight="bold")
        for c, ax in enumerate(axs):
            for a in HOLD_ARMS:
                for r_ in D[c][a]:
                    ax.plot(xs[:k + 1], np.interp(xs[:k + 1], np.arange(n), r_), color=ARMC[a], lw=0.6, alpha=0.25)
                ax.plot(xs[:k + 1], np.interp(xs[:k + 1], np.arange(n), D[c][a].mean(0)), color=ARMC[a], lw=2.5, label=ARML[a])
            for t_ in (45, 40, 30):
                ax.axhline(t_, color="g", lw=0.6, ls=":")
            ax.set_xlim(0, n - 1); ax.set_ylim(15, 75); ax.set_title(f"Regime {c}"); ax.grid(alpha=0.25); day_axis(ax, n, 18, "Time after 18:00 (12 h ticks)")
        axs[0].set_ylabel("Water temperature (°C)"); axs[0].legend(frameon=False, fontsize=8, loc="upper right")
        fig.canvas.draw(); w.append_data(np.asarray(fig.canvas.buffer_rgba())[:, :, :3]); plt.close(fig)
    w.close(); print("  wrote campaign_72h_retention.mp4", flush=True)


JOBS = {}
for arm, tag in (("pcm_ppo", "ppo"), ("pcm_sac", "sac")):
    JOBS[f"schematic_{tag}_normal_day.mp4"] = (lambda arm=arm, tag=tag: schematic(normal_day(arm), arm, f"Assam regime 0 system schematic", f"schematic_{tag}_normal_day.mp4", "normal days 165-167 of 2023"))
    JOBS[f"schematic_{tag}_heat_wave.mp4"] = (lambda arm=arm, tag=tag: schematic(edge(arm, "heat_wave"), arm, "Assam regime 0 system schematic", f"schematic_{tag}_heat_wave.mp4", "heat wave: ambient +8 °C, sunlight +15 %"))
    JOBS[f"schematic_{tag}_rain_cloud.mp4"] = (lambda arm=arm, tag=tag: schematic(edge(arm, "rain_cloud"), arm, "Assam regime 0 system schematic", f"schematic_{tag}_rain_cloud.mp4", "rain and cloud: sunlight × 0.2"))
    JOBS[f"schematic_{tag}_sensor_blackout.mp4"] = (lambda arm=arm, tag=tag: schematic(edge(arm, "sensor_blackout_12h"), arm, "Assam regime 0 system schematic", f"schematic_{tag}_sensor_blackout.mp4", "sensors lost, hours 24-36",
                                                                                         banner=(24, 12, "SENSORS DOWN: interlock fail-safe after 2 stale hours (pump on, PCM bypassed)")))
for c in range(3):
    JOBS[f"hold_72h_regime{c}.mp4"] = (lambda c=c: hold_video(c))
JOBS["campaign_72h_retention.mp4"] = campaign

if __name__ == "__main__":
    only = sys.argv[sys.argv.index("--only") + 1] if "--only" in sys.argv else None
    for k, f in JOBS.items():
        if only and only not in k:
            continue
        f()
