"""
scripts/c26_fluent_regimes.py
=============================
The seven-criteria ANSYS Fluent discharge study for regimes 1 and 2 (regime 0 lives in ansys/criteria_0..6).
Designs are read from results/m1_regime<k>/manifest.json (the same seven rules as regime 0; scripts/c20_m1_export.py),
energy numbers from that folder's annual_criteria.csv (the optimiser's own simulator, one select year, centre anchor).
Same 2-D proxy rule, same Fluent set-up (copy of ansys/criteria_common/templates/...). Fluent is a shape/time
cross-check, not validation. Resumable: a criterion with a complete time series is not re-run.

Usage (project root, every Fluent window closed):  python scripts/c26_fluent_regimes.py [1 2] [--report-only]
"""
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
COMMON = ROOT / "ansys" / "criteria_common"
HOURS, DT = 1.0, 60.0


def build(k):
    m = json.loads((ROOT / f"results/m1_regime{k}/manifest.json").read_text())
    a = pd.read_csv(ROOT / f"results/m1_regime{k}/annual_criteria.csv").set_index("key")
    n_opt = int(a.loc["criteria_0_optimal_reference", "N"])
    tpl = (COMMON / "templates" / "fluent_tank_discharge_criteria.py").read_text(encoding="utf-8")
    assert tpl.count("PROJECT = HERE.parents[1]") == 1
    tpl = tpl.replace("PROJECT = HERE.parents[1]", "PROJECT = HERE.parents[2]")     # one folder deeper than regime 0
    folders = []
    for c in m["criteria"]:
        key, n3 = c["key"], int(a.loc[c["key"], "N"])
        drawn, r2 = max(1, int(round(n3 * 34 / n_opt))), c["R_in"] * 0.5
        small = c["R_in"] < 0.02
        crit = {"key": key, "title": c["title"], "regime": k, "pcm": m["pcm"],
                "design": {x: c[x] for x in ("R_in", "fraction", "flow", "arrangement")},
                "n_3d": n3, "fraction_pct": 100 * c["fraction"], "frac_of_optimal_N": n3 / n_opt,
                "proxy": {"drawn_capsules": drawn, "r_in_2d_m": r2,
                          "rule": f"drawn = round(N_3d*34/{n_opt}); r_2d = 0.5*R_in_3d"},
                "mesh": {"nx": 340 if small else 260, "ny": 260 if small else 200},
                "run": {"hours": HOURS, "dt_s": DT}}
        f = ROOT / "ansys" / f"regime{k}" / key
        f.mkdir(parents=True, exist_ok=True)
        (f / "criteria.json").write_text(json.dumps(crit, indent=1), encoding="utf-8")
        (f / "fluent_tank_discharge_criteria.py").write_text(tpl, encoding="utf-8")
        shutil.copy(COMMON / "make_system_mesh.py", f / "make_system_mesh.py")
        folders.append(f)
    return folders


def complete(f):
    ts = list(f.glob("*_discharge_timeseries.csv"))
    return bool(ts) and pd.read_csv(ts[0]).minute.max() >= HOURS * 60 - 0.5


def run(f):
    if complete(f):
        print(f"  {f.parent.name}/{f.name}: already complete", flush=True)
        return True
    t0 = time.time()
    with open(f / "fluent_terminal.log", "w", encoding="utf-8") as log:
        try:
            rc = subprocess.run([sys.executable, "fluent_tank_discharge_criteria.py", "--print-every", "10", "--frame-every", "5"],
                                cwd=f, stdout=log, stderr=subprocess.STDOUT, timeout=3600).returncode
        except subprocess.TimeoutExpired:
            rc = "timeout"
    ok = complete(f)
    print(f"  {f.parent.name}/{f.name}: exit {rc}, complete={ok}, {time.time()-t0:.0f}s", flush=True)
    return ok


