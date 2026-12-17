# L8 CFD cross-check around the new Assam optimum (OpenFOAM and ANSYS Fluent)

Plan rev14 section 6 and the L8 row of the roadmap; for Assam added at the user's request (R19 names Fluent for Tamil Nadu only). Both codes
are a **consistency cross-check, never validation** (R17): no code reproduces a named experiment and no mesh-independence study was done.
Every kWh number of Objective 2 comes from the node model. The ANSYS part follows the Tamil Nadu reference
(`Objective---2/objective2-tamilnadu/ansys`, read-only): same scripts, settings and proxy rule, with Assam inputs.

## Inputs
- Designs: the L7 frozen optima (n-Tricosane, 40 %, single-layer, R_in 29.9-30.8 mm); the capsule studies use one mesh at the median
  optimum (inner 30.67 mm, outer 31.47 mm); the criteria study is around the regime-1 optimum (largest population).
- PCM properties: the node-model values from `data/objective1/pcm_database_assam.csv` (`cfd_ansys/cases/l8_*.json`,
  `cfd_openfoam/configs/assam_l8.yaml`). Liquid viscosity 3.5e-3 Pa s and expansion 1e-3 1/K are not in the database: ASSUMED typical
  paraffin values (as in every state).

## A. Node model (`scripts/l8_prepare.py`, `results/l8_node_capsule.csv`)
One capsule, solid at 30 C, in 70 C water, design through-velocity, the kernel's own closure. Liquid fraction at 10 / 30 / 60 min:
design-flow film (h about 138 W/m2K) 0.10-0.12 / 0.58-0.69 / 1.00 (full melt in about 50-60 min) for every design;
conduction-only film (Nu = 2, h about 20 W/m2K) 0.00 / 0.11-0.20 / 0.39-0.51.

## B. OpenFOAM v2312 (WSL), axisymmetric 5 deg wedge, natural convection on (`cfd_openfoam/cases_l8/`, `results/l8_openfoam_summary.csv`)
`buoyantPimpleFoam` + `solidificationMeltingSource`, 1,600 cells, 0.8 mm aluminium wall; water side = convective with the node-model film
h at 70 C (plus a Nu = 2 film and an ideal 70 C wall bound for regime 1). Runs were stopped once fully melted (end time 3,600-4,200 s).

| case | f 10 min | f 30 min | f 60 min | full melt |
|---|---|---|---|---|
| node-model film, all 4 regime optima + OM46 / OM49 at the median radius | 0.38-0.41 | 0.98-1.00 | 1.00 | 28.5-31 min |
| Nu = 2 film, regime 1 | 0.04 | 0.26 | 0.60 | > 60 min |
| ideal 70 C wall, regime 1 | 0.95 | 1.00 | 1.00 | 11 min |

With the same water-side film, OpenFOAM (natural convection inside the capsule) melts about twice as fast as the node model; with the
conduction-only film it is 0.60 against the node model's 0.51 at 60 min. All designs and PCMs behave alike (the optima differ by < 1 mm).

## C. ANSYS Fluent 2026 R1 Student - Tamil Nadu v7 / v8 capsule studies (`ansys/run_assam_v7_v8.sh`, `ansys/runs/v7_v8_summary.csv`)
TN settings: 2-D half-slice (symmetry plane, buoyancy off), capsule solid at 30 C, water 70 C, 10 K mushy band, Coupled p-v, first-order
upwind, dt 20 s x 1,080 = 6 h, TN unit-cell inlet velocity 1.4386e-3 m/s per kg/s. Mesh zone mapping checked by geometry (the gmsh
numbering of this radius differs from the old Assam mesh: inlet 2_l_7, outlet 2_l_9, wall 2_l_8, axis 2_l_11 / 2_l_10 / 2_l_5).

