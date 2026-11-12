"""Energy accounting for the single-node tank.

Over any run:  E_collector - E_load - E_loss = M*cp*(T_end - T_start)   (first law, exact for the implicit scheme)
and            E_avail = E_collector + E_curtailed                       (curtailment bookkeeping)
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class EnergyLedger:
    E_collector_J: float = 0.0
    E_avail_J: float = 0.0
    E_curtailed_J: float = 0.0
    E_load_J: float = 0.0
    E_loss_J: float = 0.0
    max_step_residual_W: float = 0.0
    n_steps: int = 0
    E_pcm_J: float = 0.0              # SIGNED heat into the PCM (>0 charging, <0 discharging); 0 for water-only runs

    def add_step(self, r, dt_s: float) -> None:
        self.E_collector_J += r.Q_u_W * dt_s
        self.E_avail_J += r.Q_avail_W * dt_s
        self.E_curtailed_J += r.Q_curtailed_W * dt_s
        self.E_load_J += r.Q_load_W * dt_s
        self.E_loss_J += r.Q_loss_W * dt_s
        self.E_pcm_J += getattr(r, "Q_pcm_W", 0.0) * dt_s
        self.max_step_residual_W = max(self.max_step_residual_W, abs(r.residual_W))
        self.n_steps += 1

    def closure(self, capacity_J_K: float, T_start_C: float, T_end_C: float, dH_pcm_J: float | None = None) -> dict:
        """First-law closure. `dH_pcm_J` is the PCM enthalpy change taken from the PCM NODE (end minus start enthalpy), i.e.
        independent of the ledger's own PCM exchange sum; None (default) = water-only run, results unchanged."""
        dU = capacity_J_K * (T_end_C - T_start_C)
        dH = 0.0 if dH_pcm_J is None else dH_pcm_J
        resid = self.E_collector_J - self.E_load_J - self.E_loss_J - dU - dH
        scale = max(abs(self.E_collector_J), abs(self.E_load_J) + abs(self.E_loss_J), 1.0)
        if dH_pcm_J is not None:
            scale = max(scale, abs(self.E_pcm_J), abs(dH_pcm_J))
        avail_gap = self.E_avail_J - self.E_collector_J - self.E_curtailed_J
        out = dict(residual_J=resid, residual_rel=abs(resid) / scale, delta_stored_J=dU,
                    avail_identity_gap_J=avail_gap, max_step_residual_W=self.max_step_residual_W,
                    E_collector_kWh=self.E_collector_J / 3.6e6, E_curtailed_kWh=self.E_curtailed_J / 3.6e6,
                    E_load_kWh=self.E_load_J / 3.6e6, E_loss_kWh=self.E_loss_J / 3.6e6)
        if dH_pcm_J is not None:
            out.update(delta_pcm_J=dH_pcm_J, E_pcm_J=self.E_pcm_J, pcm_ledger_gap_J=self.E_pcm_J - dH_pcm_J,
                       E_pcm_kWh=self.E_pcm_J / 3.6e6)
        return out
