# Objective 2 plots guide (`results/plots/`, regenerate with `python scripts/o2_plots.py`)
| File | Shows |
|---|---|
| 01_doe_coverage.png | DOE design space per arrangement; rejected cases (grey x) vs simulated |
| 02_doe_gain_by_arrangement_and_loading.png | DOE paired gain by arrangement; gain vs PCM loading |
| 03_surrogate_error_by_group.png | hold-out RMSE by regime / PCM / arrangement |
| 04_search_confirmation.png | surrogate vs simulator on retained candidates; explore-year vs select-year gain |
| 05_arrangement_comparison.png | best confirmed gain per arrangement for each O1 PCM (spread is within weather noise) |
| 06_robustness_gain_distribution.png | gain over plain tank across 120 simulator scenarios per design |
| 07_robustness_probabilities.png | P(gain>0), P(safety violation), shield activity |
| 08_held_out_vs_select.png | select-year vs one-shot held-out (2011-2015) gain |
| 09_consolidated_table.png | one row per regime: selected design and robustness |
Phase 6 extras: `results/phase6/parity_and_residuals.png`, `feature_importance.png`.
