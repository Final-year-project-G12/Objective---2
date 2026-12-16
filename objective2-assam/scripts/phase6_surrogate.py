"""
scripts/phase6_surrogate.py - OBJECTIVE 2, PHASE 6 (Assam): surrogate model, arrangement as a first-class feature.

Performance regressors (trained ONLY on geometrically feasible, simulator-converged TRAIN rows; arrangement one-hot):
  linear (ridge) baseline | quadratic RSM | Extra Trees | Hist-gradient-boosting | small MLP ensemble
  targets: gain_vs_plain_pct (paired gain over the water-only tank, primary) and useful_energy_kWh
Feasibility classifier: trained on the FULL train row set (feasible + geometry-rejected).
Reported: MAE / RMSE / R2 pooled AND by regime, by PCM, by arrangement; arrangement feature importance (permutation, summed
over its 3 one-hot columns); feasibility recall/precision (also near the loading boundary).
Hold-out = the complete-case_id split written by Phase 5 (never trained on).
Run:  python scripts/phase6_surrogate.py
"""
import json
import sys
import warnings
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from sklearn.ensemble import ExtraTreesRegressor, HistGradientBoostingRegressor, HistGradientBoostingClassifier
from sklearn.inspection import permutation_importance
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score, recall_score, precision_score, roc_auc_score
from sklearn.neural_network import MLPRegressor
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import PolynomialFeatures, StandardScaler

warnings.filterwarnings("ignore")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from config import RESULTS_DIR
from src.optimize.features import build_features, analytic_features, ARRS
from src.io_utils import write_manifest_sidecar
from src.optimize.surrogate_models import MLPEnsemble

OUT = RESULTS_DIR / "phase6"
OUT.mkdir(parents=True, exist_ok=True)
SEED = 20261115
TARGETS = ["gain_vs_plain_pct", "useful_energy_kWh"]
COL = {"single-layer": "#0072B2", "staggered": "#E69F00", "radial": "#009E73"}


def make_models():
    return {
        "ridge_linear": make_pipeline(StandardScaler(), Ridge(alpha=1.0)),
        "quadratic_RSM": make_pipeline(StandardScaler(), PolynomialFeatures(2, include_bias=False), StandardScaler(), Ridge(alpha=10.0)),
        "extra_trees": ExtraTreesRegressor(n_estimators=500, min_samples_leaf=2, n_jobs=-1, random_state=SEED),
        "hist_gb": HistGradientBoostingRegressor(max_iter=400, learning_rate=0.05, random_state=SEED),
        "mlp_ensemble": MLPEnsemble(),
    }


def metrics(y, p):
    return {"MAE": mean_absolute_error(y, p), "RMSE": float(np.sqrt(mean_squared_error(y, p))), "R2": r2_score(y, p) if len(y) > 2 else np.nan}


