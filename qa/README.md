# Installed-artifact checks

NIDRA builds its wheel and Windows extractor once per push, preview or release
run, then calls the commit-pinned public reusable QA workflow to execute them on the
platforms in `platforms.json`. The boundaries were checked against the official
[runner image list](https://github.com/actions/runner-images) on 5 December 2026:
Ubuntu 22.04/26.04, macOS 15 Intel/26 Apple Silicon, Windows Server 2022/2025,
and Windows 11 ARM64 using x64 emulation. Refresh this list when images retire.

`run_suite.py` drives the real browser GUI through Playwright. It verifies the
installed version, starts the actual `nidra` console entry point, selects input,
output, model and channels through the interface, and clicks Run. The frozen-app
path executes the actual Windows self-extractor and resulting executable with
Python removed from that process's PATH. It does not substitute `7z x` for running
the extractor. Native installer-prompt clicking and native file-picker tests need
an interactive desktop runner and are not included in this hosted suite.

A case passes only after checking generated stage/probability CSVs, plot contents,
the success log and numerical reference comparisons. Merely returning to idle is
not enough. Screenshots are saved after validation, and failures get screenshots
and logs too. External browser requests are blocked, including while testing Help.

The generated `latest/index.html` is the single report, with images beneath
`latest/screenshots/`, peer checks under `latest/peers/`, and retained CSV/log
evidence under `latest/evidence/`. Peer results are also included directly in the
root README. Missing evidence or peer mismatches fail the workflow after its
diagnostic report has been uploaded. Markdown, HTML, screenshots and retained
evidence are committed to the caller repository: NIDRA `qa-results` for normal
runs, or this repository's `results` for a standalone manual run. Failed runs
publish diagnostics too. No report is sent to the product website, TestPyPI or
production PyPI.

## Recordings and references

`assets.json` pins all URLs, model revisions and SHA-256 checksums. Test recordings:

- Sleep-EDF Expanded 1.0.0, `ST7011J0-PSG.edf` and its `ST7011JP-Hypnogram.edf`
  expert annotations: [PhysioNet source](https://physionet.org/content/sleep-edfx/1.0.0/).
  Cite Kemp et al. (2000), *Analysis of a sleep-dependent neuronal feedback loop:
  the slow-wave microcontinuity of the EEG*, and the PhysioNet citation on that
  dataset page. Stages 3/4 are merged into N3; movement/unscored epochs are excluded.
- The existing left/right forehead demonstration EDFs from
  [`pzerr/NIDRA_models`](https://huggingface.co/pzerr/NIDRA_models). They have no
  accompanying human labels. The 50/100/101-epoch cases are deterministic EDF
  derivatives, generated once and shared across the matrix.

`baselines/` freezes predictions from the checksum-pinned published **NIDRA
0.2.3** wheel. These are regression references, not independent author outputs or
human ground truth. Only the 50-epoch baseline applies the empty-batch inference
fix to the old scorer; all preprocessing/postprocessing stays from that release.
`provenance.json` records that exception and all output/input hashes.

The checks require equal output shapes, finite normalized probabilities, correct
NIDRA stage codes, maximum absolute probability error ≤0.002, and stage agreement
≥99.5%. Changed stages are allowed only where the reference's two largest
probabilities differ by ≤0.004. Every disagreement is counted. Human accuracy and
κ must stay within 0.01 and 0.02 of the frozen case respectively. These thresholds
are engineering regression gates on one night, not population performance claims;
training-set overlap has not been excluded. Detailed results also report macro-F1
and the confusion matrix.

CI never regenerates references. After independently reviewing an intended model
or scoring change, a maintainer can explicitly run
`python qa/make_baselines.py --cache .qa/cache` and review/commit the new provenance.

## Run locally

Use a fresh virtual environment. Install the actual built wheel with its declared
dependencies and the test requirements, then install Playwright's browser:

```bash
python -m pip install build
python -m build
python -m pip install -r qa/requirements.txt dist/nidra-0.2.4-py3-none-any.whl
python -m playwright install --with-deps chromium
python qa/prepare_assets.py --cache .qa/cache
python qa/run_suite.py --id local --name "Local machine" --cache .qa/cache --output .qa/results/local/package --version 0.2.4
python qa/render_report.py --inputs .qa/results --output .qa/site
```

Replace the version with the one in the wheel. The default report expects all
CI platforms and marks absent ones as not run; a local-only report can pass a
custom platform list to the renderer's `build` function. On Windows, also invoke
the suite with `--installer PATH/TO/NIDRA_installer.exe` and a separate output
directory. `NIDRA_NO_BROWSER=1` suppresses the launcher's automatic browser opening;
`NIDRA_PORT` selects the local test port. Neither changes scoring behavior.

## Compare saved screenshots locally

`compare_screenshots.py` reads a downloaded report without changing its images:

```bash
python qa/compare_screenshots.py \
  --input PATH/TO/REPORT/latest/screenshots \
  --results PATH/TO/REPORT/latest/results.json \
  --output .qa/screenshot-comparison/report
```

Open the generated `index.html` for the summary, all platform/build matrices,
between-case matrices and highlighted difference images. `summary.md` is a short
text version; `comparisons.json` contains every pair, image dimensions and hashes.
Keep the downloaded image directory alongside the report: its image links are
relative, and the script preserves the originals.

Matching filenames are compared across all platforms/builds. Different test cases
are also compared within each platform/build, with GUI and plot images kept
separate. Between-case equality is not a pass condition: the models and recording
lengths differ intentionally. Missing images declared in `results.json` are listed.

Pixel identity means the same dimensions and exactly equal decoded RGBA pixels,
including alpha. PNG metadata and compression do not affect that check. No
cropping, tolerance, normalization or resizing is applied. For unequal sizes,
percent changed uses the union of image footprints aligned at the top left;
channel errors use only their overlap. Magenta marks differing pixels and orange
marks unequal extents. Browser display scales the previews, not the comparison.

Cross-platform fonts, rasterization, temporary paths, logs and timings can differ
even when stages match. The script reports observations and does not change the
cloud workflow or impose a screenshot pass/fail threshold.

## Compare OS peers by console, presence and actual scoring output

`compare_peers.py` implements the coarse cross-platform trial. It compares every
matching case with every other OS/build, with no approved screenshot or majority
reference. All downloaded input files remain unchanged:

```bash
python qa/compare_peers.py \
  --artifacts PATH/TO/EXTRACTED/qa-results \
  --screenshots PATH/TO/REPORT/latest/screenshots \
  --output .qa/peer-comparison/report
```

The artifact directory contains `<platform>/<package-or-installer>/results.json`,
scoring logs and, with the updated capture harness, `outputs/<case>/*.csv` and
`<case>-console.txt`. The report has a compact table and all pairwise details.

- Console logs must agree in message order, channels, recording filenames and
  counts. Paths retain their final filename/directory; durations become `<TIME>`;
  separators and blank lines are discarded. The explicit `NumExpr defaulting to
  N threads.` line is ignored and recorded. Unknown messages, warnings, failures
  and errors are retained. Expected success/channel messages are required even
  if all peers have the same incomplete log.
- The GUI's input/model/options areas, enabled Run button and dark console with
  visible text are checked using broad region statistics. Corresponding region
  mean-channel values may differ by 0.12 and brightness standard deviations by
  0.15 on a 0–1 scale. This checks coarse presence, not every label or pixel.
- Figures need visible content in all four existing plot bands; their region
  averages are compared with the same generous limits. No traces are matched.
- The captured DOM console text must agree with the corresponding backend log,
  and then with other peers after the same normalization.
- Raw CSVs require canonical probability columns and epoch indices, finite
  normalized probabilities, stage/argmax consistency, equal epoch counts and
  exactly equal stage labels between peers. Every probability cell must differ
  by at most 0.00002 (0.002 percentage points), configurable with
  `--probability-atol`. This initial tolerance exceeds the conservative pairwise
  bound from the first run's saved reference errors; direct cloud CSV calibration
  still needs a new run because that run discarded its raw CSVs.

The first historical run lacks CSV/DOM captures. Any unavailable comparisons are
shown grey, never passed. The updated `run_suite.py` retains both CSVs and console
text before deleting temporary folders, including evidence from failed cases.
Its capture was exercised locally through the installed wheel and real GUI.

`validate_peer_checks.py` runs positive controls and deliberately damages copies of
real Linux/Windows screenshots and logs. It also corrupts retained local numeric
output. Erased controls/console, missing panels/messages, changed channels/counts,
stage/probability changes, NaNs and truncation must be rejected; harmless original
OS differences and tiny probability roundoff must pass. If both peers are equally
blank/incomplete, presence and required-log-message checks must still reject them.
The script writes its inputs/results beneath the requested local output folder.

```bash
python qa/validate_peer_checks.py \
  --artifacts PATH/TO/EXTRACTED/qa-results \
  --screenshots PATH/TO/REPORT/latest/screenshots \
  --numeric-output PATH/TO/LOCAL/outputs/psg \
  --output .qa/peer-comparison/fault-validation
```

The trial uses NumPy, Pillow and the Python standard library. No ML model, GPU or
paid API is involved. The same comparison now runs automatically in the cloud report job. Historical
local trials remain local unless explicitly published.


## Automatic triggers and publishing

NIDRA's `preview.yml` runs for branch pushes (excluding `qa-results`) and manual
preview requests; `build.yml` runs for version tags. Both reuse this repository's
`qa.yml` at an immutable commit and pass the same commit as `qa_ref` for checking
out the test code. The built wheel/installer artifacts stay in the caller's run.
No polling or cross-repository write token is involved.

The called workflow publishes the report with the caller's `GITHUB_TOKEN` and
`contents: write` permission. Before publication it saves the destination branch
state (or absence), full previous files and exact update payload/patch in the
`report-publication-audit` artifact and shows the update in the job summary.
No force push is used. Release jobs depend on the complete QA workflow passing.
A separate manual standalone workflow can build/test an exact public source ref
and publish results here. Pushing QA infrastructure alone does not run the matrix.
