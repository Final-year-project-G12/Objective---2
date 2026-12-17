"""
src/optimize/anova.py
========================
O2 G8 / S1 - one-way-per-factor ANOVA for a balanced orthogonal array (Taguchi L9), after Chen et al. 2025
(Tables 13/17). Contribution % = SS_factor / SS_total. The error term comes from the weather-year replicates of each
run, so it is the year-to-year spread and NOT independent replication of the design: p-values are optimistic
(Chen's own five "repeat" columns have the same property) and are reported as a screening aid only.
"""

import pandas as pd
from scipy import stats

# Taguchi L9 (3^4): level indices 0..2 for factors A..D
L9 = [(0, 0, 0, 0), (0, 1, 1, 1), (0, 2, 2, 2),
      (1, 0, 1, 2), (1, 1, 2, 0), (1, 2, 0, 1),
      (2, 0, 2, 1), (2, 1, 0, 2), (2, 2, 1, 0)]


def anova(df: pd.DataFrame, factors, response: str) -> pd.DataFrame:
    """Main-effects ANOVA. Balanced data (full L9): identical to the one-way SS. Unbalanced data (runs rejected by the geometry
    check, Assam rebuild 2026-11-29): Type II sums of squares from an additive OLS model, so SS are adjusted for the other factors
    and the error SS cannot go negative (the one-way formula double-counted overlapping effects; contributions then exceeded 100 %).
    Contribution % = SS_factor / SS_total; with unbalanced data the factor SS need not sum with the error to SS_total."""
    import statsmodels.api as sm
    from statsmodels.formula.api import ols
    d = df[list(factors) + [response]].copy()
    d.columns = [f"f{i}" for i in range(len(factors))] + ["y"]
    d["y"] = d["y"].astype(float)
    sst = float(((d.y - d.y.mean()) ** 2).sum())
    keep = [f"f{i}" for i in range(len(factors)) if d[f"f{i}"].nunique() > 1]
    m = ols("y ~ " + " + ".join(f"C({k})" for k in keep), data=d).fit()
    tab = sm.stats.anova_lm(m, typ=2)
    out = []
    for i, f in enumerate(factors):
        k = f"C(f{i})"
        if k in tab.index:
            r = tab.loc[k]
            out.append({"factor": f, "response": response, "SS": float(r.sum_sq), "dof": int(r.df),
                        "contribution_pct": 100.0 * r.sum_sq / sst if sst > 0 else 0.0,
                        "F": float(r.F) if pd.notna(r.F) else float("inf"), "p": float(r["PR(>F)"]) if pd.notna(r["PR(>F)"]) else 0.0})
        else:
            out.append({"factor": f, "response": response, "SS": 0.0, "dof": 0, "contribution_pct": 0.0, "F": float("nan"), "p": float("nan")})
    r = tab.loc["Residual"]
    out.append({"factor": "error(year replicates)", "response": response, "SS": float(r.sum_sq), "dof": int(r.df),
                "contribution_pct": 100.0 * r.sum_sq / sst if sst > 0 else 0.0, "F": float("nan"), "p": float("nan")})
    return pd.DataFrame(out)
