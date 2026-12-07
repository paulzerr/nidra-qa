"""Exercise the installed wheel or actual Windows extractor and frozen app."""
import argparse
import contextlib
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import shutil
import socket
import subprocess
import sys
import sysconfig
import tempfile
import time
import traceback
from urllib.request import urlopen

HERE = Path(__file__).resolve().parent
CASES = json.loads((HERE / 'cases.json').read_text())


def initial(args):
    return {'platform': args.id, 'name': args.name, 'engine': 'installer' if args.installer else 'package',
            'version': args.version, 'commit': os.environ.get('QA_SOURCE_SHA') or os.environ.get('GITHUB_SHA', ''),
            'qa_commit': os.environ.get('QA_INFRASTRUCTURE_SHA', os.environ.get('GITHUB_SHA', '')),
            'source_repository': os.environ.get('QA_SOURCE_REPOSITORY', ''),
            'os': platform.platform(), 'python': sys.version, 'cases': {},
            'run_url': os.environ.get('QA_RUN_URL', ''),
            'install': {'status': 'not-run', 'reason': 'Setup did not complete'}}


def persist(args, results):
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / 'results.json').write_text(json.dumps(results, indent=2) + '\n', encoding='utf-8')


def wait_server(url, process, timeout=180):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if process.poll() is not None:
            raise RuntimeError(f'Application exited at startup: {process.returncode}')
        try:
            with urlopen(url + '/status', timeout=2) as r:
                if r.status == 200:
                    return
        except Exception:
            time.sleep(1)
    raise TimeoutError('Application did not start its local server')


def verify_case(case, output, cache):
    import numpy as np
    from checks import compare, human_metrics
    from prepare_assets import digest
    provenance = json.loads((HERE / 'baselines/provenance.json').read_text())['cases'][case['id']]
    baseline = HERE / 'baselines' / (case['id'] + '.npz')
    assert digest(baseline) == provenance['sha256'], 'Reference output checksum changed'
    assert digest(cache / 'fixtures' / case['input']) == provenance['input_sha256'], 'Test recording changed'
    stages_file, = output.glob('*_hypnogram.csv')
    probability_file, = output.glob('*_hypnodensity.csv')
    plot_file, = output.glob('*_figure.png' if case['type'] == 'psg' else '*_graph.png')
    stages = np.atleast_1d(np.loadtxt(stages_file, skiprows=1, delimiter=',', dtype=int))
    table = np.atleast_2d(np.loadtxt(probability_file, skiprows=1, delimiter=','))
    assert len(table) == len(stages)
    np.testing.assert_array_equal(table[:, 0], np.arange(len(stages)))
    count = 5 if case['type'] == 'psg' else 6
    metrics = compare(stages, table[:, 1:1 + count], baseline)
    if count == 5:
        np.testing.assert_array_equal(table[:, -1], 0)
    if case.get('truth'):
        metrics['human'] = human_metrics(cache / 'fixtures' / case['truth'], stages)
        assert metrics['human']['epochs'] == provenance['human']['epochs']
        assert metrics['human']['accuracy'] >= provenance['human']['accuracy'] - 0.01
        assert metrics['human']['kappa'] >= provenance['human']['kappa'] - 0.02
    from PIL import Image, ImageStat
    with Image.open(plot_file) as image:
        assert image.width >= 500 and image.height >= 200
        assert max(ImageStat.Stat(image.convert('RGB')).stddev) > 5, 'Blank scoring plot'
    return metrics, plot_file


