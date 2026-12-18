# Deferred scoring fixes

Status: recorded for later; neither fix is implemented.

Both problems reproduced across all 15 Ubuntu environments: Python 3.10–3.14 with pip, uv, and Conda+pip.

## Hypnograms saved into `None/`

**Problem:** With graph and hypnodensity disabled, file scoring still produces a hypnogram but saves it into a relative `None/` directory. Output-directory selection treats the unset hypnogram flag as false before file scoring defaults it to true, then converts `None` into the string `"None"`.

**Suggested fix:** Resolve the effective hypnogram flag before choosing the output directory in `NIDRA/utils.py`. Use the selected output directory or the existing input-directory default, and only stringify actual paths. Preserve array inputs' default of no saved output.

**Verification:** Check output paths with graph and hypnodensity disabled, including an explicit output directory and the default location; confirm no `None/` directory appears.

## Statistics checkbox produces no file

**Problem:** The GUI sends `gen_stats`, but `/start-scoring` ignores it. The existing `compute_sleep_stats()` helper is never connected to scoring or file output.

**Suggested fix:** Forward `gen_stats` from `NIDRA/nidra_gui/app.py` to the batch scorer. After each recording is scored, convert its predicted stages to a list for `compute_sleep_stats()` and save `<recording>_sleep_stats.csv` in the resolved output directory. Include statistics when deciding whether an output directory is needed. Statistics should work independently of graphs and hypnodensity, using the existing predictions.

**Verification:** Compare statistics with a hand-calculated stage sequence; check one file per recording, correct output paths, and no statistics file when unchecked. Rerun the unattended Ubuntu compatibility matrix after implementing both fixes.
