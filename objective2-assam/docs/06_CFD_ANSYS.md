# ANSYS Fluent capsule-melt cross-check (Assam, savE OM46)
Run 2026-11-15/16. Files: `cfd_ansys/` (gmsh meshes `cases/`, `pyfluent_capsule_melt.py`, `run_all_cfd.sh`, `runs/`), `scripts/cfd_plots.py`, `results/cfd/cfd_vs_lumped.csv`, figure `results/plots/fig70_cfd_vs_lumped_melt.png`. ANSYS Fluent 2026 R1 Student (v261) via PyFluent 0.44; one session at a time (licence).

## Setup
- **Geometry.** 2-D planar half-slice of one capsule in a water channel, capsule radius = d/2 of the selected design (R0 23.04 mm, R1 22.77 mm, R2 21.06 mm), outer radius 1.7 R, length 8 R, ~2 700 cells. Planar (cylinder), not axisymmetric sphere.
- **PCM.** savE OM46 from the Objective 1 database: solidus 46 C, 5 K mushy band (liquidus 51 C), L = 177 kJ/kg, Cp 2.6 kJ/kgK, k 0.35 W/mK, rho 898.5 kg/m3. Enthalpy-porosity melting; buoyancy OFF (symmetry-plane geometry, as in the other states' runs).
- **Duty.** Capsule starts at 30 C solid; water at 55 C enters at 3.3e-4 m/s (superficial velocity of the nominal flow through the tank); 1 h simulated, dt 2 s, 1 800 steps. The 55 C duty is above the 51 C 90th percentile of water temperature while melting in the lumped simulation, chosen so the melt front moves enough to measure with the narrow band.
- **Compared with.** The Objective 2 lumped capsule model run in isolation with the same duty (water fixed at 55 C, same Ts/Tl, same properties, Wakao-Kaguei packed-bed h at the same velocity).

## Results (60 min)
| Regime | d (mm) | CFD liquid fraction at 60 min | CFD t10 (min) | Lumped t50 / t90 (min) |
|---|---|---|---|---|
| 0 | 46.1 | 0.27 | 15 | 27.8 / 44.1 |
| 1 | 45.5 | 0.28 | 15 | 27.1 / 43.1 |
| 2 | 42.1 | 0.30 | 15 | 23.3 / 37.1 |

## Interpretation (kept honest)
1. **The lumped capsule model charges much faster than the CFD.** After 1 h the CFD capsule is 27-30 % melted; the lumped model has melted 90 % by 37-44 min. The CFD melt rate falls with time (a growing thermal boundary layer in the almost stagnant water), which a steady-h lumped model cannot reproduce.
2. **Limits of the comparison.** The CFD is 2-D planar with buoyancy off and a very low free-stream velocity; the lumped model assumes a packed-bed interstitial flow and a spherical capsule. Natural convection in the melt would speed the CFD melt. So the CFD gives a conduction-limited lower bound on melt rate, not a prediction of the tank. **Velocity sensitivity (regime 0, 10x inlet velocity, `runs/r0_OM46_v10x`): the liquid fraction at 60 min is 0.27, identical to the base case (0.27).** So the slow melt is limited by conduction inside the PCM (k 0.35 W/mK), not by the water-side flow, and the lumped model's faster charging comes from its PCM-side resistance (r/(5k) with a x2 liquid-convection enhancement) rather than from its water-side h.
3. **Consequence for Objectives 2 and 3.** If the real capsule charges slower than the lumped model, the PCM's benefit in the tank (about 2.4 % useful energy) may be overestimated, because the PCM would not be fully charged by the same solar window. The Objective 2/3 results should be read with that caveat; applying a CFD closure to the lumped UA (`src/simulation/cfd_closure.py` hook) is the next step and was not done.
4. A first CFD attempt (dt 5 s, 2 K mushy band, 51 C water) diverged at 240 s and was discarded (`cfd_ansys/runs/failed_dt5/`); the reported runs use dt 2 s and a 5 K band.