def test_case(page, case, cache, output, timeout):
    page.wait_for_function("document.querySelector('#run-btn').dataset.isRunning !== 'true' && !document.querySelector('#run-btn').disabled")
    source = (cache / 'fixtures' / case['input']).resolve()
    output.mkdir(parents=True)
    page.locator('#input-dir').fill(str(source))
    page.locator('#output-dir').fill(str(output))
    if case['type'] == 'forehead':
        with page.expect_response('**/get-channels') as response:
            page.locator('#data-source').select_option(index=0)
        response.value.finished()
        page.wait_for_function("window.selectedChannels === null" if source.name == 'EEG_L.edf' else "Array.isArray(window.selectedChannels) && window.selectedChannels.length === 2")
    else:
        page.locator('#data-source').select_option(index=1)
    page.locator('#model-name').select_option(case['model'])
    if case.get('channels'):
        page.locator('#select-channels-btn').click()
        page.locator('.modal-backdrop input[name="channel"]').first.wait_for()
        boxes = page.locator('.modal-backdrop input[name="channel"]')
        for box in boxes.all():
            box.set_checked(box.input_value() in case['channels'])
        page.locator('.modal-backdrop button').click()
    page.locator('#gen-plot').check()
    page.locator('#gen-probs').check()
    offset = len(page.request.get(page.url + 'log').text())
    with page.expect_response('**/start-scoring') as pending:
        page.locator('#run-btn').click()
    response = pending.value
    assert response.ok and response.json()['status'] == 'success', response.text()
    deadline = time.monotonic() + timeout
    while True:
        status = page.request.get(page.url + 'status').json()
        if not status['is_running']:
            break
        if time.monotonic() >= deadline:
            raise TimeoutError('Scoring exceeded the case timeout')
        page.wait_for_timeout(1000)
    log = page.request.get(page.url + 'log').text()[offset:]
    (output / 'scoring.log').write_text(log, encoding='utf-8')
    assert '1 of 1 recording(s) processed successfully.' in log, log[-3000:]
    metrics, plot = verify_case(case, output, cache)
    page.wait_for_function("text => document.querySelector('#console').innerText.includes(text) && document.querySelector('#run-btn').dataset.isRunning !== 'true'", arg=str(output))
    from peer_checks import START, compare_logs
    displayed = page.locator('#console').inner_text()
    displayed = displayed[displayed.rfind(START):] if START in displayed else displayed
    comparison = compare_logs(log, displayed, case)
    assert comparison['status'] == 'pass', 'Displayed console differs from backend: ' + str(comparison)
    return metrics, plot


