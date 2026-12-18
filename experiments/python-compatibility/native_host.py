"""Add a local test driver to the installed app, then launch real Neutralino."""
import os
import queue
import sys

from flask import request
from NIDRA.nidra_gui import launcher

if sys.platform.startswith('linux'):
    assert os.environ['DISPLAY'] == os.environ['QA_VIRTUAL_DISPLAY']
    assert not os.environ.get('WAYLAND_DISPLAY')
    assert os.environ.get('DBUS_SESSION_BUS_ADDRESS')
commands = queue.Queue()
answers = {}
driver_state = {'polls': 0, 'answers': 0}
active_command = None
app = launcher.nidra_app.app
opened = []
if os.environ.get('QA_CAPTURE_OS_OPEN') == '1':
    if sys.platform == 'win32':
        launcher.nidra_app.os.startfile = lambda path: opened.append(str(path))
    elif sys.platform == 'darwin':
        original_run = launcher.nidra_app.subprocess.run

        def capture_open(arguments, *args, **kwargs):
            if arguments[0] == 'open':
                opened.append(str(arguments[1]))
                return launcher.subprocess.CompletedProcess(arguments, 0)
            return original_run(arguments, *args, **kwargs)

        launcher.nidra_app.subprocess.run = capture_open


@app.get('/__qa/opened')
def opened_targets():
    return {'targets': opened}


@app.post('/__qa/command')
def command():
    commands.put(request.json)
    return {'ok': True}


@app.get('/__qa/next')
def next_command():
    global active_command
    driver_state['polls'] += 1
    if active_command:
        return active_command
    try:
        active_command = commands.get_nowait()
        return active_command
    except queue.Empty:
        return {'idle': True}


@app.post('/__qa/answer')
def answer():
    global active_command
    driver_state['answers'] += 1
    driver_state['last_answer'] = request.json['id']
    answers[request.json['id']] = request.json
    if active_command and active_command['id'] == request.json['id']:
        active_command = None
    return {'ok': True}


@app.get('/__qa/answer/<identifier>')
def get_answer(identifier):
    return answers.pop(identifier, {'pending': True})


@app.get('/__qa/diagnostics')
def diagnostics():
    return {**driver_state, 'queued': commands.qsize()}


@app.get('/__qa/runtime')
def runtime():
    import importlib.metadata as metadata
    import site
    return {'module': launcher.__file__, 'python': sys.version,
            'display': os.environ.get('DISPLAY'), 'user_site': site.ENABLE_USER_SITE,
            'packages': {d.metadata['Name'].lower().replace('_', '-'): d.version
                         for d in metadata.distributions()}}


@app.after_request
def inject_driver(response):
    if request.path == '/':
        script = '''<script>
window.qaErrors = [];
window.qaAlerts = [];
window.qaResponses = [];
window.qaTransportErrors = [];
window.alert = message => qaAlerts.push(String(message));
window.addEventListener('error', event => qaErrors.push(event.message));
window.addEventListener('unhandledrejection', event => qaErrors.push(String(event.reason)));
const qaFetch = window.fetch.bind(window);
window.fetch = async (...args) => {
    const response = await qaFetch(...args);
    if (['/start-scoring', '/cancel-scoring', '/get-channels', '/show-example',
         '/open-recent-results'].includes(args[0])) {
        qaResponses.push({path:args[0], status:response.status, body:await response.clone().json()});
    }
    return response;
};
Neutralino.events.on('ready', async () => {
    window.qaReady = true;
    let pendingAnswer = null;
    while (true) {
      try {
       if (!pendingAnswer) {
        const command = await (await qaFetch('/__qa/next', {signal:AbortSignal.timeout(5000)})).json();
        if (command.id) {
            let result;
            try {
                const AsyncFunction = Object.getPrototypeOf(async function(){}).constructor;
                result = {id:command.id, value:await new AsyncFunction(command.code)()};
            } catch (error) {
                result = {id:command.id, error:String(error), stack:error.stack};
            }
            pendingAnswer = result;
        }
       }
       if (pendingAnswer) {
         await qaFetch('/__qa/answer', {method:'POST', headers:{'Content-Type':'application/json'},
             signal:AbortSignal.timeout(5000), body:JSON.stringify(pendingAnswer)});
         pendingAnswer = null;
       }
      } catch (error) {
        qaTransportErrors.push(String(error));
      }
        await new Promise(resolve => setTimeout(resolve, 50));
    }
});
</script>'''
        response.set_data(response.get_data(as_text=True).replace('</body>', script + '</body>'))
    return response


if __name__ == '__main__':
    launcher.main()
