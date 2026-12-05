# How to run

All commands from the Objective 2 root folder. The results already exist; run these only to reproduce or redraw.

## Check that everything is consistent

```powershell
python -m pytest -q tests
python scripts/c24_check_o3_environment_contract.py
```

## Documents and reports

```powershell
python scripts/c25_final_output_table.py     # final_output/OBJ2_FINAL_OUTPUT.md
python scripts/c21_build_docs.py             # results document and common-plant Word report
cd tools; node build_ansys_guide.js          # ANSYS guide (also build_climate_note.js, build_simulator_note.js)
```

## MATLAB (one folder per regime)

```powershell
python scripts/c20_m1_export.py --regime 1                                        # write the data
$env:M1_DIR="matlab/outputs/regime1"; matlab -batch "run('matlab/m1_main.m')"      # figures and animations
```

## ANSYS Fluent

Close every Fluent window first (the Student licence allows one session). See `ansys/HOW_TO_RUN_ANSYS.md` and `ansys/RUN_LIVE_COMMANDS.md`.

```powershell
python ansys/criteria_common/run_all_fluent.py   # regime 0, seven designs
python scripts/c26_fluent_regimes.py 1 2         # regimes 1 and 2 (resumable)
```

## The optimisation pipeline

`scripts/run_o2_pipeline.py` (stages are skipped when their outputs exist), then `scripts/run_post_o2.py`.
Never run `c17_l9_test_and_contract.py` again and never edit `configs/`: the one-shot test is spent.
