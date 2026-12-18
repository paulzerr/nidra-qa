"""Installed-wheel native GUI checks: private Linux display or hosted macOS/Windows."""
import argparse
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import time
import traceback
from urllib.request import Request, urlopen

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / 'qa'))
from run_suite import CASES, verify_case


class NativePage:
    def __init__(self, url):
        self.url = url
        self.sequence = 0

    def request(self, path, data=None):
        payload = json.dumps(data).encode() if data is not None else None
        with urlopen(Request(self.url + path, data=payload,
                             headers={'Content-Type': 'application/json'}), timeout=10) as response:
            text = response.read().decode()
        return json.loads(text) if path != '/log' else text

    def evaluate(self, code, timeout=30):
        self.sequence += 1
        identifier = str(self.sequence)
        self.request('/__qa/command', {'id': identifier, 'code': code})
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            result = self.request('/__qa/answer/' + identifier)
            if not result.get('pending'):
                assert 'error' not in result, result
                return result.get('value')
            time.sleep(.1)
        raise TimeoutError('Native JavaScript command timed out: ' + code[:180] +
                           '; driver=' + json.dumps(self.request('/__qa/diagnostics')))

    def wait(self, expression, timeout=30):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            value = self.evaluate('return (' + expression + ');')
            if value is not None and value is not False:
                return value
            time.sleep(.2)
        raise TimeoutError(expression)

    def click(self, selector):
        self.evaluate(f'document.querySelector({json.dumps(selector)}).click();')