| run | f 1 h | f 2 h | f 4 h | f 6 h |
|---|---|---|---|---|
| v7 n-Tricosane (chosen PCM), 0.030 kg/s | 0.38 | 0.62 | 0.79 | 0.87 |
| v7 savE OM46 | 0.33 | 0.53 | 0.71 | 0.80 |
| v7 savE OM49 | 0.38 | 0.64 | 0.82 | 0.91 |
| v8 n-Tricosane 0.010 kg/s | 0.32 | 0.54 | 0.73 | 0.88 |
| v8 n-Tricosane 0.050 kg/s | 0.40 | 0.63 | 0.77 | 0.85 |

Higher flow melts faster early, the effect fading by 6 h (the trade-off TN reported). OM46 is slowest (lowest database conductivity,
0.15 W/mK). The Tamil Nadu v7 runs reached 0.60-0.76 at 6 h, so Assam's capsule at 70 C behaves in the same range.

## Reading across A-C (the L8 gate: consistent with the node-model ranking)
The node model's capsule charging lies **between** the two CFD bounds: faster than the 2-D buoyancy-off Fluent slice, slower than the
axisymmetric OpenFOAM case with natural convection, and close to OpenFOAM when both use a conduction-only film. PCM ordering in the node
model (OM49 and n-Tricosane melt faster than OM46 at the same film) is the Fluent ordering. So the node-model closure is neither the
optimistic nor the pessimistic extreme. Limits: no experiment reproduced, no mesh study, 2-D proxies, isothermal melting in OpenFOAM
against a 10 K band in Fluent, ASSUMED viscosity and expansion.

## D. Seven-criteria whole-tank discharge (Tamil Nadu criteria study; `ansys/criteria_*`, portal `ansys/CRITERIA_PORTAL.html`)
Tamil Nadu tooling (`ansys/criteria_common/`): 2-D planar proxy of tank + collector, capsules start melted at 70 C, water 30 C, no sun,
adiabatic, 2 h at dt 60 s; drawn capsules round(N x 34/104) at 0.5 R_in. Node-model numbers: select years 2020-2021, regime 1.
Flow is fixed at 0.030 kg/s in every criterion (R6; TN varied flow).

| criterion | N (drawn) | node g_window kWh/yr | node verdict | Fluent heat to water, 2 h (kJ/m) | Fluent final liquid fraction |
|---|---|---|---|---|---|
| 0 optimal | 330 (108) | 118.6 | selected | 9,113 | 0.53 |
| 1 max-all 40 mm / 40 % staggered | 140 (46) | 109.7 | tied (inside band), loses tie-break on PCM mass | 6,979 | 0.55 |
| 2 min-all 10 mm / 2 % | 380 (124) | 5.8 | inside the band (no better than water) | 1,751 | 0.03 |
| 3 80 capsules | 80 (26) | 35.8 | out at S0 | 2,712 | 0.41 |
| 4 30 capsules | 30 (10) | 15.3 | out at S0 | 1,427 | 0.15 |
| 5 10 % of optimal | 33 (11) | 14.8 | out at S0 | 1,501 | 0.19 |
| 6 50 % of optimal | 165 (54) | 68.0 | out at S0 | 4,869 | 0.49 |

**L8 gate (2026-11-29 22:45, on the 5 completed discharges):** Spearman rank correlation node-model g_window vs Fluent heat to water
= 0.90 (`ansys/criteria_common/l8_gate_ranking.csv`); the top of the ranking is identical (optimal > max-all > 50 % > ...); the one swap
is min-all vs 30 capsules at the bottom (the proxy draws 124 tiny capsules for min-all). With the capsule studies (A-C) the gate is
**passed** and L9 started. Two discharges (80 capsules, 10 %) first failed to launch on the single Student licence (refused connection right after the
previous session) and were re-run with a 45 s pause (`run_all_fluent.py` now retries). **Final, all 7 criteria: Spearman 0.857**;
the four largest designs rank identically (optimal > max-all > 50 % > 80 capsules); the three smallest (min-all, 10 %, 30 capsules,
node gains 5.8-15.3 kWh/yr, all inside or near the noise band) are reordered by the 2-D proxy. Gate passed.
