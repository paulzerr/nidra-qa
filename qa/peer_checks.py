"""Deterministic peer checks: meaningful logs, coarse image presence, raw CSVs."""
import csv
import difflib
import re
from pathlib import Path

import numpy as np
from PIL import Image

START = 'Starting new scoring process on python backend...'
PROBABILITY_ATOL = 0.00002


def basename(value):
    return value.strip().replace('\\', '/').rstrip('/').rsplit('/', 1)[-1]


def normalize_log(raw):
    """Keep messages/order/counts/channels; remove only identified variability."""
    raw = re.sub(r'\x1b\[[0-9;]*m', '', raw)
    lines, ignored = [], []
    for line in raw.splitlines():
        line = line.strip()
        if not line or re.fullmatch(r'[-=]{3,}', line):
            continue
        if re.fullmatch(r'NumExpr defaulting to \d+ threads\.', line):
            ignored.append(line)
            continue
        match = re.match(r'^(> |\[\d+/\d+\] Processing: )(.+)$', line)
        if match:
            line = match[1] + '<INPUT>/' + basename(match[2])
        match = re.match(r'^(Results saved to: |All results saved in: )(.+)$', line)
        if match:
            line = match[1] + '<OUTPUT>/' + basename(match[2])
        line = re.sub(r'(>> SUCCESS: Finished scoring .+ in )\d+(?:\.\d+)?( seconds\.)$', r'\1<TIME>\2', line)
        line = re.sub(r'^(Total execution time: )\d+(?:\.\d+)?( seconds\.)$', r'\1<TIME>\2', line)
        lines.append(line)
    return {'lines': lines, 'ignored': ignored}


def check_log(normalized, case):
    lines = normalized['lines']
    text = '\n'.join(lines)
    filename = basename(case['input'])
    required = [START, 'The following 1 recordings will be scored:',
                '[1/1] Processing: <INPUT>/' + filename,
                'Scoring complete. Making graph...',
                '>> SUCCESS: Finished scoring ' + filename + ' in <TIME> seconds.',
                'PROCESSING COMPLETE', '1 of 1 recording(s) processed successfully.']
    issues = ['Missing log message: ' + item for item in required if item not in lines]
    if not any(line.startswith(('Channels selected for scoring:', 'Using channel ')) for line in lines):
        issues.append('Missing channel-selection message')
    if case['type'] == 'psg' and not any(line.startswith('Predicting on group ') for line in lines):
        issues.append('Missing prediction-group message')
    if re.search(r'\b(traceback|failed|exception|cancelled|error)\b', text, re.I):
        issues.append('Error/failure/cancellation text present')
    return issues


def compare_logs(left, right, case):
    a, b = normalize_log(left), normalize_log(right)
    issues = check_log(a, case) + check_log(b, case)
    same = a['lines'] == b['lines']
    return {'status': 'pass' if same and not issues else 'fail',
            'identical_after_normalization': same, 'issues': issues,
            'ignored': [a['ignored'], b['ignored']],
            'diff': '\n'.join(difflib.unified_diff(a['lines'], b['lines'], fromfile='left', tofile='right', lineterm=''))}


def region_features(data, bounds):
    height, width = data.shape[:2]
    x0, y0, x1, y1 = bounds
    part = data[int(y0 * height):int(y1 * height), int(x0 * width):int(x1 * width)]
    light = part.astype(np.float32).mean(axis=2) / 255
    chroma = (part.max(axis=2) - part.min(axis=2)) / 255
    blue = (part[:, :, 0] < 80) & (part[:, :, 1] > 65) & (part[:, :, 2] > 90)
    return {'mean_rgb': (part.mean(axis=(0, 1)) / 255).tolist(),
            'std_light': float(light.std()), 'ink_fraction': float((light < .82).mean()),
            'bright_fraction': float((light > .60).mean()),
            'dark_fraction': float((light < .30).mean()),
            'color_fraction': float((chroma > .15).mean()),
            'blue_fraction': float(blue.mean())}


