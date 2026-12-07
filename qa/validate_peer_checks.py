"""Exercise the detector using real saved images/logs and retained local CSVs."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from peer_checks import (compare_logs, compare_outputs, compare_presence,
                         image_presence, read_outputs)


def build(artifacts, screenshots, numeric_output, output):
    output.mkdir(parents=True, exist_ok=True)
    cases = json.loads((Path(__file__).parent / 'cases.json').read_text())
    case = next(row for row in cases if row['id'] == 'psg')
    a = 'ubuntu-oldest-package'
    b = 'windows-server-oldest-installer'
    left_log = (artifacts / 'ubuntu-oldest/package/psg-scoring.log').read_text()
    right_log = (artifacts / 'windows-server-oldest/installer/psg-scoring.log').read_text()
    checks = []

    def record(name, result, expected):
        checks.append({'name': name, 'expected': expected, 'observed': result['status'],
                       'passed': result['status'] == expected, 'result': result})

    record('Actual Linux/Windows console logs', compare_logs(left_log, right_log, case), 'pass')
    changes = {
        'Removed success summary': right_log.replace('PROCESSING COMPLETE', ''),
        'Wrong channel': right_log.replace('EOG horizontal', 'Wrong channel'),
        'Added error': right_log + '\nTraceback: unexpected scoring failure\n',
        'Failed recording count': right_log.replace('1 of 1 recording(s)', '0 of 1 recording(s)'),
    }
    for name, text in changes.items():
        record(name, compare_logs(left_log, text, case), 'fail')
    both_bad = changes['Removed success summary']
    record('Both peers lack success summary', compare_logs(both_bad, both_bad, case), 'fail')

    for kind in ['gui', 'plot']:
        good = image_presence(screenshots / a / ('psg-' + kind + '.png'), kind)
        actual = image_presence(screenshots / b / ('psg-' + kind + '.png'), kind)
        record('Actual Linux/Windows ' + kind + ' presence', compare_presence(good, actual), 'pass')
        edits = [('Erased GUI controls', (.025, .025, .50, .975), 'white'),
                 ('Erased console', (.50, .025, .975, .975), (42, 42, 42))] if kind == 'gui' else [
                     ('Blank figure', (0, 0, 1, 1), 'white'),
                     ('Missing lower figure panel', (.055, .75, .98, .91), 'white')]
        for index, (name, bounds, color) in enumerate(edits):
            with Image.open(screenshots / b / ('psg-' + kind + '.png')) as original:
                image = original.convert('RGB')
            width, height = image.size
            rectangle = [int(value * (width if i % 2 == 0 else height)) for i, value in enumerate(bounds)]
            ImageDraw.Draw(image).rectangle(rectangle, fill=color)
            path = output / (kind + '-' + str(index) + '.png')
            image.save(path)
            bad = image_presence(path, kind)
            record(name, compare_presence(good, bad), 'fail')
            record('Both peers: ' + name.lower(), compare_presence(bad, bad), 'fail')

    source = read_outputs(numeric_output)

    def copy_output():
        return {key: value.copy() for key, value in source.items()}

    record('Actual retained CSVs compare with themselves', compare_outputs(source, source), 'pass')
    bad = copy_output()
    bad['stages'][0] = 2 if bad['stages'][0] != 2 else 3
    record('One changed stage', compare_outputs(source, bad), 'fail')
    bad = copy_output()
    bad['stages'] = bad['stages'][:-1]
    bad['probabilities'] = bad['probabilities'][:-1]
    record('Truncated recording', compare_outputs(source, bad), 'fail')
    bad = copy_output()
    bad['probabilities'][0, 0] = np.nan
    record('NaN probability', compare_outputs(source, bad), 'fail')
    top = int(source['probabilities'][0].argmax())
    other = (top + 1) % source['probabilities'].shape[1]
    for amount, expected in [(0.000001, 'pass'), (.01, 'fail')]:
        bad = copy_output()
        bad['probabilities'][0, top] -= amount
        bad['probabilities'][0, other] += amount
        record('Probability change ' + str(amount), compare_outputs(source, bad), expected)
    result = {'passed': sum(row['passed'] for row in checks), 'total': len(checks),
              'note': 'Image/log checks use original cloud Linux and Windows results. CSV fault checks use newly retained local output, not missing cloud CSVs.',
              'checks': checks}
    (output / 'fault-validation.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({key: value for key, value in result.items() if key != 'checks'}, indent=2))
    assert result['passed'] == result['total'], 'A known-good or deliberately damaged example was misclassified'
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--artifacts', type=Path, required=True)
    parser.add_argument('--screenshots', type=Path, required=True)
    parser.add_argument('--numeric-output', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    build(args.artifacts, args.screenshots, args.numeric_output, args.output)
