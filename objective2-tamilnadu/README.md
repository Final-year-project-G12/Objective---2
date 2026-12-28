# Objective 2 — PCM capsule and tank design (Tamil Nadu)

Finds, for each of the three Tamil Nadu climate regimes, the PCM, capsule size, capsule count and layout for a solar water heater tank,
using only Objective 1's shortlisted PCMs. Plant: 100 L tank, 2.0 m² collector, 175 L/day of 45 °C water, flow 0.030 kg/s.

## Start here

| You want | Open |
|---|---|
| **The final designs and results** | [final_output/OBJ2_FINAL_OUTPUT.md](final_output/OBJ2_FINAL_OUTPUT.md) |
| The Word reports | [final_output/reports/](final_output/reports/) |
| Full results in detail | [docs/RESULTS_COMMON_PLANT.md](docs/RESULTS_COMMON_PLANT.md) |
| How each input leads to the design | [docs/OBJ2_DATA_FLOW_INPUT_TO_OUTPUT.md](docs/OBJ2_DATA_FLOW_INPUT_TO_OUTPUT.md) |
| What changed from the plan | [docs/PLAN_DEVIATIONS.md](docs/PLAN_DEVIATIONS.md) |
| How to run things | [docs/HOW_TO_RUN.md](docs/HOW_TO_RUN.md) |
| Viva questions | [docs/viva.md](docs/viva.md) |
| The plan documents | [docs/plan/](docs/plan/) |

## Layout

```
final_output/    the result table and the Word reports
matlab/          m1_main.m, and outputs/regime0, regime1, regime2 (data, figures, animations)
ansys/           regime0, regime1, regime2: the seven what-if designs in Fluent
                 criteria_common/: shared scripts and the regime 0 summary; figures/, videos/
results/         pipeline outputs (c2 ... c16 CSVs); common100L_<hash>/ holds the sealed test and the Objective 3 contract
scripts/         pipeline stages c1 ... c26, run_o2_pipeline.py, run_post_o2.py, tn*.py (weather preparation)
src/             simulator, design space, optimiser (Objective 3 imports this)
configs/         plant, design space and the frozen selection funnel (sealed: do not edit)
data/            weather, demand profile, Objective 1 inputs
tests/           automated tests
tools/           Word report builders
objective3/      hand-off files for Objective 3
docs/            documentation
archive/         one older contract file that the Objective 3 contract builder still reads
```

## Do not

* Run `scripts/c17_l9_test_and_contract.py` again: the one-shot test on 2006–2010 is spent.
* Edit the files in `configs/`: they are hash-sealed with that test.

Simulator results only: no experiment, no hardware, and Fluent is a shape and time cross-check, not a validation.
Older versions of this folder (old plant, 2.5 m², 300 L/day) are in the git history.
