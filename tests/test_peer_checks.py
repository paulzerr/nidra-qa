from pathlib import Path
import tempfile
import unittest

import numpy as np

from qa.peer_checks import compare_logs, compare_outputs, normalize_log, read_outputs

CASE = {'id': 'psg', 'type': 'psg', 'input': 'psg/night.edf'}
LOG = '''Starting new scoring process on python backend...
The following 1 recordings will be scored:
  > /tmp/recordings/night.edf
[1/1] Processing: /tmp/recordings/night.edf
Channels selected for scoring: ['EEG', 'EOG']
Predicting on group 1/1: ['EEG', 'EOG']
Scoring complete. Making graph...
>> SUCCESS: Finished scoring night.edf in 1.20 seconds.
Results saved to: /tmp/NIDRA QA random/Results psg
PROCESSING COMPLETE
1 of 1 recording(s) processed successfully.
Total execution time: 1.21 seconds.
All results saved in: /tmp/NIDRA QA random/Results psg
'''


class PeerCheckTests(unittest.TestCase):
    def test_only_path_and_duration_changes_are_accepted(self):
        other = LOG.replace('/tmp/recordings/', 'C:\\recordings\\').replace('/tmp/NIDRA QA random/Results psg', 'C:\\Temp\\random\\Results psg')
        other = other.replace('1.20 seconds', '99.99 seconds').replace('1.21 seconds', '100.00 seconds').replace('\n', '\r\n')
        self.assertEqual(compare_logs(LOG, other, CASE)['status'], 'pass')

    def test_messages_channels_counts_and_input_names_are_not_erased(self):
        for before, after in [('EOG', 'ECG'), ('night.edf', 'wrong.edf'),
                              ('1 of 1 recording(s)', '0 of 1 recording(s)'),
                              ('Predicting on group 1/1', 'Predicting on group 1/2')]:
            with self.subTest(after=after):
                self.assertEqual(compare_logs(LOG, LOG.replace(before, after), CASE)['status'], 'fail')

    def test_missing_success_fails_even_when_both_peers_match(self):
        bad = LOG.replace('PROCESSING COMPLETE\n', '')
        self.assertEqual(compare_logs(bad, bad, CASE)['status'], 'fail')

    def test_error_before_start_or_after_success_is_never_normalized_away(self):
        for bad in ['ERROR: startup failure\n' + LOG, LOG + '\nTraceback: unexpected failure']:
            self.assertEqual(compare_logs(LOG, bad, CASE)['status'], 'fail')

    def test_unknown_messages_and_warnings_remain_visible(self):
        self.assertEqual(compare_logs(LOG, LOG + '\nWarning: missing channel', CASE)['status'], 'fail')
        self.assertEqual(compare_logs(LOG, LOG + '\nUnknown platform-specific message', CASE)['status'], 'fail')
        self.assertEqual(compare_logs(LOG, LOG + '\nNumExpr defaulting to 2 threads.', CASE)['status'], 'pass')
        self.assertEqual(normalize_log(LOG + '\nWarning: hello')['lines'][-1], 'Warning: hello')

    def test_exact_stages_and_per_cell_probability_limits(self):
        a = {'stages': np.array([0, 5]), 'probabilities': np.array([[.9, .02, .02, .02, .02, .02], [.02, .02, .02, .02, .9, .02]]), 'header': ['same']}
        b = {key: value.copy() for key, value in a.items()}
        b['probabilities'][0, 0] += .000001
        b['probabilities'][0, 1] -= .000001
        self.assertEqual(compare_outputs(a, b)['status'], 'pass')
        b['probabilities'][0, 0] += .01
        b['probabilities'][0, 1] -= .01
        self.assertEqual(compare_outputs(a, b)['status'], 'fail')
        b = {key: value.copy() for key, value in a.items()}
        b['stages'][1] = 2
        self.assertEqual(compare_outputs(a, b)['status'], 'fail')

    def test_csv_epoch_index_nan_truncation_and_columns_are_checked(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            stages = root / 'night_hypnogram.csv'
            probs = root / 'night_hypnodensity.csv'
            stages.write_text('sleep_stage\n0\n5\n')
            valid = 'Epoch,Wake,N1,N2,N3,REM,Art\n0,.9,.02,.02,.02,.02,.02\n1,.02,.02,.02,.02,.9,.02\n'
            probs.write_text(valid)
            self.assertEqual(read_outputs(root)['stages'].tolist(), [0, 5])
            corruptions = [valid.replace('1,.02', '2,.02'), valid.replace('.9', 'nan'),
                           '\n'.join(valid.splitlines()[:-1]) + '\n', valid.replace('Wake,N1', 'N1,Wake')]
            for corrupted in corruptions:
                probs.write_text(corrupted)
                with self.subTest(corrupted=corrupted), self.assertRaises((AssertionError, ValueError)):
                    read_outputs(root)


if __name__ == '__main__':
    unittest.main()
