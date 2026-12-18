"""Run extended checks without access to the user's display or desktop session."""
import argparse
import json
import os
from pathlib import Path
import select
import signal
import subprocess
import sys

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
ROOT = REPO / '.qa/extended-compat'
TOOLS = ROOT / 'tools/root/usr'


def run(method, version, label, cache):
    python = REPO / '.qa/python-compat/envs' / method / version / 'bin/python'
    assert python.is_file(), python
    output = ROOT / 'results' / (label or (method + '-' + version))
    output.mkdir(parents=True, exist_ok=True)
    assert not (output / 'results.json').exists(), 'Use a new label to preserve previous results'
    for folder in ['runtime', 'tmp', 'data', 'cache', 'config', 'shim']:
        (output / folder).mkdir(exist_ok=True)
    (output / 'runtime').chmod(0o700)
    opener = output / 'shim/xdg-open'
    opener.write_text('''#!/usr/bin/python3
import json, os, sys
with open(os.environ['QA_OPEN_CAPTURE'], 'a') as stream:
    stream.write(json.dumps(sys.argv[1:]) + '\\n')
''')
    opener.chmod(0o755)
    read_fd, write_fd = os.pipe()
    with (output / 'xvfb.log').open('w') as stream:
        display = subprocess.Popen([str(TOOLS / 'bin/Xvfb'), '-displayfd', str(write_fd),
                                    '-screen', '0', '1600x1100x24', '-nolisten', 'tcp', '-ac'],
                                   pass_fds=(write_fd,), stdout=stream, stderr=subprocess.STDOUT)
    os.close(write_fd)
    process = None
    try:
        assert select.select([read_fd], [], [], 15)[0], 'Virtual display did not start'
        number = os.read(read_fd, 100).decode().strip()
        assert number.isdecimal(), number
        virtual = ':' + number
        assert virtual != os.environ.get('DISPLAY'), 'Refusing to use the desktop display'
        env = os.environ.copy()
        for key in ['WAYLAND_DISPLAY', 'DBUS_SESSION_BUS_ADDRESS', 'DBUS_SESSION_BUS_PID',
                    'DBUS_STARTER_ADDRESS', 'DBUS_STARTER_BUS_TYPE', 'PYTHONPATH', 'PYTHONHOME',
                    'XAUTHORITY', 'SESSION_MANAGER', 'XDG_CURRENT_DESKTOP', 'DESKTOP_SESSION',
                    'KDE_FULL_SESSION', 'KDE_SESSION_VERSION']:
            env.pop(key, None)
        env.update(DISPLAY=virtual, QA_VIRTUAL_DISPLAY=virtual, GDK_BACKEND='x11',
                   XDG_RUNTIME_DIR=str(output / 'runtime'), XDG_DATA_HOME=str(output / 'data'),
                   XDG_CACHE_HOME=str(output / 'cache'), XDG_CONFIG_HOME=str(output / 'config'),
                   TMPDIR=str(output / 'tmp'), PYTHONNOUSERSITE='1', GTK_USE_PORTAL='0',
                   NO_AT_BRIDGE='1', LIBGL_ALWAYS_SOFTWARE='1',
                   WEBKIT_DISABLE_DMABUF_RENDERER='1', HF_HUB_OFFLINE='1',
                   OMP_NUM_THREADS='2', OPENBLAS_NUM_THREADS='2', MKL_NUM_THREADS='2',
                   NUMEXPR_NUM_THREADS='2', MPLBACKEND='Agg',
                   LD_LIBRARY_PATH=str(TOOLS / 'lib/x86_64-linux-gnu'),
                   PATH=str(output / 'shim') + os.pathsep + os.environ['PATH'],
                   QA_OPEN_CAPTURE=str(output / 'os-open.jsonl'), BROWSER=str(opener))
        cpus = sorted(os.sched_getaffinity(0))[-2:]
        command = ['/usr/bin/nice', '-n', '10', '/usr/bin/taskset', '-c', ','.join(map(str, cpus)),
                   '/usr/bin/dbus-run-session', '--', str(python), str(HERE / 'extended.py'),
                   '--cache', str(Path(cache).resolve()), '--output', str(output)]
        (output / 'isolation.json').write_text(json.dumps({
            'display': virtual, 'wayland_access': False, 'private_dbus': True,
            'os_open': 'captured by local shim', 'cpus': cpus, 'nice': 10,
            'command': command}, indent=2) + '\n')
        with (output / 'driver.log').open('w') as stream:
            process = subprocess.Popen(command, env=env, cwd=output, stdout=stream,
                                       stderr=subprocess.STDOUT, start_new_session=True)
            print('Started', method, version, 'on invisible display', virtual, 'PID', process.pid, flush=True)
            status = process.wait(timeout=1200)
            print('Finished', method, version, 'exit', status, flush=True)
            return status
    finally:
        os.close(read_fd)
        if process:
            try:
                os.killpg(process.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
        display.terminate()
        display.wait(timeout=10)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--method', choices=['pip', 'uv', 'conda'], default='pip')
    parser.add_argument('--versions', nargs='+', default=['3.10', '3.11', '3.12', '3.13', '3.14'])
    parser.add_argument('--label')
    parser.add_argument('--cache', default='/home/rainfern/ALL_PROJECTS/2026_NIDRA/.qa/cache')
    args = parser.parse_args()
    assert not args.label or len(args.versions) == 1
    statuses = [run(args.method, version, args.label, args.cache) for version in args.versions]
    sys.exit(int(any(statuses)))
