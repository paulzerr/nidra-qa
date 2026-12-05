"""Commit the browsable report to this private repository, with a before snapshot."""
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
    remote = git('remote', 'get-url', 'origin')
    original = git('ls-remote', '--heads', 'origin', 'refs/heads/results')
    (audit / 'refs-before.txt').write_text(original + '\n')
    before = original.split()[0] if original else None
    destination = root / '.qa/report-checkout'
    if before:
        git('fetch', 'origin', 'refs/heads/results:refs/remotes/origin/results')
        assert git('rev-parse', 'refs/remotes/origin/results') == before, 'Report changed during snapshot'
        with (audit / 'files-before.tar').open('wb') as stream:
            subprocess.run(['git', 'archive', before], stdout=stream, check=True)
        git('worktree', 'add', '--detach', str(destination), before)
    else:
        (audit / 'files-before.json').write_text('{"results_branch": null}\n')
        git('worktree', 'add', '--detach', str(destination), 'HEAD')
        git('checkout', '--orphan', 'results', cwd=destination)
    git('rm', '-rf', '--ignore-unmatch', '.', cwd=destination)
    shutil.copytree(root / '.qa/site', destination, dirs_exist_ok=True)
    git('config', 'user.name', 'github-actions[bot]', cwd=destination)
    git('config', 'user.email', '41898282+github-actions[bot]@users.noreply.github.com', cwd=destination)
    git('add', '--all', cwd=destination)
    tree = git('write-tree', cwd=destination)
    payload = {'remote': remote, 'ref': 'refs/heads/results', 'before': before,
               'after_tree': tree, 'source_commit': os.environ['GITHUB_SHA'],
               'run_id': os.environ['REPORT_RUN_ID'], 'force': False}
    (audit / 'update.json').write_text(json.dumps(payload, indent=2) + '\n')
    diff = subprocess.check_output(['git', 'diff', '--cached', '--binary'], cwd=destination)
    (audit / 'update.patch').write_bytes(diff)
    summary = 'Private report update: README, result JSON, HTML and screenshots on results branch.\n'
    summary += json.dumps(payload, indent=2) + '\n'
    print(summary, flush=True)
    with open(os.environ['GITHUB_STEP_SUMMARY'], 'a') as stream:
        stream.write('### Private report update\n```json\n' + json.dumps(payload, indent=2) + '\n```\n')
    git('commit', '--allow-empty', '-m', 'QA results for run ' + os.environ['REPORT_RUN_ID'], cwd=destination)
    # No force-push: a concurrent/unexpected branch change must be reviewed.
    git('-c', 'push.followTags=false', 'push', 'origin', 'HEAD:refs/heads/results', cwd=destination)
    print('View results: https://github.com/' + os.environ['GITHUB_REPOSITORY'] + '/tree/results')


if __name__ == '__main__':
    main()
