# Installed-artifact checks

Every preview builds the wheel and Windows extractor, then executes them on the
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
`latest/screenshots/`. A Markdown copy with linked images is committed to the private `results` branch,
including previews with failing tests. The HTML version stays a private Actions artifact. No staging report is sent to the product
website, TestPyPI or production PyPI.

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
