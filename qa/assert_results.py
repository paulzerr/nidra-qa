"""Fail a CI job if any required installed-artifact case failed or never ran."""
import argparse
import json
from pathlib import Path


def check(root, windows):
    expected = [c['id'] for c in json.loads((Path(__file__).parent / 'cases.json').read_text())] + ['help']
    failures = []
    for engine in ['package', 'installer'] if windows else ['package']:
        path = root / engine / 'results.json'
        if not path.is_file():
            failures.append(engine + ': no results')
            continue
        data = json.loads(path.read_text(encoding='utf-8'))
        if data['install']['status'] != 'pass':
            failures.append(engine + ': ' + data['install'].get('reason', 'Installation failed'))
        for case in expected:
            result = data['cases'].get(case, {})
            if result.get('status') != 'pass':
                failures.append(engine + '/' + case + ': ' + result.get('reason', 'Not run'))
    return failures


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--windows', action='store_true')
    args = parser.parse_args()
    failures = check(args.root, args.windows)
    print('\n'.join(failures) if failures else 'All required installed-artifact tests passed.')
    raise SystemExit(bool(failures))
