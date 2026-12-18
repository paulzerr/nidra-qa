"""Run the complete local matrix unattended, retain every failure, then aggregate."""
import argparse
import concurrent.futures
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import traceback

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
ROOT = REPO / '.qa/extended-compat'
EXPECTED = {
    'test_forehead_predict', 'test_gui_launcher', 'native-startup', 'input-validation',
    'native-file-picker', 'native-picker-cancel', 'native-input-folder', 'native-output-folder',
    'psg', 'psg-eeg', 'ez6', 'ez6moe', 'short', 'boundary', 'tail', 'demo-button',
    'path-list', 'output-options-off', 'statistics-option', 'help-and-open-results',
    'cancel-scoring', 'restart-after-cancel', 'resize', 'javascript-errors', 'native-window-close',
}


def case(method, version, cache, existing_pid):
    label = method + '-' + version
    path = ROOT / 'results' / label / 'results.json'
    row = {'environment': label}
    try:
        # A previously launched run may be completing when this batch takes over.
        if label == 'pip-3.13' and existing_pid:
            deadline = time.monotonic() + 600
            while Path(f'/proc/{existing_pid}').exists():
                assert time.monotonic() < deadline, 'Existing run timed out'
                time.sleep(2)
        if path.exists():
            row['execution'] = 'reused completed run'
        else:
            row['execution'] = 'executed'
            with (ROOT / (label + '-matrix.log')).open('w') as stream:
                run = subprocess.run([sys.executable, str(HERE / 'virtual_display.py'),
                                      '--method', method, '--versions', version, '--cache', str(cache)],
                                     cwd=REPO, stdout=stream, stderr=subprocess.STDOUT)
            row['exit_code'] = run.returncode
        result = json.loads(path.read_text())
        checks = result['checks']
        row['missing_checks'] = sorted(EXPECTED - checks.keys())
        row['failed_checks'] = [name for name, value in checks.items() if value['status'] != 'pass']
        row['passed_checks'] = sum(value['status'] == 'pass' for value in checks.values())
        row['setup_error'] = result.get('setup_error')
        row['status'] = 'pass' if not (row['missing_checks'] or row['failed_checks'] or row['setup_error']) else 'fail'
    except Exception:
        row.update(status='fail', runner_error=traceback.format_exc())
    return row


def main(args):
    ROOT.mkdir(parents=True, exist_ok=True)
    jobs = [(method, f'3.{minor}') for method in ('pip', 'uv', 'conda') for minor in range(10, 15)]
    report = {'started_at_utc': datetime.now(timezone.utc).isoformat(), 'environments': []}
    destination = ROOT / 'matrix-results.json'
    def save():
        temporary = destination.with_suffix('.tmp')
        temporary.write_text(json.dumps(report, indent=2) + '\n')
        temporary.replace(destination)
    save()
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        pending = [pool.submit(case, method, version, args.cache, args.existing_pid) for method, version in jobs]
        for future in concurrent.futures.as_completed(pending):
            row = future.result()
            report['environments'].append(row)
            save()
    report['completed_at_utc'] = datetime.now(timezone.utc).isoformat()
    save()
    # Aggregation is attempted after every job, regardless of earlier failures.
    python = REPO / '.qa/python-compat/envs/pip/3.11/bin/python'
    with (ROOT / 'aggregate.log').open('w') as stream:
        result = subprocess.run([str(python), str(HERE / 'summarize_extended.py')],
                                cwd=REPO, stdout=stream, stderr=subprocess.STDOUT)
    report['aggregation_exit_code'] = result.returncode
    save()
    print(json.dumps({'completed': len(report['environments']),
                      'failed_environments': sum(row['status'] != 'pass' for row in report['environments']),
                      'aggregation_exit_code': result.returncode}), flush=True)
    return int(result.returncode != 0 or any(row['status'] != 'pass' for row in report['environments']))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache', type=Path, default=REPO.parent / '2026_NIDRA/.qa/cache')
    parser.add_argument('--existing-pid', type=int)
    raise SystemExit(main(parser.parse_args()))
