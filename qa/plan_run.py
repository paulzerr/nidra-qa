"""Choose a preview version from the exact public source checkout being tested."""
import argparse
import json
import os
from pathlib import Path
import re
import runpy
import subprocess

HELPER = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'tools/release_version.py'))


def plan(source, base, run_id, attempt):
    sha = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=source, text=True).strip()
    if not re.fullmatch('[0-9a-f]{40}', sha):
        raise ValueError('Expected an exact source commit')
    version = HELPER['preview_version'](base or HELPER['project_version'](source), run_id, attempt)
    return {'version': version, 'source_sha': sha}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--set-version')
    args = parser.parse_args()
    if args.set_version:
        HELPER['set_version'](args.set_version, args.source)
    else:
        values = plan(args.source, os.environ.get('PREVIEW_BASE_VERSION', ''),
                      os.environ['GITHUB_RUN_ID'], os.environ['GITHUB_RUN_ATTEMPT'])
        print(json.dumps(values))
        with open(os.environ['GITHUB_OUTPUT'], 'a') as stream:
            for key, value in values.items():
                stream.write(key + '=' + value + '\n')
        with open(os.environ['GITHUB_STEP_SUMMARY'], 'a') as stream:
            stream.write(f"Testing paulzerr/nidra@{values['source_sha']} as {values['version']}.\n")
