"""Observe a real installed Nidra/Neutralino launch without scoring or model downloads."""
import importlib.metadata
import json
from pathlib import Path
import sys
import site

from flask import request
from NIDRA.nidra_gui import launcher

output = Path(sys.argv[1])
launcher.nidra_app._startup_check_done = True
app = launcher.nidra_app.app

@app.post('/__compat/loaded')
def loaded():
    value = request.get_json()
    value.update(python=sys.version, executable=sys.executable,
                 module=launcher.__file__, user_site_enabled=site.ENABLE_USER_SITE,
                 import_paths=sys.path,
                 packages={item: importlib.metadata.version(item) for item in
                           ['NIDRA', 'numpy', 'scipy', 'mne', 'matplotlib', 'Flask',
                            'huggingface_hub', 'pydantic-core']})
    temporary = output.with_suffix('.tmp')
    temporary.write_text(json.dumps(value, indent=2) + '\n')
    temporary.replace(output)
    return {'ok': True}

@app.after_request
def observe(response):
    if request.path == '/':
        probe = '''<script>
const compatErrors = [];
window.addEventListener('error', event => compatErrors.push(event.message));
Neutralino.events.on('ready', () => {
    requestAnimationFrame(() => requestAnimationFrame(() => {
        const ids = ['input-dir', 'output-dir', 'data-source', 'model-name', 'run-btn', 'console'];
        const visible = ids.every(id => {
            const node = document.getElementById(id);
            const box = node.getBoundingClientRect();
            return box.width > 0 && box.height > 0 && getComputedStyle(node).visibility !== 'hidden';
        });
        fetch('/__compat/loaded', {method:'POST', headers:{'Content-Type':'application/json'},
            body:JSON.stringify({neutralino:NL_VERSION, client:NL_CVERSION,
                title:document.title, controlsVisible:visible,
                welcome:document.getElementById('console').innerText.includes('Welcome to NIDRA'),
                width:innerWidth, height:innerHeight, userAgent:navigator.userAgent, errors:compatErrors})});
    }));
});
</script>'''
        response.set_data(response.get_data(as_text=True).replace('</body>', probe + '</body>'))
    return response

launcher.main()
