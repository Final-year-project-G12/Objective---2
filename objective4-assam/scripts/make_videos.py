"""Objective 4 (Assam) simulation videos from the MATLAB twin's hourly traces (regime 0, savE OM46, 292 capsules, 45 C target).
Three arms side by side (water-only tank / PCM + always charge / PCM + PPO): tank coloured by water temperature, capsules by melt fraction,
pump and PCM-loop state, live temperature traces. Output: results_matlab/videos/*.mp4.   python scripts/make_videos.py [--only name]"""
import sys
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle, Circle, FancyArrow
import imageio.v2 as imageio

ROOT = Path(__file__).resolve().parents[1]
R = ROOT / "results_matlab"
OUT = R / "videos"; OUT.mkdir(parents=True, exist_ok=True)
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ARMS = [("water_only_B0", "Water-only tank (always charge)"), ("pcm_B0", "PCM tank, always charge"), ("pcm_ppo", "PCM tank + PPO controller")]
CT, CF = plt.get_cmap("coolwarm"), plt.get_cmap("RdYlBu_r")
FPS, SUB = 12, 4                      # 4 interpolated frames per simulated hour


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


def interp(df, col):
    x = np.arange(len(df)); xs = np.linspace(0, len(df) - 1, (len(df) - 1) * SUB + 1)
    return np.interp(xs, x, df[col].values)


def mode_of(df, i):
    return int(df["mode"].values[min(int(round(i)), len(df) - 1)]), int(df["pump"].values[min(int(round(i)), len(df) - 1)])


def render(data, title, fname, subtitle="", banner=None):
    """data: {arm: DataFrame with T_w, T_p, f, pump, mode, GHI, hod}"""
    n = len(next(iter(data.values())))
    series = {a: {c: interp(d, c) for c in ("T_w", "T_p", "f", "GHI")} for a, d in data.items()}
    nf = len(series[ARMS[0][0]]["T_w"]); hod0 = int(next(iter(data.values())).hod.values[0])
    path = OUT / fname
    wr = imageio.get_writer(str(path), fps=FPS, codec="libx264", quality=7, macro_block_size=16, pixelformat="yuv420p")
    t_h = np.linspace(0, n - 1, nf)
    for k in range(nf):
        fig = plt.figure(figsize=(12.8, 7.2), dpi=100)
        gs = fig.add_gridspec(2, 3, height_ratios=[1.25, 1], hspace=0.28, wspace=0.12, left=0.05, right=0.98, top=0.88, bottom=0.08)
        i = t_h[k]; hh = (hod0 + int(i)) % 24
        fig.suptitle(f"{title}   |   {subtitle}   |   hour {int(i):02d} of {n - 1}, local time {hh:02d}:00", fontsize=12, fontweight="bold", y=0.965)
        for j, (a, lab) in enumerate(ARMS):
            ax = fig.add_subplot(gs[0, j]); ax.set_xlim(0, 10); ax.set_ylim(0, 10); ax.axis("off"); ax.set_title(lab, fontsize=11)
            s = series[a]; Tw, Tp, f, g = s["T_w"][k], s["T_p"][k], s["f"][k], s["GHI"][k]
            mode, pump = mode_of(data[a], i)
            ax.add_patch(Rectangle((2.2, 1.6), 5.2, 6.4, fc=CT(np.clip((Tw - 15) / 60, 0, 1)), ec="#333", lw=2.5))
            if a != "water_only_B0":
                rng = np.random.default_rng(3)
                for cx in np.linspace(2.9, 6.7, 6):
                    for cy in np.linspace(2.3, 7.3, 8):
                        ax.add_patch(Circle((cx, cy), 0.27, fc=CF(np.clip(f, 0, 1)), ec="#222", lw=0.8))
            ax.add_patch(Rectangle((0.2, 8.6), 1.6, 1.1, fc="#f2c94c", ec="#b8860b", alpha=np.clip(g / 900, 0.05, 1)))
            ax.text(1.0, 9.15, "sun", ha="center", va="center", fontsize=8)
            ax.add_patch(FancyArrow(1.0, 8.5, 1.1, -1.0, width=0.18, color="#2d9cdb" if pump else "#bbb", length_includes_head=True))
            ax.text(0.2, 7.2, "pump ON" if pump else "pump OFF", fontsize=9, color="#1b7f3b" if pump else "#a00")
            ax.text(4.8, 0.85, f"water {Tw:4.1f} °C", ha="center", fontsize=11, fontweight="bold")
            if a != "water_only_B0":
                ax.text(4.8, 0.2, f"PCM {Tp:4.1f} °C · melted {100 * f:3.0f} %", ha="center", fontsize=9)
                ax.text(7.9, 7.2, ["PCM bypassed", "PCM low flow", "PCM nominal", "PCM high flow"][mode], fontsize=8.5, color="#333")
            if Tw >= 45:
                ax.text(4.8, 8.3, "≥ 45 °C: usable hot water", ha="center", fontsize=8.5, color="#1b7f3b")
        ax2 = fig.add_subplot(gs[1, :])
        ax2.fill_between(t_h[:k + 1], 0, series[ARMS[0][0]]["GHI"][:k + 1] / 900 * 75, color="#f2c94c", alpha=0.35, label="sunlight (scaled)")
        for a, lab in ARMS:
            ax2.plot(t_h[:k + 1], series[a]["T_w"][:k + 1], lw=2, label="water: " + {"water_only_B0": "plain tank", "pcm_B0": "PCM + always charge", "pcm_ppo": "PCM + PPO"}[a])
        ax2.plot(t_h[:k + 1], series["pcm_ppo"]["T_p"][:k + 1], ":", lw=1.4, color="#0072B2", label="PCM, PPO")
        ax2.axhline(45, color="g", lw=0.8); ax2.set_xlim(0, n - 1); ax2.set_ylim(10, 78); ax2.set_ylabel("Temperature (°C)"); day_axis(ax2, n, hod0)
        ax2.legend(frameon=False, fontsize=8, ncol=5, loc="upper right"); ax2.grid(alpha=0.25)
        if banner and banner[0] <= i < banner[0] + banner[1]:
            ax2.axvspan(banner[0], banner[0] + banner[1], color="#d9534f", alpha=0.15)
            fig.text(0.5, 0.915, banner[2], ha="center", fontsize=12, color="#b52b27", fontweight="bold")
        fig.canvas.draw(); wr.append_data(np.asarray(fig.canvas.buffer_rgba())[:, :, :3]); plt.close(fig)
    wr.close(); print("  wrote", path.name, f"{path.stat().st_size / 1e6:.1f} MB")