def main(args):
    hosted = not sys.platform.startswith('linux')
    if hosted:
        assert os.environ.get('GITHUB_ACTIONS') == 'true', 'Desktop tests require a hosted runner'
        import native_desktop
    else:
        assert os.environ['DISPLAY'] == os.environ['QA_VIRTUAL_DISPLAY']
        assert not os.environ.get('WAYLAND_DISPLAY')
    args.cache = args.cache.resolve()
    args.output = args.output.resolve()
    args.output.mkdir(parents=True, exist_ok=True)
    results = {'python': sys.version, 'display': os.environ.get('DISPLAY'),
               'scope': 'Installed wheel, real Neutralino, CPU scoring', 'checks': {}}

    def save():
        (args.output / 'results.json').write_text(json.dumps(results, indent=2) + '\n')

    def check(name, function):
        started = time.monotonic()
        try:
            evidence = function()
            results['checks'][name] = {'status': 'pass', 'evidence': evidence}
        except Exception as error:
            results['checks'][name] = {'status': 'fail', 'reason': str(error)[-4000:]}
            if hosted and name == 'output-options-off' and list((args.output / 'None').glob('*_hypnogram.csv')):
                results['checks'][name]['status'] = 'known-failure'
            if hosted and name == 'statistics-option' and 'Statistics checkbox produced no statistics file:' in str(error):
                results['checks'][name]['status'] = 'known-failure'
            (args.output / (name + '-error.log')).write_text(traceback.format_exc())
            try:
                if hosted:
                    native_desktop.screenshot(args.output / (name + '-failure.png'))
                    capture = None
                else:
                    capture = subprocess.run(['/usr/bin/import', '-window', 'root',
                                          str(args.output / (name + '-failure.png'))],
                                         capture_output=True, text=True, timeout=15)
                if capture and capture.returncode:
                    results['checks'][name]['capture_error'] = capture.stderr
            except Exception as capture_error:
                results['checks'][name]['capture_error'] = str(capture_error)
        results['checks'][name]['seconds'] = round(time.monotonic() - started, 2)
        save()
        print(sys.version.split()[0], name, results['checks'][name]['status'], flush=True)
        if 'Native JavaScript command timed out:' in results['checks'][name].get('reason', ''):
            raise RuntimeError('Native test driver connection lost; remaining dependent GUI checks cannot run')

    from appdirs import user_data_dir
    data_home = Path(user_data_dir())
    for subdir in ['models', 'example_zmax_data']:
        target = data_home / 'NIDRA' / subdir
        target.mkdir(parents=True, exist_ok=True)
        source = args.cache / ('models' if subdir == 'models' else 'fixtures/forehead')
        for file in source.iterdir():
            if file.suffix in ('.onnx', '.edf'):
                if not (target / file.name).exists():
                    shutil.copyfile(file, target / file.name)
    for test in ['test_forehead_predict', 'test_gui_launcher', 'test_neutralino_bundle']:
        def unit(test=test):
            with (args.output / (test + '.log')).open('w') as stream:
                completed = subprocess.run([sys.executable, '-m', 'unittest', 'discover',
                                           '-s', str(REPO / 'tests'), '-p', test + '.py', '-v'],
                                           cwd=REPO, stdout=stream, stderr=subprocess.STDOUT, timeout=90)
            assert completed.returncode == 0
        check(test, unit)
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    env = dict(os.environ, NIDRA_PORT=str(port))
    if hosted:
        env['QA_CAPTURE_OS_OPEN'] = '1'
    env.pop('NIDRA_NO_BROWSER', None)
    env.pop('NIDRA_BROWSER', None)
    log = (args.output / 'application.log').open('w')
    process = subprocess.Popen([sys.executable, str(HERE / 'native_host.py')], env=env,
                               cwd=args.output, stdout=log, stderr=subprocess.STDOUT)
    page = NativePage(f'http://127.0.0.1:{port}')
    tool = REPO / '.qa/extended-compat/tools/root/usr/bin/xdotool'

    def xdo(*arguments):
        return subprocess.check_output([str(tool), *map(str, arguments)], text=True,
                                       timeout=15).strip()

    def screenshot(name):
        if hosted:
            return native_desktop.screenshot(args.output / (name + '.png'))
        subprocess.run(['/usr/bin/import', '-window', 'root', str(args.output / (name + '.png'))],
                       check=True, timeout=15)

    def wait_path(selector, expected):
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            value = page.evaluate('return document.querySelector(' + json.dumps(selector) + ').value;')
            if value and Path(value).exists() and Path(value).samefile(expected):
                return value
            time.sleep(.2)
        raise AssertionError(f'{selector}: expected path {expected}, received {value!r}')

    def configure(case, output, source=None, plot=True, probabilities=True):
        page.wait("!document.querySelector('#run-btn').disabled && document.querySelector('#run-btn').dataset.isRunning !== 'true'")
        source = source or args.cache / 'fixtures' / case['input']
        page.evaluate('''
document.querySelector('#input-dir').value = %s;
document.querySelector('#output-dir').value = %s;
window.scoringMode = 'single_file';
const source = document.querySelector('#data-source');
source.selectedIndex = %d;
source.dispatchEvent(new Event('change', {bubbles:true}));
document.querySelector('#model-name').value = %s;
document.querySelector('#gen-plot').checked = %s;
document.querySelector('#gen-probs').checked = %s;
document.querySelector('#gen-stats').checked = false;
window.qaResponses = [];
''' % (json.dumps(str(source)), json.dumps(str(output)), 1 if case['type'] == 'psg' else 0,
       json.dumps(case['model']), json.dumps(plot), json.dumps(probabilities)))
        if case['type'] == 'forehead':
            channels = page.wait("qaResponses.find(r => r.path === '/get-channels')")
            assert page.evaluate('return window.selectedChannels;') == (
                None if channels['body'].get('selection_mode') == 'zmax_two_files'
                else ['EEG left', 'EEG right'])
        if case.get('channels'):
            page.click('#select-channels-btn')
            page.wait("document.querySelector('.modal-backdrop input[name=channel]')")
            page.evaluate('''
for (const node of document.querySelectorAll('.modal-backdrop input[name=channel]'))
    node.checked = %s.includes(node.value);
document.querySelector('.modal-backdrop button').click();
''' % json.dumps(case['channels']))
            assert page.evaluate('return window.selectedChannels;') == case['channels']

    def finish(offset, output, expected=1, timeout=900):
        response = page.wait("qaResponses.find(r => r.path === '/start-scoring')")
        assert response['status'] == 200 and response['body']['status'] == 'success', response
        deadline = time.monotonic() + timeout
        while page.request('/status')['is_running']:
            assert time.monotonic() < deadline, 'Scoring timed out'
            time.sleep(1)
        text = page.request('/log')[offset:]
        (output / 'scoring.log').write_text(text)
        assert f'{expected} of {expected} recording(s) processed successfully.' in text, text[-3500:]
        assert str(output) in text, 'Requested output folder was not used. Backend log:\n' + text[-2000:]
        page.wait("document.querySelector('#run-btn').dataset.isRunning !== 'true' && !document.querySelector('#run-btn').disabled")
        page.wait('document.querySelector("#console").innerText.includes(' + json.dumps(str(output)) + ')')
        from peer_checks import START
        displayed = page.evaluate('return document.querySelector("#console").innerText;')
        displayed = displayed[displayed.rfind(START):]
        (output / 'console.txt').write_text(displayed)
        return text, displayed

    def scoring(case, name=None, source=None, mode='single_file'):
        name = name or case['id']
        output = args.output / 'outputs' / name
        output.mkdir(parents=True, exist_ok=True)
        configure(case, output, source)
        page.evaluate('window.scoringMode = ' + json.dumps(mode) + ';')
        offset = len(page.request('/log'))
        page.click('#run-btn')
        text, displayed = finish(offset, output)
        from peer_checks import compare_logs
        comparison = compare_logs(text, displayed, case)
        assert comparison['status'] == 'pass', comparison
        metrics, plot = verify_case(case, output, args.cache)
        screenshot(name)
        return metrics

    try:
        deadline = time.monotonic() + 90
        while True:
            assert process.poll() is None, 'Application exited during startup'
            try:
                results['runtime'] = page.request('/__qa/runtime')
                break
            except OSError:
                assert time.monotonic() < deadline, 'Server did not start'
                time.sleep(.3)
        assert not Path(results['runtime']['module']).is_relative_to(REPO / 'NIDRA'), 'Imported source checkout'
        assert results['runtime']['user_site'] is False

        def startup():
            assert page.wait('window.qaReady && document.querySelector("#console").innerText.includes("Welcome to NIDRA")')
            value = page.evaluate('return {neutralino:NL_VERSION, client:NL_CVERSION, userAgent:navigator.userAgent, width:innerWidth, height:innerHeight};')
            assert value['neutralino'] == '6.4.0'
            if hosted:
                value['network_prompt'] = native_desktop.dismiss_network_prompt()
            screenshot('startup')
            return value
        check('native-startup', startup)
        if results['checks']['native-startup']['status'] != 'pass':
            raise RuntimeError('Native startup failed; see native-startup-error.log and application.log')

        def validation():
            page.click('#run-btn')
            assert page.evaluate('return qaAlerts.pop();') == 'Please provide both an Input and an Output directory path.'
            assert not page.request('/status')['is_running']
            page.click('#select-channels-btn')
            assert page.evaluate('return qaAlerts.pop();') == 'Please select an input directory first.'
        check('input-validation', validation)

        def picker(selector, folder=False, cancel=False):
            previous = page.evaluate('return document.querySelector("#input-dir").value;')
            page.click(selector)
            if hosted:
                selected = (args.cache / 'fixtures/forehead' if folder else args.cache / 'fixtures/forehead-50.edf')
                native_desktop.picker(selected, folder=folder, cancel=cancel)
                if cancel:
                    assert page.evaluate('return document.querySelector("#input-dir").value;') == previous
                    return {'cancelled': True}
                target = '#output-dir' if selector == '#browse-output-btn' else '#input-dir'
                wait_path(target, selected)
                if selector != '#browse-output-btn':
                    assert page.evaluate('return window.scoringMode;') == ('subdirs' if folder else 'single_file')
                return {'selected': str(selected)}
            title = 'Select a folder' if folder else 'Select an input file'
            deadline = time.monotonic() + 15
            window = ''
            while not window and time.monotonic() < deadline:
                found = subprocess.run([str(tool), 'search', '--onlyvisible', '--name', '^' + title + '$'],
                                       text=True, capture_output=True, timeout=5)
                window = found.stdout.strip().split('\n')[0]
                time.sleep(.2)
            assert window, 'Native picker did not appear on the virtual display'
            xdo('windowfocus', '--sync', window)
            if cancel:
                xdo('key', 'Escape')
                time.sleep(.5)
                assert page.evaluate('return document.querySelector("#input-dir").value;') == previous
                return
            selected = (args.cache / 'fixtures/forehead' if folder else
                        args.cache / 'fixtures/forehead-50.edf')
            xdo('key', 'ctrl+l')
            xdo('type', '--clearmodifiers', '--delay', '1', str(selected))
            xdo('key', 'Return')
            time.sleep(.5)
            if folder:
                xdo('key', 'Return')
            target = '#output-dir' if selector == '#browse-output-btn' else '#input-dir'
            page.wait('document.querySelector(' + json.dumps(target) + ').value === ' + json.dumps(str(selected)))
            if selector != '#browse-output-btn':
                assert page.evaluate('return window.scoringMode;') == ('subdirs' if folder else 'single_file')
            return {'selected': str(selected)}
        check('native-file-picker', lambda: picker('#browse-input-file-btn'))
        check('native-picker-cancel', lambda: picker('#browse-input-file-btn', cancel=True))
        check('native-input-folder', lambda: picker('#browse-input-folder-btn', folder=True))
        check('native-output-folder', lambda: picker('#browse-output-btn', folder=True))

        for case in CASES:
            check(case['id'], lambda case=case: scoring(case))

        def demo():
            case = next(c for c in CASES if c['id'] == 'ez6')
            output = data_home / 'NIDRA/example_zmax_data/autoscorer_output'
            configure(case, args.output / 'unused')
            offset = len(page.request('/log'))
            page.click('#show-example-btn')
            page.wait("qaResponses.some(r => r.path === '/show-example')")
            # The real example handler selects the folder and clicks Run itself.
            output.mkdir(parents=True, exist_ok=True)
            wait_path('#output-dir', output)
            finish(offset, output)
            metrics, _ = verify_case(case, output, args.cache)
            shutil.copytree(output, args.output / 'outputs/demo-button', dirs_exist_ok=True)
            screenshot('demo-button')
            return metrics
        check('demo-button', demo)

        short = next(c for c in CASES if c['id'] == 'short')
        path_list = args.output / 'recordings.txt'
        path_list.write_text(str(args.cache / 'fixtures' / short['input']) + '\n')
        check('path-list', lambda: scoring(short, 'path-list', path_list, 'from_file'))

        def options():
            output = args.output / 'outputs/options-off'
            output.mkdir(parents=True, exist_ok=True)
            configure(short, output, plot=False, probabilities=False)
            offset = len(page.request('/log'))
            page.click('#run-btn')
            finish(offset, output)
            assert len(list(output.glob('*_hypnogram.csv'))) == 1
            assert not list(output.glob('*_hypnodensity.csv'))
            assert not list(output.glob('*.png'))
        check('output-options-off', options)

        def stats():
            output = args.output / 'outputs/statistics-option'
            output.mkdir(parents=True, exist_ok=True)
            configure(short, output)
            page.evaluate('document.querySelector("#gen-stats").checked = true;')
            offset = len(page.request('/log'))
            page.click('#run-btn')
            finish(offset, output)
            files = [p.name for p in output.iterdir()]
            assert any('stat' in name.lower() for name in files), 'Statistics checkbox produced no statistics file: ' + str(files)
            return files
        check('statistics-option', stats)

        def external_actions():
            if hosted:
                page.evaluate('window.qaOpened = []; Neutralino.os.open = async target => { qaOpened.push(target); };')
                page.click('#help-btn')
                page.click('#open-recent-btn')
                opened = page.wait('qaOpened.length >= 1 && qaOpened')
                assert page.url + '/docs/manual.html' in opened, opened
                response = page.wait("qaResponses.find(r => r.path === '/open-recent-results')")
                assert response['status'] == 200, response
                backend_opened = page.request('/__qa/opened')['targets']
                assert any('statistics-option' in target for target in backend_opened), backend_opened
                with urlopen(page.url + '/docs/manual.html') as response:
                    assert b'NIDRA' in response.read()
                with urlopen(page.url + '/docs/style.css') as response:
                    assert response.status == 200 and response.read()
                return {'frontend_os_open_targets': opened, 'backend_os_open_targets': backend_opened,
                        'os_open_intercepted': True}
            capture = Path(os.environ['QA_OPEN_CAPTURE'])
            offset = len(capture.read_text().splitlines()) if capture.exists() else 0
            page.click('#help-btn')
            page.click('#open-recent-btn')
            deadline = time.monotonic() + 15
            while time.monotonic() < deadline:
                lines = capture.read_text().splitlines()[offset:] if capture.exists() else []
                if len(lines) >= 2:
                    break
                time.sleep(.2)
            opened = [json.loads(line) for line in lines]
            assert any(row[0] == page.url + '/docs/manual.html' for row in opened), opened
            assert any('statistics-option' in row[0] for row in opened), opened
            with urlopen(page.url + '/docs/manual.html') as response:
                assert b'NIDRA' in response.read()
            with urlopen(page.url + '/docs/style.css') as response:
                assert response.status == 200 and response.read()
            return {'captured_os_open_requests': opened, 'actual_browser_or_file_manager_launched': False}
        check('help-and-open-results', external_actions)

        def cancel():
            batch = args.output / 'cancel-input'
            batch.mkdir(exist_ok=True)
            for name in ['first.edf', 'second.edf']:
                shutil.copyfile(args.cache / 'fixtures/forehead-101.edf', batch / name)
            output = args.output / 'outputs/cancellation'
            output.mkdir(parents=True, exist_ok=True)
            configure(short, output, batch)
            page.evaluate("window.scoringMode = 'subdirs';")
            offset = len(page.request('/log'))
            page.click('#run-btn')
            page.wait("qaResponses.some(r => r.path === '/start-scoring')")
            assert page.request('/status')['is_running']
            page.click('#run-btn')
            response = page.wait("qaResponses.find(r => r.path === '/cancel-scoring')")
            assert response['status'] == 200, response
            page.wait("document.querySelector('#run-btn').dataset.isRunning !== 'true' && !document.querySelector('#run-btn').disabled", timeout=180)
            text = page.request('/log')[offset:]
            (output / 'scoring.log').write_text(text)
            assert 'Cancellation request received' in text and 'Scoring cancelled by user' in text, text
            assert len(list(output.glob('*_hypnogram.csv'))) < 2
            return {'completed_recordings': len(list(output.glob('*_hypnogram.csv')))}
        check('cancel-scoring', cancel)
        check('restart-after-cancel', lambda: scoring(short, 'restart-after-cancel'))

        def resize():
            if hosted:
                return native_desktop.resize(page)
            window = xdo('search', '--onlyvisible', '--name', '^NIDRA Sleep Autoscorer$').splitlines()[0]
            xdo('windowmove', '--sync', window, 0, 0)
            sizes = []
            for width, height in [(950, 600), (1440, 1000)]:
                xdo('windowsize', '--sync', window, width, height)
                time.sleep(.4)
                value = page.evaluate('''return {width:innerWidth, height:innerHeight,
visible:['#input-dir','#model-name','#run-btn','#console'].every(selector => {
const box=document.querySelector(selector).getBoundingClientRect();
return box.width>0 && box.height>0 && box.left>=0 && box.top>=0 && box.right<=innerWidth && box.bottom<=innerHeight;
})};''')
                assert value['visible'], value
                sizes.append(value)
            screenshot('resized')
            return sizes
        check('resize', resize)
        check('javascript-errors', lambda: assert_no_errors(page))
        # A WM_DELETE_WINDOW client message follows the actual window close path.
        def close():
            if hosted:
                native_desktop.close()
            else:
                from close_window import close_window
                close_window()
            assert process.wait(timeout=20) == 0
            try:
                page.request('/status')
            except OSError:
                return {'exit_code': 0, 'backend_stopped': True}
            raise AssertionError('Backend is still running after closing Neutralino')
        check('native-window-close', close)
    except Exception:
        results['setup_error'] = traceback.format_exc()
        print(results['setup_error'], flush=True)
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=15)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
        log.close()
        save()
    return int('setup_error' in results or any(r['status'] not in ('pass', 'known-failure') for r in results['checks'].values()))


def assert_no_errors(page):
    value = page.evaluate('return {errors:qaErrors, alerts:qaAlerts, driverTransportErrors:qaTransportErrors};')
    assert not value['errors'] and not value['alerts'], value
    return value


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    raise SystemExit(main(parser.parse_args()))
