"""Collect extended checks and compare every Python pair using the existing QA gates."""
from datetime import datetime, timezone
import hashlib
import itertools
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
ROOT = REPO / '.qa/extended-compat/results'
sys.path.insert(0, str(REPO / 'qa'))
from peer_checks import compare_outputs, read_outputs
from run_suite import CASES


def main():
    labels = [f'{method}-3.{minor}' for method in ('pip', 'uv', 'conda') for minor in range(10, 15)]
    runs = {}
    for label in labels:
        path = ROOT / label / 'results.json'
        if not path.exists():
            runs[label] = {'checks': {}, 'setup_error': 'No result file; see matrix-results.json and matrix log'}
            continue
        row = json.loads(path.read_text())
        if 'native-window-close' not in row['checks']:
            row.setdefault('setup_error', 'Run did not reach the final window-close check')
        isolation = path.parent / 'isolation.json'
        row['isolation'] = json.loads(isolation.read_text()) if isolation.exists() else None
        row['evidence_directory'] = str(path.parent.relative_to(REPO))
        misplaced = list((path.parent / 'None').glob('*_hypnogram.csv'))
        row['misplaced_hypnograms'] = [str(file.relative_to(REPO)) for file in misplaced]
        runs[label] = row
    comparisons = []
    for case in CASES:
        outputs = {}
        for label in labels:
            try:
                outputs[label] = read_outputs(ROOT / label / 'outputs' / case['id'])
            except Exception as error:
                runs[label].setdefault('output_errors', {})[case['id']] = f'{type(error).__name__}: {error}'
        for left, right in itertools.combinations(labels, 2):
            if left not in outputs or right not in outputs:
                outcome = {'status': 'not-run', 'issues': ['Missing or invalid scoring output']}
            else:
                try:
                    outcome = compare_outputs(outputs[left], outputs[right])
                except Exception as error:
                    outcome = {'status': 'fail', 'issues': [f'{type(error).__name__}: {error}']}
            comparisons.append({'case': case['id'], 'left': left, 'right': right, **outcome})
    before = json.loads((REPO / '.qa/python-compat/application-before.json').read_text())
    unchanged = all(hashlib.sha256((REPO / name).read_bytes()).hexdigest() == value
                    for name, value in before.items())
    assert unchanged
    report = {'tested_at_utc': datetime.now(timezone.utc).isoformat(),
              'source_sha': json.loads((REPO / '.qa/python-compat/environment.json').read_text())['source_sha'],
              'application_files_unchanged': unchanged, 'runs': runs, 'pairwise_outputs': comparisons}
    execution = ROOT.parent / 'matrix-results.json'
    if execution.exists():
        report['matrix_execution'] = json.loads(execution.read_text())
    (HERE / 'extended-results.json').write_text(json.dumps(report, indent=2) + '\n')
    lines = ['# Extended Ubuntu compatibility checks', '',
             'Branch: `experiment/python-310-315`. Ubuntu 26.04.1 x64 only.', '',
             'These runs use the retained installed-wheel environments from the first pass.',
             'Python 3.14 uses the diagnostic wheel with Pydantic Core 2.50.5. Application',
             'source, checked-in requirements and CI workflows remain unchanged.', '',
             'The full matrix covers venv + pip, uv, and Conda + pip, each with Python',
             '3.10–3.14 (15 environments). Conda 3.10 resolved ONNX Runtime 1.29.0,',
             'pip/uv 3.10 use 1.23.2, and the newer environments use 1.32.0.', '',
             '## Desktop isolation', '',
             'Each run launches the actual Neutralino/WebKit window on a private Xvfb',
             'display and a private D-Bus session, with Wayland and desktop session access',
             'removed. Tests run at nice level 10 on two CPU cores. Native file dialogs',
             'are operated on that display with xdotool. Help/file-manager requests are',
             'captured by a local xdg-open shim, so those desktop applications never open.',
             'Application data, temporary files, configuration and caches are isolated.',
             'No system packages were installed and no GitHub workflows were run.', '',
             'The host adds a local command bridge and observation script in memory. All',
             'scoring, native APIs, dialogs, frontend event handlers and launcher logic',
             'come from the installed artifact. Models/demo files are checksum-verified',
             'local copies; first-time network downloads are outside this run\'s scope.', '',
             '## Results', '',
             '| Environment | Scoring references | Other checks passed | Failures |',
             '|---|---|---|---|']
    failures = []
    for label, run in runs.items():
        checks = run['checks']
        score_count = sum(checks.get(case['id'], {}).get('status') == 'pass' for case in CASES)
        other = [v for k, v in checks.items() if k not in {case['id'] for case in CASES}]
        bad = [name for name, value in checks.items() if value['status'] != 'pass']
        if run.get('setup_error'):
            bad.append('setup/incomplete')
            failures.append((label, 'setup/incomplete', run['setup_error']))
        if run.get('output_errors'):
            bad.append('invalid/missing outputs')
            failures.append((label, 'invalid/missing outputs', json.dumps(run['output_errors'], indent=2)))
        lines.append(f'| {label} | {score_count}/7 | {sum(v["status"] == "pass" for v in other)}/{len(other)} | {", ".join(bad) or "None"} |')
        failures.extend((label, name, checks[name]['reason']) for name in bad if name in checks)
    lines.extend(['', 'Failures are retained as failures; the overall suite is not reported as',
                  'passing when a GUI feature fails.', '',
                  'Two existing application defects were reproduced:', '',
                  '- With both graph and hypnodensity off, the hypnogram is saved below a',
                  '  relative directory named `None`, rather than the selected output folder.',
                  '  `utils.batch_scorer` chooses its output directory before applying the',
                  '  default that file inputs should save a hypnogram.',
                  '- Selecting “Generate sleep statistics” produces no statistics file.',
                  '  The GUI sends `gen_stats`, but the backend does not forward or process it.', '',
                  'Both behaviors are present in the QA source before the Neutralino commit',
                  '(verified using Git). No application fix was applied in this testing pass.', '',
                  '## Numerical comparisons', ''])
    passed = sum(c['status'] == 'pass' for c in comparisons)
    maximum = max((c['max_probability_difference'] for c in comparisons if 'max_probability_difference' in c), default=0)
    differing = sum(len(c.get('different_stage_epochs', [])) for c in comparisons)
    lines.extend([f'- {passed}/{len(comparisons)} pairwise case comparisons passed.',
                  f'- Total differing stage epochs across pairs: {differing}.',
                  f'- Maximum probability difference between environments: {maximum:.9g}.',
                  '- Existing peer gate: identical stage labels and probability differences ≤0.00002.',
                  '- Frozen NIDRA 0.2.3 references are checked separately using the existing',
                  '  shape, finite/normalized probabilities, stage consistency, ≤0.002',
                  '  probability error and ≥99.5% stage agreement gates. PSG human-label',
                  '  metrics and nonblank generated plots are checked too.', '',
                  '## Functions exercised', '',
                  '- Actual Neutralino startup and native file/folder selection and cancellation.',
                  '- Input validation, model switching, default channels and explicit PSG channel selection.',
                  '- Seven scoring references: PSG EEG/EOG, PSG EEG-only, ez6, ez6moe,',
                  '  and 50/100/101-epoch boundary recordings.',
                  '- Demo button through its automatic Run action, text path lists, graph/probability options.',
                  '- Statistics checkbox, displayed/backend console agreement, local manual and recent-results target.',
                  '- Cancel a two-recording batch, restart scoring, resize, JavaScript errors,',
                  '  and actual window close followed by backend/port shutdown.',
                  '- Existing forehead-batch and GUI-launcher unit tests, against installed modules.', '',
                  '## Failure details', ''])
    for name in sorted({name for _, name, _ in failures}):
        group = [(label, reason) for label, key, reason in failures if key == name]
        lines.extend([f'### {name}', '', 'Affected environments: ' + ', '.join(label for label, _ in group),
                      '', 'Representative diagnostic (every environment retains its full diagnostic in JSON/logs):',
                      '', '```text', group[0][1], '```', ''])
    lines.extend(['## Reproduce', '',
                  'The retained environments, verified fixtures, Xvfb/xdotool tools and full',
                  'CSV/log/screenshot evidence live under the ignored `.qa` directories.',
                  'From this QA checkout, run one environment with a fresh label:', '',
                  '```bash', 'python experiments/python-compatibility/virtual_display.py \\',
                  '  --versions 3.14 --label pip-3.14-repeat \\',
                  '  --cache /home/rainfern/ALL_PROJECTS/2026_NIDRA/.qa/cache', '```', '',
                  '`--method conda` selects a retained Conda environment. No display',
                  'or desktop application is opened on the user\'s normal session.', '',
                  'Run the full pip/uv/Conda matrix unattended (completed environments are',
                  'reused; every environment is attempted even when earlier checks fail):', '',
                  '```bash', 'python experiments/python-compatibility/batch.py', '```', '',
                  'The matrix writes `.qa/extended-compat/matrix-results.json`, per-environment',
                  'logs and this combined report. Missing checks/outputs and runner failures',
                  'are recorded explicitly rather than treated as passes.', '',
                  '[Machine-readable results](extended-results.json) retain versions,',
                  'per-check outcomes, numerical metrics and isolation evidence.',
                  'Example evidence: [native GUI screenshot](../../.qa/extended-compat/results/pip-3.14/psg.png)',
                  'and [scoring output](../../.qa/extended-compat/results/pip-3.14/outputs/psg/).',
                  'These checks establish observed Ubuntu behavior on these recordings;',
                  'they do not guarantee all inputs, hardware, Python patch releases or operating systems.'])
    (HERE / 'EXTENDED.md').write_text('\n'.join(lines) + '\n')
    print(f'{len(runs)} environments; {passed}/{len(comparisons)} output comparisons pass; {len(failures)} failed checks')


if __name__ == '__main__':
    main()
