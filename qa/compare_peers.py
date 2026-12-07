"""Compare matching cases across OS/build peers, without an approved screenshot.

Writes a local HTML/JSON report. Does not call GitHub or alter source artifacts.
"""
import argparse
from collections import Counter
import html
from itertools import combinations
import json
from pathlib import Path

if __package__:
    from .peer_checks import (check_log, compare_logs, compare_outputs, compare_presence,
                             image_presence, normalize_log, read_outputs, PROBABILITY_ATOL)
else:
    from peer_checks import (check_log, compare_logs, compare_outputs, compare_presence,
                            image_presence, normalize_log, read_outputs, PROBABILITY_ATOL)

HERE = Path(__file__).resolve().parent
CHECKS = [('logs', 'Console logs'), ('gui', 'GUI visible'), ('console', 'Console visible'),
          ('figure', 'Figure present'), ('display', 'Displayed text'), ('outputs', 'Stage/probability CSVs')]


def missing(reason):
    return {'status': 'missing', 'issues': [reason]}


def failed(error):
    return {'status': 'fail', 'issues': [str(error)]}


def split_gui(value, console):
    return {'status': value['status'],
            'issues': [s for s in value['issues'] if s.startswith('Console ') == console],
            'regions': {name: v for name, v in value['regions'].items() if (name == 'console') == console}}


def inspect_case(folder, screenshot_folder, case, normalized_dir):
    record = {'checks': {}, 'raw_log': None, 'display_log': None, 'outputs': None}
    name = case['id']
    log = folder / (name + '-scoring.log')
    if log.exists():
        record['raw_log'] = log.read_text(encoding='utf-8')
        normalized = normalize_log(record['raw_log'])
        normalized_dir.mkdir(parents=True, exist_ok=True)
        (normalized_dir / (name + '.txt')).write_text('\n'.join(normalized['lines']) + '\n', encoding='utf-8')
        issues = check_log(normalized, case)
        record['checks']['logs'] = {'status': 'fail' if issues else 'pass', 'issues': issues}
    else:
        record['checks']['logs'] = missing('Scoring log not captured')
    console = folder / (name + '-console.txt')
    if console.exists() and record['raw_log'] is not None:
        record['display_log'] = console.read_text(encoding='utf-8')
        record['checks']['display'] = compare_logs(record['raw_log'], record['display_log'], case)
    else:
        record['checks']['display'] = missing('Rendered console text not captured in this run')
    gui = screenshot_folder / (name + '-gui.png')
    if gui.exists():
        try:
            presence = image_presence(gui, 'gui')
            for key, is_console in [('gui', False), ('console', True)]:
                record['checks'][key] = split_gui(presence, is_console)
                record['checks'][key]['status'] = 'fail' if record['checks'][key]['issues'] else 'pass'
        except Exception as error:
            record['checks']['gui'] = record['checks']['console'] = failed(error)
    else:
        record['checks']['gui'] = record['checks']['console'] = missing('GUI screenshot missing')
    figure = screenshot_folder / (name + '-plot.png')
    if figure.exists():
        try:
            record['checks']['figure'] = image_presence(figure, 'plot')
        except Exception as error:
            record['checks']['figure'] = failed(error)
    else:
        record['checks']['figure'] = missing('Figure missing')
    outputs = folder / 'outputs' / name
    if outputs.exists():
        try:
            record['outputs'] = read_outputs(outputs)
            record['checks']['outputs'] = {'status': 'pass', 'issues': []}
        except Exception as error:
            record['checks']['outputs'] = failed(error)
    else:
        record['checks']['outputs'] = missing('Raw stage/probability CSVs were not retained')
    return record


def compare_case(left, right, case, atol):
    checks = {}
    for key, _ in CHECKS:
        a, b = left['checks'][key], right['checks'][key]
        issues = a['issues'] + b['issues']
        if a['status'] == 'fail' or b['status'] == 'fail':
            checks[key] = {'status': 'fail', 'issues': issues}
        elif a['status'] == 'missing' or b['status'] == 'missing':
            checks[key] = {'status': 'missing', 'issues': sorted(set(issues))}
        elif key == 'logs':
            checks[key] = compare_logs(left['raw_log'], right['raw_log'], case)
        elif key == 'display':
            checks[key] = compare_logs(left['display_log'], right['display_log'], case)
        elif key == 'outputs':
            checks[key] = compare_outputs(left['outputs'], right['outputs'], atol)
        else:
            checks[key] = compare_presence(a, b)
    return checks


def status_cell(values):
    counts = Counter(value['status'] for value in values)
    status = 'fail' if counts['fail'] else ('missing' if counts['missing'] else 'pass')
    label = f"{counts['pass']}/{len(values)}"
    if counts['fail']:
        label += f" · {counts['fail']} failed"
    if counts['missing']:
        label += f" · {counts['missing']} unavailable"
    return status, label


