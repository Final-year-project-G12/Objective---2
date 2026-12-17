# ANSYS Fluent cross-check for Assam (L8) - consistency check, not validation

**Decision.** Plan rule R19 limits Fluent to Tamil Nadu; for Assam it was added at the user's request (2026-11-20) and run after the O2 funnel froze. It never chose a design and is not validation (rule R17: node-model verification, CFD cross-check and the statistical test are kept separate).

**Setup (all in `cfd_ansys/`).** Mesh per regime from `build_capsule_mesh.py` at the chosen capsule outer radius (R_in + 0.8 mm wall): 23.18 / 25.47 / 25.20 mm (regimes 0 / 1 / 2). 2-D half-slice with a symmetry plane, buoyancy off, savE® OM46 (`cases/pcm_savE_OM46.json`, solidus 46 C, 5 K mushy band), capsule solid at 30 C, water at 55 C, inlet velocity 2.43e-4 m/s (0.030 kg/s over the 0.125 m2 cross-section of the 100 L tank), dt 2 s x 1800 steps = 1 h. Driver: `run_new_cfd.sh` (regime 1 re-run with `run_a1.sh` after a failed Fluent launch on the single Student licence). ANSYS Student v261, double precision, 1 core for the import and 2 for the solve.

**Comparison** (`scripts/g26_fluent_compare.py` -> `results/g26_fluent_crosscheck.csv`): the same single-capsule scenario in the node-model closure (Wakao-Kaguei film + wall + r/(5 k) PCM conduction, enthalpy method).

| regime | 10 min (node / Fluent) | 30 min | 60 min |
|---|---|---|---|
| 0 | 0.07 / 0.06 | 0.56 / 0.17 | 1.00 / 0.27 |
| 1 | 0.04 / 0.05 | 0.43 / 0.15 | 1.00 / 0.24 |
| 2 | 0.04 / 0.05 | 0.44 / 0.15 | 1.00 / 0.24 |

(liquid fraction). With the node model's film set to pure conduction (Nu = 2) it gives 0.00 / 0.14 / 0.40 (regime 0) - much closer to Fluent.

**Conclusion, stated plainly.** Fluent and the node model agree at the start but not over the hour. The node model charges the capsule much faster. Most of that gap is the node-closure convective film; the rest is the 2-D cylinder-for-sphere geometry and buoyancy off in the Fluent case (a real tank has through-flow and natural convection that this proxy lacks, so Fluent here is a slow bound, not the truth). So: the cross-check does **not** show quantitative agreement, and it suggests the node-model PCM gains may be somewhat optimistic. It does not overturn the result: the capsule still melts and freezes cyclically in Fluent, the ranking logic (more PCM, OM46 near the target) is unaffected, and the gain is positive in every node-model test year. A quantitative statement would need a 3-D or axisymmetric run with natural convection and the actual tank through-flow, which is not done.

Open follow-up (not run): re-run the frozen designs with the node model's film coefficient scaled down to see how much of the 2.3 % annual gain survives.

## Follow-up: film-coefficient sensitivity (node model)

Because Fluent suggested the node model's capsule film coefficient is high, the frozen designs were re-run on the 2020-2021 select years with the film coefficient multiplied by 0.5 / 0.25 / 0.1 (`scripts/g27_film_sensitivity.py`, `results/g27_film_sensitivity.csv`, table in `docs/02_RESULTS_O2_ASSAM.md` section 10.1). Halving or quartering it leaves the gains unchanged or slightly higher; at one tenth they fall by about 12-25 % but stay positive. The PCM benefit is therefore not an artefact of an over-fast film.

## Whole-tank discharge pictures (added 2026-11-22)
Fluent 2026 R1 Student, 2-D planar proxy of the whole tank for the chosen design of each regime (2 h discharge, dt 60 s, 360x640 mesh, capsules drawn = round(N*34/104) at 0.5*R_in, initial capsules 70 C melted, water 30 C, adiabatic walls).
Outputs: `cfd_ansys/whole_tank/figures/composite_a{0,1,2}_{start,mid,end}.png` (temperature + liquid fraction), `timeseries_all_regimes.png`, per-regime CSV `a{r}_discharge_timeseries.csv`.
Results (water 30 C after 2 h / capsule liquid fraction): r0 42.75 C / 0.524; r1 42.58 C / 0.540; r2 42.62 C / 0.548.
Caveat: 2-D proxy, consistency cross-check only, never validation (rule R17); kWh figures come from the node model, not from these runs.

