"""Fail CI after the diagnostic report is uploaded if any peer check is incomplete."""
import json
from pathlib import Path
import sys

if __package__:
    from .compare_peers import report_issues
else:
    from compare_peers import report_issues


if __name__ == '__main__':
    issues = report_issues(json.loads(Path(sys.argv[1]).read_text()))
    if issues:
        print('\n'.join(issues[:80]))
        raise SystemExit(f'Cross-platform check failed or incomplete: {len(issues)} issues')
    print('All cross-platform log, visual, displayed-console and raw-CSV comparisons passed.')