def report_issues(report):
    issues = list(report['source_issues'])
    if report['variants'] < 2 or report['matching_case_pairs'] < 1:
        issues.append('At least two peers are required')
    for case, pairs in report['pairs'].items():
        for pair in pairs:
            for key, check in pair['checks'].items():
                if check['status'] != 'pass':
                    issues.append(f"{case}: {pair['left']} / {pair['right']} / {key}: {check['status']}")
    return issues


def markdown_table(report):
    lines = ['| Case | ' + ' | '.join(label for _, label in CHECKS) + ' |',
             '| :--- | ' + ' | '.join(':---:' for _ in CHECKS) + ' |']
    for case, pairs in report['pairs'].items():
        cells = []
        for key, _ in CHECKS:
            status, label = status_cell([pair['checks'][key] for pair in pairs])
            cells.append({'pass': '🟢', 'fail': '🔴', 'missing': '⚪'}[status] + ' ' + label)
        lines.append('| ' + case + ' | ' + ' | '.join(cells) + ' |')
    return '\n'.join(lines) + '\n'


def html_table(report):
    rows = []
    for case, pairs in report['pairs'].items():
        cells = []
        for key, _ in CHECKS:
            status, label = status_cell([pair['checks'][key] for pair in pairs])
            cells.append(f'<td class="{status}">{html.escape(label)}</td>')
        rows.append('<tr><th>' + html.escape(case) + '</th>' + ''.join(cells) + '</tr>')
    header = ''.join('<th>' + html.escape(label) + '</th>' for _, label in CHECKS)
    return '<table><thead><tr><th>Case</th>' + header + '</tr></thead><tbody>' + ''.join(rows) + '</tbody></table>'


def render(report, output):
    esc = html.escape
    rows, markdown, details = [], [], []
    for case, values in report['pairs'].items():
        cells, text = [], []
        for key, _ in CHECKS:
            status, label = status_cell([pair['checks'][key] for pair in values])
            cells.append(f'<td class="{status}">{esc(label)}</td>')
            text.append({'pass': '🟢', 'fail': '🔴', 'missing': '⚪'}[status] + ' ' + label)
        rows.append('<tr><th>' + esc(case) + '</th>' + ''.join(cells) + '</tr>')
        markdown.append('| ' + case + ' | ' + ' | '.join(text) + ' |')
        pair_rows = []
        for pair in values:
            cells = []
            for key, _ in CHECKS:
                check = pair['checks'][key]
                reason = '; '.join(check['issues']) + ('\n' + check['diff'] if check.get('diff') else '')
                symbol = {'pass': '✓', 'fail': '✗', 'missing': '—'}[check['status']]
                cells.append(f'<td class="{check["status"]}" title="{esc(reason, quote=True)}">{symbol}</td>')
            pair_rows.append('<tr><th>' + esc(pair['left'] + ' ↔ ' + pair['right']) + '</th>' + ''.join(cells) + '</tr>')
        heading = ''.join('<th>' + esc(label) + '</th>' for _, label in CHECKS)
        details.append('<details><summary>' + esc(case) + ': all peer comparisons</summary><div class="scroll"><table><thead><tr><th>Peers</th>' + heading + '</tr></thead><tbody>' + ''.join(pair_rows) + '</tbody></table></div></details>')
    explanation = ('Every matching case is compared across all OS/build pairs. No approved screenshot or majority reference is used. '
                   'Logs preserve message order, channels, recording names, counts, warnings and errors; only paths, durations, separators '
                   'and the explicitly listed NumExpr thread message are normalized. GUI/console visibility and figure output use broad '
                   'region averages and content-presence checks, not trace matching. Missing captures remain unavailable, never green.')
    numeric = ('Direct CSV checks require equal epoch counts, exactly equal stage labels, canonical columns, finite normalized probabilities '
               f'and every probability within absolute tolerance {report["probability_atol"]:.5f} ({report["probability_atol"] * 100:g} percentage points). '
               'Unavailable evidence remains grey and prevents the automatic check from passing.')
    evidence = report['reference_evidence']
    evidence_text = f"Independent regression check: {evidence['exact_stage_matches']}/{evidence['cases']} scoring cases matched their frozen stage labels exactly."
    header = ''.join('<th>' + esc(label) + '</th>' for _, label in CHECKS)
    title = f"{report['variants']} OS/build combinations · {report['matching_case_pairs']} matching-case pairs · {report['cross_platform_pairs']} across distinct OS images"
    css = 'body{font:14px system-ui,sans-serif;max-width:1450px;margin:2rem auto;padding:0 1rem;color:#24292f}h1{font-size:23px}p{line-height:1.55}table{border-collapse:collapse;width:100%;font-size:13px}th,td{text-align:center;padding:.65rem .5rem;border-bottom:1px solid #ddd}th:first-child{text-align:left;font-weight:500}.pass{background:#dff3e5;color:#155d30}.fail{background:#fde2e2;color:#a11b1b}.missing{background:#eef0f3;color:#616b75}details{margin-top:1rem}summary{cursor:pointer}.scroll{overflow:auto}a{color:#235e96}'
    document = '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>NIDRA peer comparison</title><style>' + css + '</style><h1>NIDRA cross-platform comparison</h1><p>' + esc(title) + '</p><p>' + esc(explanation) + '</p><div class="scroll"><table><thead><tr><th>Case</th>' + header + '</tr></thead><tbody>' + ''.join(rows) + '</tbody></table></div><p>' + esc(numeric) + '</p><p>' + esc(evidence_text) + '</p>'
    if report['source_issues']:
        document += '<p class="fail">' + esc('; '.join(report['source_issues'])) + '</p>'
    validation_file = output.parent / 'fault-validation/fault-validation.json'
    if validation_file.exists():
        validation = json.loads(validation_file.read_text())
        document += f'<p>Detector validation: {validation["passed"]}/{validation["total"]} known-good and deliberately damaged examples classified correctly. <a href="../fault-validation/fault-validation.json">Validation details</a>. CSV fault tests use newly retained local output.</p>'
    document += '<p><a href="peer-comparison.json">All measurements and log differences</a> · <a href="normalized-logs/">Normalized logs</a></p>' + ''.join(details) + '</html>'
    (output / 'index.html').write_text(document, encoding='utf-8')
    summary = '# Cross-platform comparison\n\n' + title + '\n\n' + explanation + '\n\n'
    summary += '| Case | ' + ' | '.join(label for _, label in CHECKS) + ' |\n| :--- | ' + ' | '.join(':---:' for _ in CHECKS) + ' |\n' + '\n'.join(markdown)
    summary += '\n\n' + numeric + '\n\n' + evidence_text + '\n'
    (output / 'summary.md').write_text(summary, encoding='utf-8')
    (output / 'README.md').write_text(summary, encoding='utf-8')