## Whole-tank discharge videos (added 2026-11-23)
Same Fluent set-up as above, re-run with a frame every 2 simulated minutes (tag `vid`, 60 frames per regime, real Fluent exports, no interpolation). Built by `scripts/g29_whole_tank_videos.py` into `cfd_ansys/whole_tank/videos/`: `assam_regime{0,1,2}_discharge.mp4` (temperature | liquid fraction) and `COMPARE_temperature_assam_regimes.mp4` / `COMPARE_liquid_fraction_assam_regimes.mp4` (three regimes side by side), in the style of the Tamil Nadu portal videos. 2-D proxy, consistency cross-check, not validation.

## OpenFOAM single-capsule cross-check (added 2026-11-23, corrected the same day)
Correction: the Fluent and node-model capsule cross-check above used **55 C water** (`CFD_T_WATER_K=328.15`) and a 5 K mushy band, not 70 C water as an earlier version of this note said.
OpenFOAM v2312 (ESI) in WSL2, `buoyantPimpleFoam` + `solidificationMeltingSource`, axisymmetric 5-degree wedge of the PCM sphere (inner radius of the chosen design 22.4 / 24.7 / 24.4 mm), 1600 cells, natural convection ON (Boussinesq), savE OM46 (k 0.35, L 177 kJ/kg, mu 3.5e-3), 0.8 mm aluminium layer, capsule starts solid at 30 C. Template: Rajasthan's `make_capsule_case.py` (copied to `cfd_openfoam/scripts/`, original untouched). Files: `cfd_openfoam/` (configs, cases, `results/of_compare.csv`, `of_melt_curves.png`), `scripts/g30_openfoam_compare.py`.
Three OpenFOAM cases per regime: (a) ideal wall held at 70 C (upper bound on melting speed; isothermal melt at 47 C); (b) 55 C water with the node model's film coefficient at the design flow (h = 161 / 153 / 154 W/m2K; Wakao-Kaguei, Nu = 2 + 1.1 Re^0.6 Pr^(1/3)); (c) 55 C water with a conduction-only film (Nu = 2; h = 27 / 25 / 25 W/m2K). (b) and (c) melt isothermally at 48.5 C (middle of the Fluent 46-51 C band).
Liquid fraction at 10 / 30 / 60 min, regime 0 (regimes 1 and 2 are close):
| | ideal 70 C wall | OpenFOAM, node film | node model | OpenFOAM, Nu = 2 film | node model, Nu = 2 | Fluent |
|---|---|---|---|---|---|---|
| 10 min | 1.00 | 0.19 | 0.07 | 0.00 | 0.00 | 0.06 |
| 30 min | 1.00 | 0.64 | 0.56 | 0.10 | 0.14 | 0.17 |
| 60 min | 1.00 | 1.00 | 1.00 | 0.33 | 0.40 | 0.27 |
Reading: with the same film coefficient OpenFOAM and the node model agree on melting time (regimes 1 and 2: 0.55 vs 0.43-0.44 at 30 min, 0.99 vs 1.00 at 60 min) and OpenFOAM with the Nu = 2 film lands next to Fluent (0.33 vs 0.27 at 60 min). So the capsule-interior closure in the node model is consistent with a CFD solution that includes natural convection; the earlier node-model-versus-Fluent gap comes from the water-side film coefficient (about 160 W/m2K in the node model against an effective conduction-only film in Fluent). The ideal-wall case melts a capsule in about 6 min (t50 150 s). Limits: no mesh-independence study (Rajasthan's own OpenFOAM check was not grid-independent), isothermal melting in OpenFOAM against a 5 K band in Fluent, 2-D wedge against 2-D slice, no experiment reproduced. Consistency cross-check, not validation (rule R17).
