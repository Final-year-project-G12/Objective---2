"""
matlab_video/cfd/make_cfd_videos_r1.py - CFD visualisations of the regime-1 frozen O2 design, each next to the O2 node model.

Video 1 (capsule, OpenFOAM): cfd_openfoam/cases_video/r1_conv70_r1_n40_w30 (= cases_l8/r1_conv70_r1_n40 re-run with fields saved every
  30 s to 2,100 s; the L8 run saved fields every 600 s only) - one capsule of the regime-1 design (n-Tricosane, R_in 29.9 mm,
  0.8 mm aluminium wall), solid at 30 C, in 70 C water with the node model's water-side film; buoyantPimpleFoam with natural
  convection inside the capsule, axisymmetric 5 deg wedge. Shown: temperature, liquid fraction with
  the convection velocity, and the melted fraction against time beside the node model's curve for the same duty
  (results/l8_node_curve_r1_design_flow.csv).
Video 2 (tank, ANSYS Fluent): ansys/criteria_0_optimal_reference - 2-D proxy of the whole tank (108 drawn capsules, plan proxy rule),
  discharge: capsules melted at 70 C in 30 C water, no sun, no draw, 2 h. Shown: the exported Fluent temperature and liquid-fraction
  frames (every 5 min) beside the node model under the same duty (matlab_video/cfd/node_discharge_r1.csv, node_discharge_r1.m).
Both are CONSISTENCY CROSS-CHECKS of the node model (plan R17), not validation and not experiment: no code reproduces a measured
case. Fluent's 2-D proxy is per metre of depth, so its absolute energies are not comparable with the 3-D tank; compare shapes/times.
Usage: python matlab_video/cfd/make_cfd_videos_r1.py
"""
import re
from pathlib import Path

import imageio.v2 as imageio
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.tri as mtri
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "matlab_video" / "videos"
CASE = ROOT / "cfd_openfoam" / "cases_video" / "r1_conv70_r1_n40_w30"   # copy of cases_l8/r1_conv70_r1_n40 (same setup), end 2,100 s, fields every 30 s
FLU = ROOT / "ansys" / "criteria_0_optimal_reference"
NUM = r"[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?"


# ------------------------------------------------------------------ OpenFOAM ASCII readers
def _list_block(text):
    """body of the first top-level 'N ( ... )' list"""
    m = re.search(r"\n(\d+)\s*\n\(", text)
    n, start = int(m.group(1)), m.end()
    return n, text[start:text.rfind(")")]


def read_points(f):
    n, body = _list_block(f.read_text())
    p = np.array(re.findall(rf"\(({NUM}) ({NUM}) ({NUM})\)", body), float)
    assert len(p) == n
    return p


def read_faces(f):
    n, body = _list_block(f.read_text())
    faces = [list(map(int, g.split())) for g in re.findall(r"\d+\(([\d ]+)\)", body)]
    assert len(faces) == n
    return faces


def read_labels(f):
    n, body = _list_block(f.read_text())
    v = np.array(body.split(), int)
    return v[:n]


def read_field(f, ncell, vector=False):
    s = f.read_text()
    m = re.search(r"internalField\s+uniform\s+(\(.*?\)|" + NUM + ")", s)
    if m:
        val = np.array(re.findall(NUM, m.group(1)), float)
        return np.tile(val, (ncell, 1)) if vector else np.full(ncell, val[0])
    m = re.search(r"internalField\s+nonuniform\s+List<\w+>\s*\n?(\d+)\s*\n\(\n", s)
    n, start = int(m.group(1)), m.end()
    body = s[start:s.index("\n)", start)]                  # only the cell list, never the boundaryField
    if vector:
        v = np.array(re.findall(rf"\(({NUM}) ({NUM}) ({NUM})\)", body), float)
    else:
        v = np.array(body.split(), float)
    assert len(v) == ncell, (f, len(v), ncell)
    return v


def cell_centres(case):
    pm = case / "constant" / "polyMesh"
    pts, faces = read_points(pm / "points"), read_faces(pm / "faces")
    own, nei = read_labels(pm / "owner"), read_labels(pm / "neighbour")
    ncell = own.max() + 1
    fc = np.array([pts[f].mean(0) for f in faces])
    acc, cnt = np.zeros((ncell, 3)), np.zeros(ncell)
    np.add.at(acc, own, fc); np.add.at(cnt, own, 1)
    np.add.at(acc, nei, fc[:len(nei)]); np.add.at(cnt, nei, 1)
    return acc / cnt[:, None], ncell