def run(args):
    from prepare_assets import digest
    results = initial(args)
    persist(args, results)
    temp = Path(tempfile.mkdtemp(prefix='NIDRA QA '))
    process = None
    log_stream = None
    try:
        args.cache = args.cache.resolve()
        env = os.environ.copy()
        env.pop('PYTHONPATH', None)
        env.pop('PYTHONHOME', None)
        env['NIDRA_NO_BROWSER'] = '1'
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            port = sock.getsockname()[1]
        env['NIDRA_PORT'] = str(port)
        if args.installer:
            assert os.name == 'nt', 'The Windows installer needs Windows'
            destination = temp / 'Extracted NIDRA'
            extracted = subprocess.run([str(args.installer.resolve()), '-y', '-o' + str(destination)],
                capture_output=True, timeout=240, env=env)
            (args.output / 'extractor.log').write_bytes(extracted.stdout + extracted.stderr)
            assert extracted.returncode == 0, f'Extractor exited {extracted.returncode}'
            executable = destination / 'NIDRA/NIDRA.exe'
            assert executable.is_file(), 'The real extractor did not produce NIDRA.exe'
            model_candidates = list(executable.parent.glob('**/models/ez6.onnx'))
            assert len(model_candidates) == 1, 'Bundled model directory missing or ambiguous'
            model_dir = model_candidates[0].parent
            manifest = json.loads((HERE / 'assets.json').read_text())
            for asset in manifest['assets']:
                if asset['path'].startswith('models/'):
                    assert digest(model_dir / Path(asset['path']).name) == asset['sha256']
            # The frozen application must work without the build/test Python on PATH.
            env['PATH'] = os.pathsep.join([os.environ['SystemRoot'],
                str(Path(os.environ['SystemRoot']) / 'System32')])
            command = [str(executable)]
        else:
            import NIDRA
            assert not Path(NIDRA.__file__).is_relative_to(HERE.parent / 'NIDRA'), 'Imported the source checkout'
            actual = importlib.metadata.version('NIDRA')
            assert actual == args.version, f'Wrong installed wheel: {actual}'
            from appdirs import user_data_dir
            model_dir = Path(user_data_dir()) / 'NIDRA/models'
            model_dir.mkdir(parents=True, exist_ok=True)
            for source in (args.cache / 'models').glob('*.onnx'):
                target = model_dir / source.name
                if not target.exists() or digest(target) != digest(source):
                    shutil.copyfile(source, target)
            entry = Path(sysconfig.get_path('scripts')) / ('nidra.exe' if os.name == 'nt' else 'nidra')
            assert entry.is_file(), 'Installed console entry point is missing'
            command = [str(entry)]
            results['installed_from'] = str(Path(NIDRA.__file__))
        log_stream = (args.output / 'application.log').open('wb')
        process = subprocess.Popen(command, cwd=temp, env=env, stdout=log_stream, stderr=subprocess.STDOUT)
        url = f'http://127.0.0.1:{port}'
        wait_server(url, process)
        results['install'] = {'status': 'pass', 'reason': 'Installed artifact launched successfully'}
        persist(args, results)
        from playwright.sync_api import sync_playwright
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            context = browser.new_context(viewport={'width': 1440, 'height': 1000}, device_scale_factor=1)
            context.route('**/*', lambda route: route.continue_() if route.request.url.startswith(url + '/') else route.abort())
            page = context.new_page()
            page.goto(url + '/')
            page.locator('#run-btn').wait_for()
            for case in CASES:
                started = time.monotonic()
                row = {'name': case['name'], 'status': 'fail', 'images': []}
                print(args.id, results['engine'], case['id'], flush=True)
                work = temp / ('Results ' + case['id'])
                try:
                    metrics, plot = test_case(page, case, args.cache, work, args.timeout)
                    row.update(status='pass', metrics=metrics, reason='Outputs and reference comparison passed')
                    target = args.output / 'screenshots' / (case['id'] + '-plot.png')
                    target.parent.mkdir(exist_ok=True)
                    shutil.copyfile(plot, target)
                    row['images'].append(target.relative_to(args.output).as_posix())
                except Exception as error:
                    row['reason'] = f'{type(error).__name__}: {error}'[-3000:]
                    (args.output / (case['id'] + '-error.log')).write_text(traceback.format_exc(), encoding='utf-8')
                finally:
                    # Preserve evidence before deleting the temporary output folder,
                    # including failed cases: peer comparisons need actual CSVs.
                    if work.exists():
                        csv_dir = args.output / 'outputs' / case['id']
                        csv_dir.mkdir(parents=True, exist_ok=True)
                        for file in work.glob('*.csv'):
                            shutil.copyfile(file, csv_dir / file.name)
                    with contextlib.suppress(Exception):
                        from peer_checks import START
                        displayed = page.locator('#console').inner_text()
                        displayed = displayed[displayed.rfind(START):] if START in displayed else displayed
                        (args.output / (case['id'] + '-console.txt')).write_text(displayed, encoding='utf-8')
                    target = args.output / 'screenshots' / (case['id'] + '-gui.png')
                    target.parent.mkdir(exist_ok=True)
                    with contextlib.suppress(Exception):
                        page.screenshot(path=str(target), full_page=True)
                        row['images'].append(target.relative_to(args.output).as_posix())
                    if work.exists():
                        for file in work.glob('*.log'):
                            shutil.copyfile(file, args.output / (case['id'] + '-' + file.name))
                    row['seconds'] = round(time.monotonic() - started, 2)
                    results['cases'][case['id']] = row
                    persist(args, results)
                if process.poll() is not None:
                    break
            try:
                with page.expect_popup() as popup:
                    page.locator('#help-btn').click()
                help_page = popup.value
                help_page.wait_for_load_state('networkidle')
                assert 'NIDRA' in help_page.locator('h1').inner_text()
                assert help_page.request.get(url + '/docs/style.css').ok
                target = args.output / 'screenshots/offline-help.png'
                help_page.screenshot(path=str(target), full_page=True)
                results['cases']['help'] = {'status': 'pass', 'reason': 'Help and local assets work with external requests blocked', 'images': ['screenshots/offline-help.png']}
                help_page.close()
            except Exception as error:
                results['cases']['help'] = {'status': 'fail', 'reason': str(error), 'images': []}
            browser.close()
    except Exception as error:
        results['install'] = {'status': 'fail', 'reason': f'{type(error).__name__}: {error}'}
        (args.output / 'setup-error.log').write_text(traceback.format_exc(), encoding='utf-8')
    finally:
        if process and process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=20)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
        if log_stream:
            log_stream.close()
        shutil.rmtree(temp, ignore_errors=True)
        persist(args, results)
    passed = results['install']['status'] == 'pass' and len(results['cases']) == len(CASES) + 1 and all(r['status'] == 'pass' for r in results['cases'].values())
    print('SUITE', 'PASS' if passed else 'FAIL', args.output, flush=True)
    return 0 if passed else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--id', required=True)
    parser.add_argument('--name', required=True)
    parser.add_argument('--version', required=True)
    parser.add_argument('--installer', type=Path)
    parser.add_argument('--bootstrap', action='store_true')
    parser.add_argument('--timeout', type=int, default=900)
    args = parser.parse_args()
    args.output = args.output.resolve()
    if args.bootstrap:
        persist(args, initial(args))
        return
    raise SystemExit(run(args))


if __name__ == '__main__':
    main()