def build(artifacts, screenshots, output, platforms=None, atol=PROBABILITY_ATOL):
    output.mkdir(parents=True, exist_ok=True)
    (output / 'normalized-logs').mkdir(exist_ok=True)
    cases = json.loads((HERE / 'cases.json').read_text())
    platforms = platforms or json.loads((HERE / 'platforms.json').read_text())
    variants = [(platform['id'], engine) for platform in platforms
                for engine in (['package', 'installer'] if platform['id'].startswith('windows-') else ['package'])]
    source_issues, sources, records, stored = [], set(), {}, {}
    evidence = {'cases': 0, 'exact_stage_matches': 0}
    for platform, engine in variants:
        identity = platform + '-' + engine
        folder = artifacts / platform / engine
        result = folder / 'results.json'
        if result.exists():
            metadata = json.loads(result.read_text())
            sources.add((metadata.get('commit'), metadata.get('version')))
            for case in cases:
                row = metadata['cases'].get(case['id'], {})
                if row.get('status') != 'pass':
                    source_issues.append('Original scoring case did not pass: ' + identity + '/' + case['id'])
                if 'metrics' in row:
                    evidence['cases'] += 1
                    evidence['exact_stage_matches'] += row['metrics']['stage_agreement'] == 1
        else:
            source_issues.append('Missing platform results: ' + identity)
        records[identity] = {}
        stored[identity] = {}
        for case in cases:
            record = inspect_case(folder, screenshots / identity, case, output / 'normalized-logs' / identity)
            records[identity][case['id']] = record
            stored[identity][case['id']] = record['checks']
    if len(sources) != 1:
        source_issues.append('Results contain missing or mixed source commits/versions')
    pairs = {}
    for case in cases:
        values = []
        for left, right in combinations(records, 2):
            checks = compare_case(records[left][case['id']], records[right][case['id']], case, atol)
            values.append({'left': left, 'right': right,
                           'cross_platform': left.rsplit('-', 1)[0] != right.rsplit('-', 1)[0],
                           'checks': checks})
        pairs[case['id']] = values
        print(case['id'], {key: status_cell([p['checks'][key] for p in values])[1] for key, _ in CHECKS}, flush=True)
    all_pairs = [pair for values in pairs.values() for pair in values]
    report = {'variants': len(variants), 'matching_case_pairs': len(all_pairs),
              'cross_platform_pairs': sum(p['cross_platform'] for p in all_pairs),
              'probability_atol': atol, 'sources': sorted(sources, key=str), 'source_issues': source_issues,
              'reference_evidence': evidence, 'individual_checks': stored, 'pairs': pairs}
    report['complete_and_passed'] = not report_issues(report)
    (output / 'peer-comparison.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    render(report, output)
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--artifacts', type=Path, required=True)
    parser.add_argument('--screenshots', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--probability-atol', type=float, default=PROBABILITY_ATOL)
    args = parser.parse_args()
    if args.probability_atol < 0:
        parser.error('Probability tolerance must be non-negative')
    build(args.artifacts, args.screenshots, args.output, atol=args.probability_atol)