# ------------------------------------------------------------------ video 1: one capsule (OpenFOAM)
def capsule_video():
    cc, ncell = cell_centres(CASE)
    z, r = cc[:, 0], cc[:, 1]                       # gravity is -x, so x is "up"; y is the radius (axisymmetric about x)
    R = np.abs(read_points(CASE / "constant" / "polyMesh" / "points")[:, 0]).max()
    X, Z = np.r_[-r, r], np.r_[z, z]                # mirror the half-section into a full cross-section
    tri = mtri.Triangulation(X, Z)
    xm, zm = X[tri.triangles].mean(1), Z[tri.triangles].mean(1)
    tri.set_mask(xm ** 2 + zm ** 2 > (R * 1.0) ** 2)
    times = sorted(int(p.name) for p in CASE.iterdir() if p.name.isdigit() and (p / "T").exists())
    mel = pd.read_csv(next((CASE / "postProcessing" / "meltAndTemp" / "0").glob("*.dat")), sep=r"\s+", comment="#",
                      names=["t", "T_K", "f"])
    mel = pd.concat([pd.DataFrame({"t": [0], "T_K": [303.15], "f": [0.0]}), mel], ignore_index=True)
    node = pd.read_csv(ROOT / "results" / "l8_node_curve_r1_design_flow.csv")
    node = pd.concat([pd.DataFrame({"time_s": [0], "f": [0.0]}), node], ignore_index=True)
    film = pd.read_csv(ROOT / "results" / "l8_node_capsule.csv").query("design == 'r1' and film == 'design_flow'")["h_film_W_m2K"].iloc[0]
    sub = np.arange(0, ncell, 7)
    w = imageio.get_writer(OUT / "assam_cfd_openfoam_capsule_regime1.mp4", fps=8, quality=8, macro_block_size=1)
    for t in times:
        d = CASE / str(t)
        T = read_field(d / "T", ncell) - 273.15
        fa = next(d.glob("solidificationMeltingSource1*alpha1"), None)   # the ':' in this OpenFOAM name is stored as a substitute character on Windows
        assert fa is not None or t == 0, f"liquid-fraction field missing at t = {t}"
        a = read_field(fa, ncell) if fa is not None else np.zeros(ncell)
        U = read_field(d / "U", ncell, vector=True)
        fig = plt.figure(figsize=(16, 8.4), dpi=110)
        fig.suptitle("Inside ONE capsule of the regime-1 O2 design - OpenFOAM CFD (natural convection inside the capsule)\n"
                     f"n-Tricosane (C23), inner radius {R*1000:.1f} mm, 0.8 mm aluminium wall | capsule starts solid at 30 C in 70 C water "
                     f"(water-side film {film:.0f} W/m2K, as in the node model)   |   t = {t/60:.1f} min", fontsize=12)
        ax1 = fig.add_axes([0.03, 0.08, 0.29, 0.74]); ax2 = fig.add_axes([0.36, 0.08, 0.29, 0.74]); ax3 = fig.add_axes([0.745, 0.14, 0.24, 0.62])
        for ax in (ax1, ax2):
            ax.set_aspect("equal"); ax.axis("off")
            th = np.linspace(0, 2 * np.pi, 200); ax.plot(R * np.cos(th), R * np.sin(th), "k-", lw=3)
        c1 = ax1.tripcolor(tri, np.r_[T, T], cmap="jet", vmin=30, vmax=70, shading="gouraud")
        fig.colorbar(c1, ax=ax1, fraction=0.04, pad=0.02, label="temperature (C)")
        ax1.set_title("Temperature (C)")
        c2 = ax2.tripcolor(tri, np.r_[a, a], cmap="jet", vmin=0, vmax=1, shading="gouraud")
        fig.colorbar(c2, ax=ax2, fraction=0.04, pad=0.02, label="liquid fraction (0 solid, 1 melted)")
        sp = np.hypot(U[sub, 0], U[sub, 1]); umax = max(sp.max(), 1e-9)
        ax2.quiver(np.r_[-r[sub], r[sub]], np.r_[z[sub], z[sub]], np.r_[-U[sub, 1], U[sub, 1]], np.r_[U[sub, 0], U[sub, 0]],
                   color="w", scale=umax * 18, width=0.004)
        ax2.set_title(f"Liquid fraction + flow of the melted wax (max {umax*1000:.2f} mm/s)")
        ax3.plot(mel.t / 60, mel.f, "r-", lw=2, label="OpenFOAM CFD (convection inside)")
        ax3.plot(node.time_s / 60, node.f, "b--", lw=2, label="O2 node model (same film)")
        k = int(np.searchsorted(mel.t.values, t)); ax3.plot(t / 60, mel.f.iloc[min(k, len(mel) - 1)], "ro", ms=9)
        ax3.axvline(t / 60, color="m"); ax3.set_xlim(0, times[-1] / 60); ax3.set_ylim(-0.02, 1.05); ax3.grid(alpha=0.4)
        ax3.set_xlabel("time (min)"); ax3.set_ylabel("melted fraction of the capsule"); ax3.legend(loc="lower right", fontsize=9)
        ax3.set_title("How fast the capsule melts")
        fig.text(0.01, 0.01, "CFD consistency cross-check of the O2 node model (not validation, not experiment). Axisymmetric 5-degree wedge, "
                 "1,600 cells; the half-section is mirrored for display. Arrows: velocity of the liquid wax.", fontsize=8.5, color="0.35")
        fig.canvas.draw(); w.append_data(np.asarray(fig.canvas.buffer_rgba())[:, :, :3]); plt.close(fig)
    w.close()
    print("capsule video:", len(times), "frames; OpenFOAM full melt at", mel.t[mel.f >= 0.999].iloc[0] / 60, "min; node model at",
          node.time_s[node.f >= 0.999].iloc[0] / 60, "min")


