from pathlib import Path
import subprocess
import tempfile
import unittest

from qa.plan_run import plan


class UpstreamAutomationTests(unittest.TestCase):
    def test_version_comes_from_source_checkout_not_qa_snapshot(self):
        with tempfile.TemporaryDirectory() as name:
            source = Path(name)
            subprocess.run(['git', 'init', '-q'], cwd=source, check=True)
            (source / 'pyproject.toml').write_text('[project]\nversion = "0.9.8"\n')
            subprocess.run(['git', 'add', '.'], cwd=source, check=True)
            subprocess.run(['git', '-c', 'user.name=Test', '-c', 'user.email=test@example.invalid',
                            'commit', '-qm', 'Fixture source'], cwd=source, check=True)
            value = plan(source, '', '123', '1')
            self.assertEqual(value['version'], '0.9.8.dev123001')
            self.assertEqual(len(value['source_sha']), 40)


if __name__ == '__main__':
    unittest.main()
