"""Daily aggregation of sub-step records (used for the short-run report; tested against independent sources)."""
from __future__ import annotations

import pandas as pd

from .metrics import event_table


def daily_table(run, tank, dt_s: float) -> pd.DataFrame:
    """One row per IST day. Energies in kWh; temperatures in C.

    dE_stored = M*cp*(T_end_of_day - T_end_of_previous_day); E_residual = E_collector - E_draw - E_loss - dE_stored (should be ~0).
    T_out_* are the mass-weighted mean outlet temperatures of the 07:00 and 19:00 IST draw events.
    """
    rec, M = run.records, tank.capacity_J_K
    k = dt_s / 3.6e6                                           # W summed over sub-steps -> kWh
    ev = event_table(rec).pivot(index="ist_date", columns="hour_ist", values="T_out_mean_C")
    rows, T_prev = [], run.T_start_eval_C
    for d, g in rec.groupby("ist_date", sort=True):
        T_end = g.T_w_C.iloc[-1]
        e_u, e_l, e_d, e_c = g.Q_u_W.sum() * k, g.Q_loss_W.sum() * k, g.Q_load_W.sum() * k, g.Q_curtailed_W.sum() * k
        dU = M * (T_end - T_prev) / 3.6e6
        rows.append(dict(ist_date=d, T_tank_mean_C=g.T_w_C.mean(), T_tank_min_C=g.T_w_C.min(), T_tank_max_C=g.T_w_C.max(),
                         T_tank_end_C=T_end, GHI_daily_kWh_m2=g.GHI_Wm2.sum() * dt_s / 3600.0 / 1000.0,   # W/m2 * h -> kWh/m2
                         E_collector_kWh=e_u, E_loss_kWh=e_l, E_draw_kWh=e_d, E_curtailed_kWh=e_c,
                         dE_stored_kWh=dU, E_residual_kWh=e_u - e_d - e_l - dU,
                         T_out_morning_C=ev.loc[d, 7] if 7 in ev.columns else float("nan"),
                         T_out_evening_C=ev.loc[d, 19] if 19 in ev.columns else float("nan"),
                         draw_kg=g.draw_kg.sum(), T_mains_C=g.T_mains_C.iloc[0]))
        T_prev = T_end
    return pd.DataFrame(rows)
