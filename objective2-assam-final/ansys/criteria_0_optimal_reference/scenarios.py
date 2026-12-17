"""
ansys/criteria_common/scenarios.py  (Assam, ported from objective2-tamilnadu/ansys/criteria_common/scenarios.py)
==================================
The seven "what-if" design criteria of plan section 6 (optimal, max-all, min-all, 80 capsules, 30 capsules, 10 % and 50 % of
optimal) for the whole-tank discharge study around the NEW Assam optimum: regime 1 (largest population), n-Tricosane (C23),
100 L tank, 2.0 m2 collector, 150 L/day. The optimum is read from results/g10_selection_r1.json (never typed by hand).
Flow is FIXED at 0.030 kg/s in every criterion (plan R6: not a design variable), so max-all / min-all change radius, fraction
and arrangement only (Tamil Nadu also varied flow; that is not allowed on the common plant).

THE 2-D PROXY RULE (plan section 6, carried over from Tamil Nadu): drawn capsules = round(N_3D * 34 / 104), drawn inner R = 0.5 R_in.
Energy numbers come from the node model; the Fluent picture is for the shape and time behaviour of the discharge, not for kWh.
"""
import math

import json
from pathlib import Path

V_TANK_M3 = 0.100
WALL_M = 0.0008
_SEL = json.loads((Path(__file__).resolve().parents[2] / "results" / "g10_selection_r1.json").read_text(encoding="utf-8"))["chosen"]
N_OPT_3D = int(_SEL["N"])
N_OPT_2D = 34
R_SCALE_2D = 0.5
PROXY_N_RATIO = 34 / 104            # plan section 6 proxy rule (Tamil Nadu): drawn = round(N_3D * 34 / 104)

PCM = _SEL["pcm"]
REGIME = 1


def v_outer(r_in):
    return 4.0 / 3.0 * math.pi * (r_in + WALL_M) ** 3


def frac_for_count(r_in, n):
    return n * v_outer(r_in) / V_TANK_M3


def drawn_count(n3d):
    return max(1, int(round(n3d * PROXY_N_RATIO)))


# (folder, short title, 3-D design, "what is it") - verdicts come from the node model (run_node_model.py), not from this text
OPT = dict(R_in=float(_SEL["R_in_m"]), fraction=float(_SEL["fraction"]), flow=float(_SEL["flow"]), arrangement=_SEL["arrangement"])
Q = OPT["flow"]

SCENARIOS = [
    dict(key="criteria_0_optimal_reference", title="0. OPTIMAL (reference)", design=dict(OPT),
         rule="The O2 funnel's chosen design for regime 1 (S0/S1/S2, lowest PCM mass): 40 % PCM fraction at the cap.",
         why_not_optimal="It IS the optimum - reference for every other run."),
    dict(key="criteria_1_max_all", title="1. MAX of every parameter",
         design=dict(R_in=0.040, fraction=0.40, flow=Q, arrangement="staggered"),
         rule="Radius and PCM fraction at their upper bounds (40 mm, 40 %), densest packing; flow fixed (R6).",
         why_not_optimal="See the node-model verdict (gain against the band, PCM mass, overheating)."),
    dict(key="criteria_2_min_all", title="2. MIN of every parameter",
         design=dict(R_in=0.010, fraction=0.02, flow=Q, arrangement="single-layer"),
         rule="Radius and PCM fraction at their lower bounds (10 mm, 2 %), loosest packing; flow fixed (R6).",
         why_not_optimal="Almost no PCM: see the node-model verdict."),
    dict(key="criteria_3_80_capsules", title="3. 80 capsules",
         design=dict(R_in=OPT["R_in"], fraction=frac_for_count(OPT["R_in"], 80), flow=Q, arrangement=OPT["arrangement"]),
         rule="80 capsules at the optimal radius and arrangement (plan section 6 list).",
         why_not_optimal="Less PCM than the optimum: see the node-model verdict."),
    dict(key="criteria_4_only_30_capsules", title="4. only 30 capsules",
         design=dict(R_in=OPT["R_in"], fraction=frac_for_count(OPT["R_in"], 30), flow=Q, arrangement=OPT["arrangement"]),
         rule="30 capsules at the optimal radius and arrangement.",
         why_not_optimal="About a tenth of the optimal PCM mass: see the node-model verdict."),
    dict(key="criteria_5_10pct_of_optimal", title="5. 10 % of the optimal PCM",
         design=dict(R_in=OPT["R_in"], fraction=frac_for_count(OPT["R_in"], round(0.10 * N_OPT_3D)), flow=Q, arrangement=OPT["arrangement"]),
         rule="10 % of the optimal capsule count at the optimal radius and arrangement.",
         why_not_optimal="Almost negligible latent store: see the node-model verdict."),
    dict(key="criteria_6_50pct_of_optimal", title="6. 50 % of the optimal PCM",
         design=dict(R_in=OPT["R_in"], fraction=frac_for_count(OPT["R_in"], round(0.50 * N_OPT_3D)), flow=Q, arrangement=OPT["arrangement"]),
         rule="50 % of the optimal capsule count at the optimal radius and arrangement.",
         why_not_optimal="Half the PCM: see the node-model verdict."),
]
