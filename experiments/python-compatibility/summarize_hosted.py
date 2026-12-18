"""Require every hosted environment and compare all retained scoring outputs."""
import argparse
import itertools
import json
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / 'qa'))
from peer_checks import compare_outputs, read_outputs
from run_suite import CASES
from batch import EXPECTED


def main(args):
    args.output.mkdir(parents=True, exist_ok=True)
    labels = ['windows-first'] + [f'{runner}-{method}-3.{minor}'
        for runner in ('windows-2025', 'macos-26')
        for method in ('pip', 'uv', 'conda') for minor in range(10, 15)]
    runs, outputs, comparisons, issues = {}, {}, [], []
    lines = ['# Windows and macOS native compatibility', '',
             'Installed wheel, actual Neutralino, seven scoring references per environment.',
             'Conda means a Conda Python environment with pip-installed application dependencies.',
             'The two deferred output/statistics defects remain visible as known failures.', '',
             '| Environment | Passed | Known failures | New failures / missing checks |',
             '|---|---:|---|---|']
    required = EXPECTED | {'test_neutralino_bundle'}
    for label in labels:
        folder = args.root / ('native-results-' + label)
        path = folder / 'results.json'
        run = json.loads(path.read_text()) if path.exists() else {'checks': {}, 'setup_error': 'Missing results.json'}
        checks = run['checks']
        missing = sorted(required - checks.keys())
        failed = [key for key, row in checks.items() if row['status'] not in ('pass', 'known-failure')]
        known = [key for key, row in checks.items() if row['status'] == 'known-failure']
        problems = failed + missing + (['setup'] if run.get('setup_error') else [])
        if problems:
            issues.append({'environment': label, 'checks': problems})
        runs[label] = run
        lines.append(f'| {label} | {sum(row["status"] == "pass" for row in checks.values())} | {", ".join(known) or "None"} | {", ".join(problems) or "None"} |')
        for case in CASES:
            try:
                outputs[label, case['id']] = read_outputs(folder / 'outputs' / case['id'])
            except Exception as error:
                issues.append({'environment': label, 'case': case['id'], 'output_error': str(error)})
    for case in CASES:
        for left, right in itertools.combinations(labels, 2):
            if (left, case['id']) not in outputs or (right, case['id']) not in outputs:
                result = {'status': 'not-run', 'issues': ['Missing scoring output']}
            else:
                result = compare_outputs(outputs[left, case['id']], outputs[right, case['id']])
            comparisons.append({'case': case['id'], 'left': left, 'right': right, **result})
    bad_pairs = [row for row in comparisons if row['status'] != 'pass']
    lines += ['', f'Pairwise scoring comparisons: {len(comparisons) - len(bad_pairs)}/{len(comparisons)} passed.',
              'Gate: identical stages; every probability differs by at most 0.00002.', '',
              'Full runtime, package versions, failure traces, screenshots, logs and CSVs are retained in the per-environment artifacts.',
              'Help/recent-results targets are intercepted in the test driver; external desktop apps are not launched.', '']
    report = {'runs': runs, 'issues': issues, 'pairwise_outputs': comparisons}
    (args.output / 'results.json').write_text(json.dumps(report, indent=2) + '\n')
    markdown = '\n'.join(lines)
    (args.output / 'summary.md').write_text(markdown)
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'], 'a') as stream:
            stream.write(markdown)
    print(markdown)
    return int(bool(issues or bad_pairs))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    raise SystemExit(main(parser.parse_args()))
