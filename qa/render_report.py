"""Make one concise, browsable report, including missing and failed test jobs."""
import argparse
import datetime
import html
import json
import os
from pathlib import Path
import shutil

HERE = Path(__file__).resolve().parent
GROUPS = [('install', 'Install'), ('psg', 'PSG'), ('psg-eeg', 'EEG only'),
          ('ez6', 'ez6'), ('ez6moe', 'ez6moe'), ('edges', 'Short / boundary / tail'), ('help', 'Help')]


def build(inputs, output, platforms=None):
    platforms = platforms or json.loads((HERE / 'platforms.json').read_text())
    output = Path(output)
    latest = output / 'latest'
    latest.mkdir(parents=True, exist_ok=True)
    all_results = {}
    for path in Path(inputs).glob('**/results.json'):
        value = json.loads(path.read_text(encoding='utf-8'))
        all_results[(value['platform'], value['engine'])] = (value, path.parent)
    rows, galleries, details = [], [], []
    markdown_rows, markdown_failures = [], []
    counts = {'pass': 0, 'fail': 0, 'not-run': 0}
    escape = html.escape
    for target in platforms:
        engines = ['package', 'installer'] if target['id'].startswith('windows-') else ['package']
        for engine in engines:
            key = (target['id'], engine)
            result, folder = all_results.get(key, ({'platform': target['id'], 'engine': engine,
                'name': target['name'], 'install': {'status': 'fail', 'reason': 'No test results: job failed or did not run'},
                'cases': {}}, None))
            details.append(result)
            if result['install']['status'] != 'pass' and not result['cases']:
                result['install']['status'] = 'fail'
            identity = target['id'] + '-' + engine
            copied = {}
            if folder:
                for image in folder.glob('screenshots/*.png'):
                    destination = latest / 'screenshots' / identity / image.name
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(image, destination)
                    copied[image.relative_to(folder).as_posix()] = destination.relative_to(latest).as_posix()
            cells = []
            markdown_cells = []
            for group, label in GROUPS:
                items = [result['install']] if group == 'install' else [result['cases'].get(name, {'status': 'not-run', 'reason': 'Not run'})
                    for name in (['short', 'boundary', 'tail'] if group == 'edges' else [group])]
                statuses = [item['status'] for item in items]
                status = 'pass' if all(s == 'pass' for s in statuses) else ('fail' if 'fail' in statuses else 'not-run')
                counts[status] += 1
                title = ' | '.join(str(item.get('reason', '')) for item in items)
                for item in items:
                    human = item.get('metrics', {}).get('human')
                    if human:
                        title += f" | Human labels: accuracy {human['accuracy']:.1%}, κ {human['kappa']:.3f}"
                symbol = {'pass': '✓', 'fail': '✗', 'not-run': '—'}[status]
                icon = {'pass': '🟢', 'fail': '🔴', 'not-run': '⚪'}[status]
                folder_link = 'latest/screenshots/' + identity
                markdown_cells.append(f'[{icon}]({folder_link})' if copied else icon)
                if status == 'fail':
                    reason = title.replace('|', '/').replace('\n', ' ')[:350]
                    markdown_failures.append(f'- **{escape(target["name"])} / {engine} / {label}:** {escape(reason)}')
                cells.append(f'<td class="{status}" title="{escape(title, quote=True)}"><a href="#{identity}" aria-label="{escape(label)}: {status}">{symbol}</a></td>')
            markdown_rows.append('| ' + target['name'] + ' / ' + engine + ' | ' + ' | '.join(markdown_cells) + ' |')
            rows.append('<tr><th>' + escape(target['name']) + '<small>' + engine + '</small></th>' + ''.join(cells) + '</tr>')
            images = []
            for case, item in result['cases'].items():
                for image in item.get('images', []):
                    if image in copied:
                        link = escape(copied[image], quote=True)
                        caption = escape(case + ' · ' + item['status'])
                        images.append(f'<a href="{link}"><img loading="lazy" src="{link}" alt="{caption}"><span>{caption}</span></a>')
            failures = [item.get('reason', 'Failed') for item in [result['install'], *result['cases'].values()] if item['status'] != 'pass']
            reason = '<p class="reason">' + '<br>'.join(escape(str(s)) for s in failures) + '</p>' if failures else ''
            galleries.append(f'<details id="{identity}"><summary>{escape(target["name"])} · {engine} · screenshots / details</summary>{reason}<div class="gallery">' + ''.join(images) + '</div></details>')
    metadata = next(iter(all_results.values()), ({}, None))[0]
    version = escape(metadata.get('version', os.environ.get('QA_VERSION', 'unknown')))
    commit = escape(metadata.get('commit', os.environ.get('QA_SOURCE_SHA', os.environ.get('GITHUB_SHA', '')))[:8])
    date = datetime.datetime.now(datetime.timezone.utc).strftime('%d %b %Y %H:%M UTC')
    run_url = escape(os.environ.get('QA_RUN_URL', metadata.get('run_url', '')), quote=True)
    heading = f'{version} · {commit} · {date}'
    table_header = ''.join('<th>' + escape(label) + '</th>' for _, label in GROUPS)
    css = '''body{font:15px system-ui,sans-serif;max-width:1180px;margin:2rem auto;padding:0 1rem;color:#20242a}h1{font-size:1.35rem;margin:0 0 .4rem}p{margin:.5rem 0 1rem}table{border-collapse:collapse;width:100%;font-size:14px}th,td{padding:.55rem;border-bottom:1px solid #ddd;text-align:center}th:first-child{text-align:left;font-weight:500;white-space:nowrap}small{display:block;color:#656d76;font-size:12px}td a{display:block;color:inherit;text-decoration:none;font-weight:700}td.pass{background:#dff3e5;color:#155d30}td.fail{background:#fde2e2;color:#a11b1b}td.not-run{background:#eef0f3;color:#616b75}.scroll{overflow-x:auto}.legend{font-size:13px;color:#58606b}details{margin:.8rem 0}summary{cursor:pointer}.gallery{display:flex;flex-wrap:wrap;gap:12px}.gallery a{width:260px;max-width:100%;font-size:12px}.gallery img{width:100%;max-height:200px;object-fit:contain;object-position:top;border:1px solid #ddd}.gallery span{display:block}.reason{white-space:pre-wrap;overflow-wrap:anywhere;font-size:13px;color:#8b1c1c}a{color:#235e96}'''
    document = f'<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>NIDRA test report</title><style>{css}</style><h1>NIDRA tests</h1><p>{heading} · <a href="{run_url}">Actions run</a></p><div class="scroll"><table><thead><tr><th>Platform</th>{table_header}</tr></thead><tbody>' + ''.join(rows) + '</tbody></table></div>'
    document += '<p class="legend">✓ Passed · ✗ Failed · — Not run. Click a cell for screenshots; hover for the result. PSG includes human-label comparisons. Forehead checks use frozen v0.2.3 regression outputs, not human annotations.</p>'
    document += '<p class="legend">Windows 11 runs x64 applications on ARM64. Installer checks execute the real extractor and frozen app with Python removed from its PATH; native dialog clicking and desktop-session validation are not included. <a href="results.json">Machine-readable results</a></p>'
    document += ''.join(galleries) + '</html>'
    (latest / 'index.html').write_text(document, encoding='utf-8')
    (latest / 'results.json').write_text(json.dumps({'counts': counts, 'results': details}, indent=2) + '\n', encoding='utf-8')
    markdown = '# NIDRA tests\n\n' + heading + f' · [Actions run]({run_url})\n\n'
    markdown += '| Platform / build | ' + ' | '.join(label for _, label in GROUPS) + ' |\n'
    markdown += '| :--- | ' + ' | '.join(':---:' for _ in GROUPS) + ' |\n'
    markdown += '\n'.join(markdown_rows) + '\n\n🟢 Passed · 🔴 Failed · ⚪ Not run. Click a result for its screenshot folder.\n\n'
    markdown += 'PSG checks include human labels; forehead checks use frozen v0.2.3 regression outputs. Windows 11 uses x64 emulation on ARM64. Native installer-dialog clicking is not covered.\n'
    if markdown_failures:
        markdown += '\n<details><summary>Failures</summary>\n\n' + '\n'.join(markdown_failures) + '\n\n</details>\n'
    (output / 'README.md').write_text(markdown, encoding='utf-8')
    # Run after copying screenshots so the peer checker uses the same published
    # images. Always publish diagnostics, even if a peer is missing or failed.
    if __package__:
        from .compare_peers import build as compare_peers, markdown_table, html_table
    else:
        from compare_peers import build as compare_peers, markdown_table, html_table
    peer = compare_peers(Path(inputs), latest / 'screenshots', latest / 'peers', platforms)
    label = '🟢 Passed' if peer['complete_and_passed'] else '🔴 Failed or incomplete'
    markdown += '\n## Cross-platform checks\n\n' + label + '\n\n' + markdown_table(peer)
    markdown += '\n[Pair details and normalized logs](latest/peers/README.md) · [Retained evidence](latest/evidence)\n'
    (output / 'README.md').write_text(markdown, encoding='utf-8')
    peer_html = '<h2>Cross-platform checks</h2><p>' + escape(label) + '</p><div class="scroll">' + html_table(peer) + '</div><p><a href="peers/index.html">Pair details and logs</a></p>'
    document = document.replace('</html>', peer_html + '</html>')
    document = document.replace('td.not-run{', 'td.missing{background:#eef0f3;color:#616b75}td.not-run{')
    (latest / 'index.html').write_text(document, encoding='utf-8')
    (latest / 'evidence').mkdir(exist_ok=True)
    for (platform, engine), (_, folder) in all_results.items():
        destination = latest / 'evidence' / platform / engine
        destination.mkdir(parents=True, exist_ok=True)
        for pattern in ['results.json', '*.log', '*-console.txt']:
            for source in folder.glob(pattern):
                shutil.copyfile(source, destination / source.name)
        if (folder / 'outputs').exists():
            shutil.copytree(folder / 'outputs', destination / 'outputs', dirs_exist_ok=True)
    (output / 'index.html').write_text('<!doctype html><meta http-equiv="refresh" content="0;url=latest/"><a href="latest/">Latest NIDRA test report</a>', encoding='utf-8')
    return counts


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--inputs', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    print(build(args.inputs, args.output))