def main():
    df = pd.read_csv(RESULTS_DIR / "phase5" / "design_cases.csv")
    sim = df[df.sim_ok & df.geometry_valid].copy()
    tr, ho = sim[sim.split == "train"], sim[sim.split == "holdout"]
    print(f"regression rows: train {len(tr)}, hold-out {len(ho)} (feasible, simulated)")
    Xtr, Xho = build_features(tr), build_features(ho)
    rows, preds, fitted = [], {}, {}
    for tgt in TARGETS:
        for name, mdl in make_models().items():
            mdl.fit(Xtr, tr[tgt])
            p_ho, p_tr = mdl.predict(Xho), mdl.predict(Xtr)
            rows.append({"target": tgt, "model": name, "split": "holdout", **metrics(ho[tgt], p_ho)})
            rows.append({"target": tgt, "model": name, "split": "train", **metrics(tr[tgt], p_tr)})
            preds[(tgt, name)] = p_ho
            fitted[(tgt, name)] = mdl
            print(f"  {tgt:20s} {name:14s} hold-out R2={rows[-2]['R2']:.3f} MAE={rows[-2]['MAE']:.4f}")
    met = pd.DataFrame(rows)
    met.to_csv(OUT / "surrogate_metrics.csv", index=False)
    # model choice: best hold-out RMSE on the primary target
    h = met[(met.split == "holdout") & (met.target == "gain_vs_plain_pct")].sort_values("RMSE")
    best = h.iloc[0]["model"]
    print("chosen regressor (primary target):", best)

    # error by group, chosen model, both targets
    grp_rows = []
    for tgt in TARGETS:
        p = preds[(tgt, best)]
        for gname, gcol in (("regime", "cluster_id"), ("pcm", "pcm"), ("arrangement", "arrangement")):
            for gv, idx in ho.reset_index(drop=True).groupby(gcol).groups.items():
                grp_rows.append({"target": tgt, "model": best, "group_by": gname, "group": gv, "n": len(idx),
                                 **metrics(ho[tgt].values[list(idx)], p[list(idx)])})
    pd.DataFrame(grp_rows).to_csv(OUT / "surrogate_error_by_group.csv", index=False)

    # permutation importance on the primary target, arrangement summed over its one-hot columns
    imp = permutation_importance(fitted[("gain_vs_plain_pct", best)], Xho, ho["gain_vs_plain_pct"], n_repeats=20, random_state=SEED,
                                 scoring="r2")
    fi = pd.DataFrame({"feature": Xho.columns, "importance_mean": imp.importances_mean, "importance_sd": imp.importances_std})
    arr_cols = [f"arr_{a}" for a in ARRS]
    arr_row = pd.DataFrame([{"feature": "ARRANGEMENT (sum of 3 one-hot)", "importance_mean": fi[fi.feature.isin(arr_cols)].importance_mean.sum(),
                             "importance_sd": float(np.sqrt((fi[fi.feature.isin(arr_cols)].importance_sd ** 2).sum()))}])
    fi = pd.concat([fi, arr_row]).sort_values("importance_mean", ascending=False)
    fi.to_csv(OUT / "feature_importance.csv", index=False)

    # feasibility classifier (full train rows incl. rejected)
    full_tr, full_ho = df[df.split == "train"], df[df.split == "holdout"]
    Ftr, Fho = analytic_features(full_tr), analytic_features(full_ho)
    clf = HistGradientBoostingClassifier(max_iter=300, learning_rate=0.08, random_state=SEED).fit(Ftr, full_tr.geometry_valid.astype(int))
    pf = clf.predict_proba(Fho)[:, 1]
    yf = full_ho.geometry_valid.astype(int).values
    near = (Fho["fraction"] > 0.015) & (Fho["fraction"] < 0.035) | (Fho["fraction"] > 0.27) & (Fho["fraction"] < 0.33)
    clf_rows = [{"scope": "hold-out all", "n": len(yf), "n_feasible": int(yf.sum()), "recall_feasible": recall_score(yf, pf > 0.5),
                 "precision_feasible": precision_score(yf, pf > 0.5), "auc": roc_auc_score(yf, pf) if len(set(yf)) > 1 else np.nan}]
    if near.sum() > 5 and len(set(yf[near.values])) > 1:
        clf_rows.append({"scope": "near loading boundary (2-3.5 % / 27-33 %)", "n": int(near.sum()), "n_feasible": int(yf[near.values].sum()),
                         "recall_feasible": recall_score(yf[near.values], pf[near.values] > 0.5),
                         "precision_feasible": precision_score(yf[near.values], pf[near.values] > 0.5), "auc": roc_auc_score(yf[near.values], pf[near.values])})
    pd.DataFrame(clf_rows).to_csv(OUT / "feasibility_classifier_metrics.csv", index=False)

    # extrapolation audit: share of hold-out rows outside the training feature box
    lo, hi = Xtr.min(), Xtr.max()
    outside = ((Xho < lo - 1e-9) | (Xho > hi + 1e-9)).any(axis=1).mean()

    # save models
    joblib.dump({"regressors": {t: fitted[(t, best)] for t in TARGETS}, "best_name": best, "classifier": clf,
                 "feature_columns": list(Xtr.columns), "analytic_columns": list(Ftr.columns),
                 "train_feature_min": lo.to_dict(), "train_feature_max": hi.to_dict(), "seed": SEED}, OUT / "surrogate_models.joblib")

    # plots
    fig, axs = plt.subplots(1, 2, figsize=(11, 4.6))
    p = preds[("gain_vs_plain_pct", best)]
    for a in ARRS:
        m = (ho.arrangement == a).values
        axs[0].scatter(ho["gain_vs_plain_pct"].values[m], p[m], s=14, color=COL[a], alpha=0.7, label=a)
    lim = [min(ho.gain_vs_plain_pct.min(), p.min()), max(ho.gain_vs_plain_pct.max(), p.max())]
    axs[0].plot(lim, lim, "k--", lw=1); axs[0].set_xlabel("Simulator gain over plain tank (%)"); axs[0].set_ylabel("Surrogate prediction (%)")
    axs[0].set_title(f"Hold-out parity ({best}, R2={h.iloc[0]['R2']:.2f})"); axs[0].legend(frameon=False, fontsize=8)
    res = ho["gain_vs_plain_pct"].values - p
    axs[1].scatter(p, res, s=12, color="#555555", alpha=0.6); axs[1].axhline(0, color="k", lw=0.8)
    axs[1].set_xlabel("Surrogate prediction (%)"); axs[1].set_ylabel("Residual (%)"); axs[1].set_title("Hold-out residuals")
    fig.savefig(OUT / "parity_and_residuals.png", dpi=150, bbox_inches="tight"); plt.close(fig)
    top = fi.head(12).iloc[::-1]
    fig, ax = plt.subplots(figsize=(7, 4.6))
    ax.barh(top.feature, top.importance_mean, xerr=top.importance_sd, color=["#D55E00" if f.startswith("ARRANGEMENT") else "#0072B2" for f in top.feature])
    ax.set_xlabel("Permutation importance (drop in hold-out R2)"); ax.set_title("Surrogate feature importance (arrangement highlighted)")
    fig.savefig(OUT / "feature_importance.png", dpi=150, bbox_inches="tight"); plt.close(fig)

    summary = {"chosen_regressor": best, "holdout_R2_gain": float(h.iloc[0]["R2"]), "holdout_RMSE_gain": float(h.iloc[0]["RMSE"]),
               "n_train": int(len(tr)), "n_holdout": int(len(ho)), "holdout_share_outside_train_box": float(outside),
               "arrangement_importance": float(arr_row.importance_mean.iloc[0]), "classifier": clf_rows, "seed": SEED}
    (OUT / "phase6_summary.json").write_text(json.dumps(summary, indent=2, default=float), encoding="utf-8")
    write_manifest_sidecar(OUT / "phase6_summary.json", {"phase": 6})
    print(json.dumps(summary, indent=1, default=float))


if __name__ == "__main__":
    main()
