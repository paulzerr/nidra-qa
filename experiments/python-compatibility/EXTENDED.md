# Extended Ubuntu compatibility checks

Branch: `experiment/python-310-315`. Ubuntu 26.04.1 x64 only.

These runs use the retained installed-wheel environments from the first pass.
Python 3.14 uses the diagnostic wheel with Pydantic Core 2.50.5. Application
source, checked-in requirements and CI workflows remain unchanged.

The full matrix covers venv + pip, uv, and Conda + pip, each with Python
3.10–3.14 (15 environments). Conda 3.10 resolved ONNX Runtime 1.29.0,
pip/uv 3.10 use 1.23.2, and the newer environments use 1.32.0.

## Desktop isolation

Each run launches the actual Neutralino/WebKit window on a private Xvfb
display and a private D-Bus session, with Wayland and desktop session access
removed. Tests run at nice level 10 on two CPU cores. Native file dialogs
are operated on that display with xdotool. Help/file-manager requests are
captured by a local xdg-open shim, so those desktop applications never open.
Application data, temporary files, configuration and caches are isolated.
No system packages were installed and no GitHub workflows were run.

The host adds a local command bridge and observation script in memory. All
scoring, native APIs, dialogs, frontend event handlers and launcher logic
come from the installed artifact. Models/demo files are checksum-verified
local copies; first-time network downloads are outside this run's scope.

## Results

| Environment | Scoring references | Other checks passed | Failures |
|---|---|---|---|
| pip-3.10 | 7/7 | 16/18 | output-options-off, statistics-option |
| pip-3.11 | 7/7 | 16/18 | output-options-off, statistics-option |
| pip-3.12 | 7/7 | 16/18 | output-options-off, statistics-option |
| pip-3.13 | 7/7 | 16/18 | output-options-off, statistics-option |
| pip-3.14 | 7/7 | 16/18 | output-options-off, statistics-option |
| uv-3.10 | 7/7 | 16/18 | output-options-off, statistics-option |
| uv-3.11 | 7/7 | 16/18 | output-options-off, statistics-option |
| uv-3.12 | 7/7 | 16/18 | output-options-off, statistics-option |
| uv-3.13 | 7/7 | 16/18 | output-options-off, statistics-option |
| uv-3.14 | 7/7 | 16/18 | output-options-off, statistics-option |
| conda-3.10 | 7/7 | 16/18 | output-options-off, statistics-option |
| conda-3.11 | 7/7 | 16/18 | output-options-off, statistics-option |
| conda-3.12 | 7/7 | 16/18 | output-options-off, statistics-option |
| conda-3.13 | 7/7 | 16/18 | output-options-off, statistics-option |
| conda-3.14 | 7/7 | 16/18 | output-options-off, statistics-option |

Failures are retained as failures; the overall suite is not reported as
passing when a GUI feature fails.

Two existing application defects were reproduced:

- With both graph and hypnodensity off, the hypnogram is saved below a
  relative directory named `None`, rather than the selected output folder.
  `utils.batch_scorer` chooses its output directory before applying the
  default that file inputs should save a hypnogram.
- Selecting “Generate sleep statistics” produces no statistics file.
  The GUI sends `gen_stats`, but the backend does not forward or process it.

Both behaviors are present in the QA source before the Neutralino commit
(verified using Git). No application fix was applied in this testing pass.

## Numerical comparisons

- 735/735 pairwise case comparisons passed.
- Total differing stage epochs across pairs: 0.
- Maximum probability difference between environments: 1e-06.
- Existing peer gate: identical stage labels and probability differences ≤0.00002.
- Frozen NIDRA 0.2.3 references are checked separately using the existing
  shape, finite/normalized probabilities, stage consistency, ≤0.002
  probability error and ≥99.5% stage agreement gates. PSG human-label
  metrics and nonblank generated plots are checked too.

## Functions exercised

- Actual Neutralino startup and native file/folder selection and cancellation.
- Input validation, model switching, default channels and explicit PSG channel selection.
- Seven scoring references: PSG EEG/EOG, PSG EEG-only, ez6, ez6moe,
  and 50/100/101-epoch boundary recordings.
- Demo button through its automatic Run action, text path lists, graph/probability options.
- Statistics checkbox, displayed/backend console agreement, local manual and recent-results target.
- Cancel a two-recording batch, restart scoring, resize, JavaScript errors,
  and actual window close followed by backend/port shutdown.
- Existing forehead-batch and GUI-launcher unit tests, against installed modules.

## Failure details

### output-options-off

Affected environments: pip-3.10, pip-3.11, pip-3.12, pip-3.13, pip-3.14, uv-3.10, uv-3.11, uv-3.12, uv-3.13, uv-3.14, conda-3.10, conda-3.11, conda-3.12, conda-3.13, conda-3.14

Representative diagnostic (every environment retains its full diagnostic in JSON/logs):

```text
document.querySelector("#console").innerText.includes("/home/rainfern/ALL_PROJECTS/2026_NIDRA_qa/.qa/extended-compat/results/pip-3.10/outputs/options-off")
```

### statistics-option

Affected environments: pip-3.10, pip-3.11, pip-3.12, pip-3.13, pip-3.14, uv-3.10, uv-3.11, uv-3.12, uv-3.13, uv-3.14, conda-3.10, conda-3.11, conda-3.12, conda-3.13, conda-3.14

Representative diagnostic (every environment retains its full diagnostic in JSON/logs):

```text
Statistics checkbox produced no statistics file: ['scoring.log', 'console.txt', 'fixtures_forehead-50_hypnogram.csv', 'fixtures_forehead-50_hypnodensity.csv', 'fixtures_forehead-50_graph.png']
```

## Reproduce

The retained environments, verified fixtures, Xvfb/xdotool tools and full
CSV/log/screenshot evidence live under the ignored `.qa` directories.
From this QA checkout, run one environment with a fresh label:

```bash
python experiments/python-compatibility/virtual_display.py \
  --versions 3.14 --label pip-3.14-repeat \
  --cache /home/rainfern/ALL_PROJECTS/2026_NIDRA/.qa/cache
```

`--method conda` selects a retained Conda environment. No display
or desktop application is opened on the user's normal session.

Run the full pip/uv/Conda matrix unattended (completed environments are
reused; every environment is attempted even when earlier checks fail):

```bash
python experiments/python-compatibility/batch.py
```

The matrix writes `.qa/extended-compat/matrix-results.json`, per-environment
logs and this combined report. Missing checks/outputs and runner failures
are recorded explicitly rather than treated as passes.

[Machine-readable results](extended-results.json) retain versions,
per-check outcomes, numerical metrics and isolation evidence.
Example evidence: [native GUI screenshot](../../.qa/extended-compat/results/pip-3.14/psg.png)
and [scoring output](../../.qa/extended-compat/results/pip-3.14/outputs/psg/).
These checks establish observed Ubuntu behavior on these recordings;
they do not guarantee all inputs, hardware, Python patch releases or operating systems.
