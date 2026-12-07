import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from qa.publish_report import main


class ReportPublicationTests(unittest.TestCase):
    def test_create_and_update_report_without_changing_source_branch(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            remote, work = root / 'remote.git', root / 'source'
            subprocess.run(['git', 'init', '--bare', '-q', str(remote)], check=True)
            subprocess.run(['git', 'clone', '-q', str(remote), str(work)], check=True)
            def git(*args):
                return subprocess.check_output(['git', *args], cwd=work, text=True).strip()
            git('config', 'user.name', 'Test')
            git('config', 'user.email', 'test@example.invalid')
            (work / 'source.txt').write_text('Do not publish this file')
            git('add', '.')
            git('commit', '-qm', 'Source fixture')
            git('push', '-q', 'origin', 'HEAD:master')
            source_sha = git('rev-parse', 'HEAD')
            (work / '.qa/site/latest').mkdir(parents=True)
            (work / '.qa/site/README.md').write_text('First report')
            (work / '.qa/site/latest/result.json').write_text('{}')
            env = dict(os.environ)
            cwd = Path.cwd()
            try:
                os.chdir(work)
                os.environ.update(GITHUB_SHA=source_sha, QA_SOURCE_SHA=source_sha,
                                  REPORT_RUN_ID='123', REPORT_BRANCH='qa-results',
                                  GITHUB_REPOSITORY='test/source', GITHUB_STEP_SUMMARY=str(root / 'summary'))
                main()
                first = git('ls-remote', 'origin', 'refs/heads/qa-results').split()[0]
                audit = work / '.qa/publish-audit'
                self.assertIsNone(json.loads((audit / 'update.json').read_text())['before'])
                self.assertEqual(git('ls-tree', '--name-only', first).splitlines(), ['README.md', 'latest'])
                git('worktree', 'remove', '--force', str(work / '.qa/report-checkout'))
                (work / '.qa/site/README.md').write_text('Second report')
                main()
                second = git('ls-remote', 'origin', 'refs/heads/qa-results').split()[0]
                self.assertEqual(git('rev-parse', second + '^'), first)
                self.assertEqual(git('show', second + ':README.md'), 'Second report')
                self.assertEqual(json.loads((audit / 'update.json').read_text())['before'], first)
                self.assertTrue((audit / 'files-before.tar').exists())
                self.assertEqual(git('ls-remote', 'origin', 'refs/heads/master').split()[0], source_sha)
            finally:
                os.chdir(cwd)
                os.environ.clear()
                os.environ.update(env)


if __name__ == '__main__':
    unittest.main()