def edge(case):
    return {a: pd.read_csv(R / "r0" / f"trace_edge_r0_{a}_{case}.csv") for a, _ in ARMS}


def three_arm_days():
    d = {}
    for a, _ in ARMS:
        h = pd.read_csv(R / f"hourly_2023_r0_{a}.csv"); i6 = int(np.where(h.hod.values == 6)[0][0]); h0 = 120 * 24 + i6
        d[a] = h.iloc[h0:h0 + 72].reset_index(drop=True)
    return d


JOBS = {
    "o4_three_arm_days_120_2023.mp4": lambda: render(three_arm_days(), "Assam regime 0 · three arms", "o4_three_arm_days_120_2023.mp4", "2023, days 120-122 (MATLAB twin)"),
    "edge_clear.mp4": lambda: render(edge("clear"), "Edge case: clear sky", "edge_clear.mp4", "950 W/m² clear-sky days"),
    "edge_heat_wave.mp4": lambda: render(edge("heat_wave"), "Edge case: heat wave", "edge_heat_wave.mp4", "ambient +8 °C, sunlight +15 %"),
    "edge_rain_cloud.mp4": lambda: render(edge("rain_cloud"), "Edge case: rain and cloud", "edge_rain_cloud.mp4", "sunlight × 0.2"),
    "edge_sensor_blackout.mp4": lambda: render(edge("sensor_blackout_12h"), "Edge case: 12 h sensor blackout", "edge_sensor_blackout.mp4", "sensors lost, hours 24-36",
                                                banner=(24, 12, "SENSORS DOWN: after 2 stale hours the interlock puts both PCM tanks in fail-safe (pump on, PCM bypassed)")),
}
if __name__ == "__main__":
    only = sys.argv[sys.argv.index("--only") + 1] if "--only" in sys.argv else None
    for k, f in JOBS.items():
        if only and only not in k:
            continue
        f()
