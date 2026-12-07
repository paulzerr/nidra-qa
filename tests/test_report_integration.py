import json
from pathlib import Path
import tempfile
import unittest

from PIL import Image, ImageDraw

from qa.compare_peers import report_issues
from qa.render_report import build


class CompleteReportTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.inputs = self.root / 'inputs'
        self.output = self.root / 'report'
        self.platforms = [{'id': 'test-a', 'name': 'Synthetic A'}, {'id': 'test-b', 'name': 'Synthetic B'}]
        self.cases = json.loads((Path(__file__).parents[1] / 'qa/cases.json').read_text())
        gui = Image.new('RGB', (1440, 1000), (250, 250, 250))
        draw = ImageDraw.Draw(gui)
        for box in [(65, 65, 250, 80), (65, 360, 250, 375), (65, 500, 250, 515)]:
            draw.rectangle(box, fill=(30, 30, 30))
        draw.rectangle((60, 875, 690, 945), fill=(0, 122, 160))
        draw.rectangle((720, 25, 1400, 975), fill=(42, 42, 42))
        for y in range(60, 700, 35):
            draw.rectangle((770, y, 1250, y + 3), fill=(230, 230, 230))
        plot = Image.new('RGB', (1000, 500), (240, 240, 240))
        draw = ImageDraw.Draw(plot)
        for x in range(60, 950, 30):
            draw.rectangle((x, 15, x + 12, 470), fill=(20, 120, 190))
        for platform in self.platforms:
            folder = self.inputs / platform['id'] / 'package'
            images = folder / 'screenshots'
            images.mkdir(parents=True)
            metadata = {'platform': platform['id'], 'engine': 'package', 'name': platform['name'],
                        'commit': 'a' * 40, 'version': '0.9.8.dev123001',
                        'install': {'status': 'pass', 'reason': 'Synthetic integration fixture'}, 'cases': {}}
            for case in self.cases:
                name = case['id']
                filename = Path(case['input']).name
                log = ('Starting new scoring process on python backend...\n'
                       'The following 1 recordings will be scored:\n'
                       f' > /fixture/{filename}\n[1/1] Processing: /fixture/{filename}\n'
                       "Channels selected for scoring: ['EEG', 'EOG']\n"
                       "Predicting on group 1/1: ['EEG', 'EOG']\n"
                       'Scoring complete. Making graph...\n'
                       f'>> SUCCESS: Finished scoring {filename} in 1.00 seconds.\n'
                       'PROCESSING COMPLETE\n1 of 1 recording(s) processed successfully.\n')
                (folder / (name + '-scoring.log')).write_text(log)
                (folder / (name + '-console.txt')).write_text(log)
                csv = folder / 'outputs' / name
                csv.mkdir(parents=True)
                (csv / 'night_hypnogram.csv').write_text('sleep_stage\n0\n5\n')
                (csv / 'night_hypnodensity.csv').write_text('Epoch,Wake,N1,N2,N3,REM,Art\n0,.9,.02,.02,.02,.02,.02\n1,.02,.02,.02,.02,.9,.02\n')
                gui.save(images / (name + '-gui.png'))
                plot.save(images / (name + '-plot.png'))
                metadata['cases'][name] = {'status': 'pass', 'images': [f'screenshots/{name}-gui.png', f'screenshots/{name}-plot.png'],
                                           'metrics': {'stage_agreement': 1}}
            metadata['cases']['help'] = {'status': 'pass', 'images': []}
            (folder / 'results.json').write_text(json.dumps(metadata))

    def generate(self):
        build(self.inputs, self.output, self.platforms)
        return json.loads((self.output / 'latest/peers/peer-comparison.json').read_text())

    def test_complete_peer_checks_are_in_readme_and_evidence_is_published(self):
        report = self.generate()
        self.assertEqual(report_issues(report), [])
        self.assertTrue(report['complete_and_passed'])
        self.assertIn('Cross-platform checks', (self.output / 'README.md').read_text())
        self.assertIn('🟢 Passed', (self.output / 'README.md').read_text())
        self.assertTrue((self.output / 'latest/evidence/test-a/package/outputs/psg/night_hypnodensity.csv').exists())

    def test_changed_stage_fails_report_but_keeps_diagnostics(self):
        file = self.inputs / 'test-b/package/outputs/psg/night_hypnogram.csv'
        file.write_text('sleep_stage\n2\n5\n')
        report = self.generate()
        self.assertTrue(report_issues(report))
        self.assertFalse(report['complete_and_passed'])
        self.assertIn('🔴 Failed or incomplete', (self.output / 'README.md').read_text())
        self.assertTrue((self.output / 'latest/peers/index.html').exists())

    def test_missing_console_is_incomplete_and_cannot_pass(self):
        (self.inputs / 'test-b/package/psg-console.txt').unlink()
        report = self.generate()
        self.assertTrue(any('/ display: missing' in issue for issue in report_issues(report)))
        self.assertFalse(report['complete_and_passed'])


if __name__ == '__main__':
    unittest.main()
