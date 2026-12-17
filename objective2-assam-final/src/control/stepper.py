"""
src/control/stepper.py - Objective 3, L10. Hour-by-hour stepper on the O2 multi-node kernel (tank_model_multinode._kernel).

The kernel is called for ONE hour at a time with the node temperatures and node enthalpies of the previous hour as the initial state,
so a controller can choose ENABLE (1) or BYPASS (0) for the collector loop at every hour. Nothing in the physics is re-implemented:
the same numba kernel, the same safety shield inside it, so the always-ENABLE rollout reproduces the O2 annual run (gate G5, tested
in scripts/l10_equivalence.py). Actions: ENABLE / BYPASS only (flow is a frozen design value, rule R6).
"""
from __future__ import annotations
import numpy as np
import src.simulation.tank_model_multinode as tm

ENABLE, BYPASS = 1, 0


class HourStepper:
    """args: the 14 positional kernel inputs of one year (see scripts/m1_export_kernel_inputs.py captures)."""

    def __init__(self, args):
        (_g, self.tamb, self.hod, self.a, self.b, self.circ, self.demand24, self.m_w, self.n_caps,
         self.loss_ua, self.P, T0, h0, _use) = args
        self.T0, self.h0 = np.asarray(T0, float).copy(), np.asarray(h0, float).copy()
        self.n_hours = len(self.tamb)
        self.reset()

    def reset(self, T=None, h=None):
        self.T = (self.T0 if T is None else np.asarray(T, float)).copy()
        self.h = (self.h0 if h is None else np.asarray(h, float)).copy()
        self.i = 0
        self.log = []
        return self.i

    def step(self, action):
        """Advance one hour. Returns the kernel's hourly record (21 values) and the 30-value scalar block for that hour."""
        i = self.i
        sl = slice(i, i + 1)
        circ = self.circ[sl] * (1.0 if action == ENABLE else 0.0)
        hr, nT, nh, sc = tm._kernel(np.zeros(1), self.tamb[sl], self.hod[sl], self.a[sl], self.b[sl], circ, self.demand24,
                                    self.m_w, self.n_caps, self.loss_ua, self.P, self.T, self.h, 1.0)
        self.T, self.h = nT[-1].copy(), nh[-1].copy()
        self.i += 1
        return hr[0], sc

    @property
    def done(self):
        return self.i >= self.n_hours


def build_stepper(regime, year, purpose="explore", pcm=True, anchor="center"):
    """Capture the exact kernel inputs of one frozen-design year (same route as scripts/m1_export_kernel_inputs.py)
    and return (HourStepper, weather DataFrame). Reads results/g10_selection_r{regime}.json (the O2 frozen design)."""
    import json
    from pathlib import Path
    from src.design.space import geometry_bounds, to_design
    from src.simulation.run_case import run_case
    from src.weather import roles
    from src.weather.inventory import CURRENT_MEDOIDS
    ch = json.loads(Path(f"results/g10_selection_r{regime}.json").read_text(encoding="utf-8"))["chosen"]
    w = roles.load_point_year("assam", regime, CURRENT_MEDOIDS[regime], year, purpose=purpose)
    dv = to_design(ch["R_in_m"], ch["fraction"], ch["flow"], ch["arrangement"])
    orig, cap = tm._kernel, {}

    def spy(*a):
        r = orig(*a)
        if len(a[1]) > 1000:
            cap["a"] = a
        return r
    tm._kernel = spy
    try:
        r = run_case("assam", regime, ch["pcm"] if pcm else None, dv, design_bounds=geometry_bounds(), weather=w,
                     tank_model="multinode", n_nodes=10, stack_anchor=anchor, compute_tes_metrics=False)
    finally:
        tm._kernel = orig
    assert r["valid"], r.get("reason")
    return HourStepper(cap["a"]), w


def simulate_block(st, T, h, actions, tamb, hod, a, b, circ):
    """Roll the kernel forward from state (T, h) for len(actions) hours on the GIVEN arrays (forecast or true), without touching st.
    Returns hourly records (n, 21), final T, final h, shield-water seconds, shield-PCM seconds."""
    n = len(actions)
    c = circ[:n] * np.asarray(actions, float)
    hr, nT, nh, sc = tm._kernel(np.zeros(1), tamb[:n], hod[:n], a[:n], b[:n], c, st.demand24, st.m_w, st.n_caps, st.loss_ua,
                                st.P, T, h, 1.0)
    return hr, nT[-1], nh[-1], sc[26], sc[27]
