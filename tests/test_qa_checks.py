import json
from pathlib import Path
import tempfile
import unittest

import numpy as np
from qa.checks import compare
from qa.assert_results import check
from qa.render_report import build


class ScientificRegressionChecks(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.baseline = self.root / 'baseline.npz'
        self.probabilities = np.array([[.9, .025, .025, .025, .025], [.025, .025, .025, .025, .9]])
        self.stages = np.array([0, 5])
        np.savez(self.baseline, probabilities=self.probabilities, stages=self.stages)

    def test_correct_epoch_and_stage_conventions_pass(self):
        result = compare(self.stages, self.probabilities, self.baseline)
        self.assertEqual(result['stage_agreement'], 1)

    def test_truncation_and_wrong_rem_encoding_fail(self):
        with self.assertRaises(AssertionError):
            compare(self.stages[:1], self.probabilities[:1], self.baseline)
        with self.assertRaises(AssertionError):
            compare(np.array([0, 4]), self.probabilities, self.baseline)

    def test_nan_and_normalized_but_incorrect_predictions_fail(self):
        for data in [np.full((2, 5), np.nan), self.probabilities[:, ::-1]]:
            with self.subTest(data=data), self.assertRaises(AssertionError):
                compare(self.stages, data, self.baseline)

    def test_missing_installer_results_cannot_pass(self):
        failures = check(self.root, windows=True)
        self.assertTrue(any('installer' in x for x in failures))

    def test_missing_jobs_are_reported_red_and_text_is_escaped(self):
        inputs = self.root / 'inputs'
        inputs.mkdir()
        row = {'platform': 'test', 'engine': 'package', 'name': 'Test',
               'install': {'status': 'not-run', 'reason': '<script>bad</script>'}, 'cases': {}}
        (inputs / 'results.json').write_text(json.dumps(row))
        output = self.root / 'site'
        counts = build(inputs, output, [{'id': 'test', 'name': 'Test'}])
        self.assertEqual(counts['pass'], 0)
        self.assertEqual(counts['fail'], 1)
        document = (output / 'latest/index.html').read_text()
        self.assertIn('&lt;script&gt;bad&lt;/script&gt;', document)
        self.assertNotIn('<script>bad</script>', document)


if __name__ == '__main__':
    unittest.main()
