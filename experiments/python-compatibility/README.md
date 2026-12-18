# Local Python / Neutralino compatibility first pass

Branch: `experiment/python-310-315`, based on the Neutralino implementation in
`nidra_dev`. Target Python minors: 3.10–3.15. Host: Ubuntu 26.04 x64.

This experiment leaves the application source, package requirements and GitHub
Actions workflows unchanged. It creates isolated environments and tests an
installed wheel. No scoring or model downloads are needed for this check.

## Pass criterion

The real Neutralino runtime must connect to the Flask backend, render the Nidra
page, show the input/output/model/run/console controls and welcome message, and
report no JavaScript page errors. `smoke.py` adds an observation endpoint and a
short page probe in memory; it does not replace the GUI or the Neutralino binary.
The controller stops each test using SIGINT after collecting the evidence.

This does not establish scoring correctness or Windows/macOS compatibility.

The [extended Ubuntu follow-up](EXTENDED.md) tests actual scoring, numerical
comparisons and native GUI functions for Python 3.10–3.14 on invisible displays.

## Installation variants

- Standard `venv` + pip, using isolated environments created from available local
  CPython interpreters (and a downloaded CPython 3.15 runtime).
- Conda + pip: Python and CPU ONNX Runtime from conda-forge, then pip installs
  the local Nidra wheel and remaining dependencies. A full conda-forge scientific
  stack solve was also attempted but stopped after about six minutes per solve
  without reaching installation; those logs are retained separately.
- uv virtual environments and uv's dependency resolver/installer, using the same
  interpreter sources as the standard virtual environments.

Each case first tries `pydantic-core==2.33.0`, as declared by Nidra. If necessary,
a diagnostic wheel changes only that METADATA constraint to
`pydantic-core>=2.33.0`. The Python/JavaScript application files are identical.
Binary packages are used; compiling third-party extensions is outside this first
pass. Exact commands, logs, resolved package versions and GUI evidence are saved
under `.qa/python-compat/` (ignored by Git).

## Results

| Python | venv + pip | uv | Conda + pip |
|---|---|---|---|
| 3.10 | Loads unchanged | Loads unchanged | Loads unchanged |
| 3.11 | Loads unchanged | Loads unchanged | Loads unchanged |
| 3.12 | Loads unchanged | Loads unchanged | Loads unchanged |
| 3.13 | Loads unchanged | Loads unchanged | Loads unchanged |
| 3.14 | Loads after Core upgrade | Loads after Core upgrade | Loads after Core upgrade |
| 3.15 | Blocked: ONNX Runtime wheel | Blocked: ONNX Runtime wheel | Loads after Core upgrade |

All 16 environments that installed the complete dependency set loaded the real
Neutralino GUI and passed the package dependency check. Two environments were
blocked at installation and did not reach the GUI test.

- Python 3.10–3.13: the existing declarations work in all three installation routes.
- Python 3.14: `pydantic-core==2.33.0` has no matching binary wheel. Relaxing
  only that constraint resolves `pydantic-core==2.50.5`; the GUI then loads.
- Python 3.15: the same Core adjustment is needed. Pip and uv still cannot
  find an ONNX Runtime wheel. Conda-forge supplies CPU `onnxruntime==1.32.0`,
  and the Conda + pip environment loads the GUI.

uv has the same observed compatibility range as pip. Conda helps on 3.15
because its package channel provides the missing build. These runs used
different warm caches and shared downloads, so their timings are not a
controlled installer-speed benchmark.

The first Conda 3.13 dependency check detected missing `certifi` and
`urllib3`: pip had seen copies in the existing Python user directory.
All six Conda environments were then installed/checked and their GUI tests
repeated with `PYTHONNOUSERSITE=1`. The missing packages were installed
inside the 3.13 environment; all final checks pass. Use the same variable
when launching a retained Conda environment.

## Resolved versions

The complete package lists and environment paths are in [results.json](results.json).

| Route | CPython | NumPy | SciPy | MNE | ONNX Runtime | Pydantic Core |
|---|---|---|---|---|---|---|
| pip | 3.10.20 | 2.2.6 | 1.15.3 | 1.12.1 | 1.23.2 | 2.33.0 |
| uv | 3.10.20 | 2.2.6 | 1.15.3 | 1.12.1 | 1.23.2 | 2.33.0 |
| conda+pip | 3.10.22 | 2.2.6 | 1.15.3 | 1.12.1 | 1.29.0 | 2.33.0 |
| pip | 3.11.15 | 2.4.6 | 1.17.1 | 1.13.2 | 1.32.0 | 2.33.0 |
| uv | 3.11.15 | 2.4.6 | 1.17.1 | 1.13.2 | 1.32.0 | 2.33.0 |
| conda+pip | 3.11.18 | 2.4.6 | 1.17.1 | 1.13.2 | 1.32.0 | 2.33.0 |
| pip | 3.12.12 | 2.5.5 | 1.18.1 | 1.13.2 | 1.32.0 | 2.33.0 |
| uv | 3.12.12 | 2.5.5 | 1.18.1 | 1.13.2 | 1.32.0 | 2.33.0 |
| conda+pip | 3.12.16 | 2.5.5 | 1.18.1 | 1.13.2 | 1.32.0 | 2.33.0 |
| pip | 3.13.12 | 2.5.5 | 1.18.1 | 1.13.2 | 1.32.0 | 2.33.0 |
| uv | 3.13.12 | 2.5.5 | 1.18.1 | 1.13.2 | 1.32.0 | 2.33.0 |
| conda+pip | 3.13.18 | 2.5.5 | 1.18.1 | 1.13.2 | 1.32.0 | 2.33.0 |
| pip | 3.14.2 | 2.5.5 | 1.18.1 | 1.13.2 | 1.32.0 | 2.50.5 |
| uv | 3.14.2 | 2.5.5 | 1.18.1 | 1.13.2 | 1.32.0 | 2.50.5 |
| conda+pip | 3.14.11 | 2.5.5 | 1.18.1 | 1.13.2 | 1.32.0 | 2.50.5 |
| conda+pip | 3.15.3 | 2.5.5 | 1.18.1 | 1.13.2 | 1.32.0 | 2.50.5 |

## Try the retained environments

From this repository root, for example:

```bash
.qa/python-compat/envs/pip/3.14/bin/nidra
.qa/python-compat/envs/uv/3.14/bin/nidra
PYTHONNOUSERSITE=1 .qa/python-compat/envs/conda/3.15/bin/nidra
```

Run one at a time. These commands use the installed wheel and the normal
launcher; normal first-launch model downloading is enabled outside the smoke
harness. The environments and logs are local and ignored by Git.

The future CI selection discussed is Ubuntu 26.04, macOS 26 and Windows
Server 2025, each with Python 3.10–3.15. No CI matrix changes or remote
workflow runs were made as part of this local experiment.