# ------------------------------------------------------------------ video 2: whole tank discharge (Fluent)
def tank_video():
    ts = pd.read_csv(FLU / "criteria_0_optimal_reference_discharge_timeseries.csv")
    nd = pd.read_csv(ROOT / "matlab_video" / "cfd" / "node_discharge_r1.csv")
    fr = FLU / "figures" / "frames"
    mins = list(range(0, 121, 5))
    w = imageio.get_writer(OUT / "assam_cfd_fluent_tank_regime1.mp4", fps=3, quality=8, macro_block_size=1)
    for m in mins:
        tag = "000" if m == 0 else f"{m:04d}"
        imT, imF = imageio.imread(fr / f"temp_{tag}.png")[90:715, :700], imageio.imread(fr / f"liqfrac_{tag}.png")[90:715, :700]   # tank + scale, no logo
        fig = plt.figure(figsize=(18, 8.6), dpi=100)
        fig.suptitle("Whole tank, regime-1 O2 design - ANSYS Fluent 2026 R1 (2-D slice of the tank) | discharge: capsules start melted at 70 C "
                     f"in 30 C water, no sun, no hot-water draw   |   t = {m} min", fontsize=12)
        a1 = fig.add_axes([0.0, 0.05, 0.34, 0.85]); a2 = fig.add_axes([0.33, 0.05, 0.34, 0.85])
        for ax, im, ttl in ((a1, imT, "Fluent: temperature (K; 303 K = 30 C, 343 K = 70 C)"), (a2, imF, "Fluent: liquid fraction")):
            ax.imshow(im); ax.axis("off"); ax.set_title(ttl, fontsize=12)
        b1 = fig.add_axes([0.70, 0.56, 0.28, 0.32]); b2 = fig.add_axes([0.70, 0.10, 0.28, 0.32])
        b1.plot(ts.minute, ts.liquid_fraction, "r-", lw=2, label="Fluent 2-D tank")
        b1.plot(nd.minute, nd.liquid_fraction, "b--", lw=2, label="O2 node model (3-D tank)")
        b1.axvline(m, color="m"); b1.set_ylim(0, 1.05); b1.set_xlim(0, 120); b1.grid(alpha=0.4)
        b1.set_ylabel("PCM liquid fraction"); b1.set_title("Wax still liquid (freezing as it gives heat)"); b1.legend(fontsize=9)
        b2.plot(ts.minute, ts.water_avg_C, "r-", lw=2, label="Fluent: water mean")
        b2.plot(ts.minute, ts.pcm_avg_C, "r:", lw=2, label="Fluent: PCM mean")
        b2.plot(nd.minute, nd.water_mean_C, "b--", lw=2, label="node model: water mean")
        b2.plot(nd.minute, nd.pcm_mean_C, "b-.", lw=1.5, label="node model: PCM mean")
        b2.axvline(m, color="m"); b2.set_xlim(0, 120); b2.set_ylim(25, 72); b2.grid(alpha=0.4)
        b2.set_xlabel("time (min)"); b2.set_ylabel("C"); b2.set_title("Water warms, wax cools"); b2.legend(fontsize=8, ncol=2)
        fig.text(0.01, 0.01, "CFD consistency cross-check (not validation, not experiment). Fluent draws a 2-D proxy of the 3-D tank "
                 "(108 capsules of half radius, plan rule); its energies are per metre of depth, so compare the shape and timing, not kWh.",
                 fontsize=8.5, color="0.35")
        fig.canvas.draw(); img = np.asarray(fig.canvas.buffer_rgba())[:, :, :3]
        for _ in range(2):
            w.append_data(img)
        plt.close(fig)
    w.close()
    print("tank video:", len(mins), "frames (each held 2 x 1/3 s); Fluent liquid 1.00 ->", ts.liquid_fraction.iloc[-1],
          "| node model ->", round(nd.liquid_fraction.iloc[-1], 3))


if __name__ == "__main__":
    import sys
    OUT.mkdir(parents=True, exist_ok=True)
    which = sys.argv[1:] or ["capsule", "tank"]
    if "capsule" in which:
        capsule_video()
    if "tank" in which:
        tank_video()