def report(k, folders):
    a = pd.read_csv(ROOT / f"results/m1_regime{k}/annual_criteria.csv").set_index("key")
    base = ROOT / "ansys" / f"regime{k}"
    fig, ax = plt.subplots(1, 3, figsize=(17, 5))
    rows = []
    for f in folders:
        if not complete(f):
            continue
        c = json.loads((f / "criteria.json").read_text())
        d = pd.read_csv(next(f.glob("*_discharge_timeseries.csv")))
        lw = 4.5 if not rows else 1.5       # criterion 0 wide, so max-all lying on it does not hide it
        lab = f"{c['title']} [{c['proxy']['drawn_capsules']} drawn / {c['n_3d']} real]"
        for j, col in enumerate(("water_avg_C", "pcm_avg_C", "liquid_fraction")):
            ax[j].plot(d.minute, d[col], label=lab, lw=lw)
        r = a.loc[c["key"]]
        rows.append({"criteria": c["title"], "drawn": c["proxy"]["drawn_capsules"], "n_3d": c["n_3d"],
                     "water_rise_K": d.water_avg_C.iloc[-1] - d.water_avg_C.iloc[0], "pcm_end_C": d.pcm_avg_C.iloc[-1],
                     "liq_frac_end": d.liquid_fraction.iloc[-1], "heat_to_water_kJ_per_m": d.heat_to_water_kJ_per_m.iloc[-1],
                     "gain_vs_plain_kWh_yr": r.paired_gain_window_kWh, "overheat_guard_h": r.shield_h})
    if not rows:
        return 0
    pcm = json.loads((folders[0] / "criteria.json").read_text())["pcm"]
    for x, t, y in zip(ax, ("Tank-water mean temperature", "Capsule mean temperature", "PCM liquid fraction"), ("C", "C", "-")):
        x.set_title(t); x.set_xlabel("simulated time [min]"); x.set_ylabel(y); x.grid(alpha=.3)
    ax[0].legend(fontsize=7)
    fig.suptitle(f"ANSYS Fluent whole-tank discharge - regime {k}, {pcm} (capsules melted at 70 C, water 30 C, no sun)")
    fig.tight_layout()
    fig.savefig(base / "FLUENT_comparison_all_criteria.png", dpi=130)
    plt.close(fig)
    t = pd.DataFrame(rows).round(3)
    t.to_csv(base / "FLUENT_summary_all_criteria.csv", index=False)
    md = [f"# Regime {k} ({pcm}) - the seven what-if designs in ANSYS Fluent", "",
          "Generated by `scripts/c26_fluent_regimes.py`. Fluent: 2-D slice, 1 h sealed discharge (shape and time behaviour only). "
          "Gain and overheat hours: the optimiser's own simulator, one select year, centre anchor (not the Fluent run).", "",
          "| criteria | capsules drawn / real | water rise K | liquid fraction left | gain over plain kWh/yr | overheat-guard h/yr |",
          "|---|---|---|---|---|---|"]
    md += [f"| {r.criteria} | {r.drawn} / {r.n_3d} | {r.water_rise_K:.2f} | {r.liq_frac_end:.3f} | {r.gain_vs_plain_kWh_yr:.1f} | {r.overheat_guard_h:.0f} |"
           for r in t.itertuples()]
    md += ["", "![comparison](FLUENT_comparison_all_criteria.png)", ""]
    (base / "README.md").write_text("\n".join(md), encoding="utf-8")
    return len(rows)


def main():
    regimes = [int(x) for x in sys.argv[1:] if x.isdigit()] or [1, 2]
    for k in regimes:
        folders = build(k)
        if "--report-only" not in sys.argv:
            for f in folders:
                if not run(f):
                    run(f)                  # one retry: the Student licence is sometimes still held by the previous session
                report(k, folders)
        print(f"regime {k}: {report(k, folders)} of 7 criteria complete", flush=True)


if __name__ == "__main__":
    main()