def image_presence(path, kind):
    with Image.open(path) as image:
        data = np.asarray(image.convert('RGB'))
    height, width = data.shape[:2]
    issues = []
    if kind == 'gui':
        regions = {'inputs': (.04, .04, .48, .31), 'model': (.04, .34, .48, .43),
                   'options': (.04, .47, .48, .62), 'run_button': (.04, .87, .48, .95),
                   'console': (.52, .04, .96, .96)}
        if width < 800 or height < 600:
            issues.append('GUI image is too small')
    else:
        regions = {'probabilities': (.055, .03, .98, .20),
                   'hypnogram': (.055, .27, .98, .43),
                   'signal_1': (.055, .51, .98, .67), 'signal_2': (.055, .75, .98, .91)}
        if width < 500 or height < 200:
            issues.append('Figure is too small')
    values = {name: region_features(data, bounds) for name, bounds in regions.items()}
    for name, value in values.items():
        if kind == 'gui' and name == 'console':
            if not (.60 < value['dark_fraction'] < .999 and .003 < value['bright_fraction'] < .35):
                issues.append('Console background or visible text is missing')
        elif kind == 'gui' and name == 'run_button':
            if value['blue_fraction'] < .15:
                issues.append('Run button is missing or not visibly enabled')
        elif kind == 'gui':
            if not (.002 < value['ink_fraction'] < .25 and value['std_light'] > .02):
                issues.append('GUI controls missing in region: ' + name)
        elif value['ink_fraction'] < .005 or (value['std_light'] < .005 and value['color_fraction'] < .05):
            issues.append('Figure content missing in region: ' + name)
    return {'status': 'pass' if not issues else 'fail', 'issues': issues,
            'size': [width, height], 'regions': values}


def compare_presence(left, right):
    issues = left['issues'] + right['issues']
    maximum = 0.
    for name, a in left['regions'].items():
        b = right['regions'][name]
        mean_error = float(np.max(np.abs(np.array(a['mean_rgb']) - b['mean_rgb'])))
        maximum = max(maximum, mean_error)
        if mean_error > .12 or abs(a['std_light'] - b['std_light']) > .15:
            issues.append('Large appearance change in region: ' + name)
    return {'status': 'pass' if not issues else 'fail', 'issues': issues,
            'max_region_mean_channel_difference': maximum}


def read_outputs(folder):
    stage_files = list(Path(folder).glob('*_hypnogram.csv'))
    probability_files = list(Path(folder).glob('*_hypnodensity.csv'))
    if len(stage_files) != 1 or len(probability_files) != 1:
        raise ValueError('Expected exactly one stage CSV and one probability CSV')
    stages = np.atleast_1d(np.loadtxt(stage_files[0], delimiter=',', skiprows=1))
    table = np.atleast_2d(np.loadtxt(probability_files[0], delimiter=',', skiprows=1))
    with probability_files[0].open() as stream:
        header = [item.strip() for item in next(csv.reader(stream))]
    assert header == ['Epoch', 'Wake', 'N1', 'N2', 'N3', 'REM', 'Art'], 'Unexpected probability columns'
    assert stages.ndim == 1 and len(stages) > 0 and table.shape == (len(stages), 7), 'Truncated or malformed output'
    np.testing.assert_array_equal(table[:, 0], np.arange(len(stages)))
    assert np.isfinite(table).all() and np.isfinite(stages).all(), 'Non-finite output'
    probabilities = table[:, 1:]
    assert probabilities.min() >= 0 and probabilities.max() <= 1, 'Probabilities outside [0,1]'
    np.testing.assert_allclose(probabilities.sum(axis=1), 1, rtol=0, atol=1e-4)
    np.testing.assert_array_equal(stages, np.array([0, 1, 2, 3, 5, 6])[probabilities.argmax(axis=1)])
    return {'stages': stages, 'probabilities': probabilities, 'header': header}


def compare_outputs(left, right, atol=PROBABILITY_ATOL):
    issues = []
    if not all(np.isfinite(value[field]).all() for value in [left, right] for field in ['stages', 'probabilities']):
        return {'status': 'fail', 'issues': ['Non-finite stages or probabilities']}
    same_shape = left['probabilities'].shape == right['probabilities'].shape and left['stages'].shape == right['stages'].shape
    if not same_shape:
        return {'status': 'fail', 'issues': ['Different epoch counts or probability shapes']}
    if left['header'] != right['header']:
        issues.append('Different probability column headers')
    mismatch = np.flatnonzero(left['stages'] != right['stages'])
    error = np.abs(left['probabilities'] - right['probabilities'])
    maximum = float(error.max())
    if len(mismatch):
        issues.append(f'{len(mismatch)} stage labels differ')
    if maximum > atol:
        issues.append(f'Probability difference {maximum:.8g} exceeds {atol:g}')
    return {'status': 'pass' if not issues else 'fail', 'issues': issues,
            'epochs': len(left['stages']), 'different_stage_epochs': mismatch.tolist(),
            'max_probability_difference': maximum, 'probability_atol': atol}
