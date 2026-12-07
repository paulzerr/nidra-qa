"""Commit the browsable report to the caller repository, with a before snapshot."""
import json
import os
from pathlib import Path
import shutil
import subprocess


def git(*args, cwd=None):
    return subprocess.check_output(['git', *args], cwd=cwd, text=True).strip()


def main():
    root = Path.cwd()
    audit = root / '.qa/publish-audit'
    audit.mkdir(parents=True, exist_ok=True)
    branch = os.environ.get('REPORT_BRANCH', 'qa-results')
    git('check-ref-format', 'refs/heads/' + branch)
    ref = 'refs/heads/' + branch
    tracking = 'refs/remotes/origin/' + branch
    remote = git('remote', 'get-url', 'origin')
    original = git('ls-remote', '--heads', 'origin', ref)
    (audit / 'refs-before.txt').write_text(original + '\n')
    before = original.split()[0] if original else None
    destination = root / '.qa/report-checkout'
    if before:
        git('fetch', 'origin', ref + ':' + tracking)
        assert git('rev-parse', tracking) == before, 'Report changed during snapshot'
        with (audit / 'files-before.tar').open('wb') as stream:
            subprocess.run(['git', 'archive', before], stdout=stream, check=True)
        git('worktree', 'add', '--detach', str(destination), before)
    else:
        (audit / 'files-before.json').write_text('{"results_branch": null}\n')
        git('worktree', 'add', '--detach', str(destination), 'HEAD')
        git('checkout', '--orphan', branch, cwd=destination)
    git('rm', '-rf', '--ignore-unmatch', '.', cwd=destination)
    shutil.copytree(root / '.qa/site', destination, dirs_exist_ok=True)
    git('config', 'user.name', 'github-actions[bot]', cwd=destination)
    git('config', 'user.email', '41898282+github-actions[bot]@users.noreply.github.com', cwd=destination)
    git('add', '--all', cwd=destination)
    tree = git('write-tree', cwd=destination)
    payload = {'remote': remote, 'ref': ref, 'before': before,
               'after_tree': tree, 'source_commit': os.environ.get('QA_SOURCE_SHA', os.environ['GITHUB_SHA']),
               'run_id': os.environ['REPORT_RUN_ID'], 'force': False}
    (audit / 'update.json').write_text(json.dumps(payload, indent=2) + '\n')
    diff = subprocess.check_output(['git', 'diff', '--cached', '--binary'], cwd=destination)
    (audit / 'update.patch').write_bytes(diff)
    summary = 'Report update: README, result JSON, HTML, screenshots and retained evidence on ' + branch + '.\n'
    summary += json.dumps(payload, indent=2) + '\n'
    print(summary, flush=True)
    with open(os.environ['GITHUB_STEP_SUMMARY'], 'a') as stream:
        stream.write('### Report update\n```json\n' + json.dumps(payload, indent=2) + '\n```\n')
    git('commit', '--allow-empty', '-m', 'QA results for run ' + os.environ['REPORT_RUN_ID'], cwd=destination)
    # No force-push: a concurrent/unexpected branch change must be reviewed.
    git('-c', 'push.followTags=false', 'push', 'origin', 'HEAD:' + ref, cwd=destination)
    print('View results: https://github.com/' + os.environ['GITHUB_REPOSITORY'] + '/tree/' + branch)


if __name__ == '__main__':
    main()
