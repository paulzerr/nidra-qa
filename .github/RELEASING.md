# Preview builds and releases

## Verify a build before releasing

Every push to `main` in the private QA repository runs **NIDRA Preview** automatically. You can also use
**Actions → NIDRA Preview → Run workflow** and select a branch. `base_version`
optionally selects the intended next version without changing the repository.

Each run assigns a unique development version, builds the Windows extractor and
Python wheel/source distribution, and tests the installed artifacts. It does not
publish to either TestPyPI or production PyPI, create a release, or push a tag.
Only the official `vX.Y.Z` tag workflow publishes production packages using
Trusted Publishing.

Tests cover the oldest/current hosted Ubuntu and macOS images, Windows Server
2022/2025, and Windows 11 ARM64 running the x64 build under emulation. Windows
checks execute the actual extractor and frozen application, not a second source
checkout. Native installer-dialog clicking is not covered; no interactive
self-hosted desktop is configured.

The automated report is committed to this private repository's `results` branch.
Open that branch on GitHub to view its README and screenshots without downloading. It contains a compact color-coded table and clickable GUI/plot
screenshots. Failed and missing jobs are shown too. Raw results are retained as
Actions artifacts for seven days; source fixture artifacts expire after one day.
The current report stays browsable without downloading anything.

For exact cases, data provenance, numerical thresholds and local commands, see
[`qa/README.md`](../qa/README.md). Use **Run workflow** again or **Re-run all jobs**
for a new preview version. Rerunning failed jobs reuses successful build artifacts.

## Maintain the manual

Edit the manual and website only in
[`paulzerr/nidra-website`](https://github.com/paulzerr/nidra-website). This repository
contains no separately maintained copy of those pages.

`manual_source.json` records the website repository, full commit SHA and SHA-256
of its codeload archive:

```text
https://codeload.github.com/paulzerr/nidra-website/tar.gz/COMMIT_SHA
```

To include a newer manual, update both the commit and archive checksum, then
run `python build_support.py`. The generated `NIDRA/manual/` directory is ignored
by Git. Do not edit it: builds verify its contents against the pinned source.

`python -m build` fetches the pinned copy when needed and includes it in both the
source distribution and wheel. A wheel built from that source distribution can
reuse the included manual without network access. The Windows workflow prepares
the same copy before PyInstaller. Help serves these local files; it never fetches
the website at runtime. Developers running directly from a Git checkout should
run `python build_support.py` once before opening Help.

## Publish an official version

After the preview is verified, set `pyproject.toml` to the final version, update
the README and changelog, and commit. Push the branch, then create and push the
matching `vX.Y.Z` tag. The official workflow refuses a tag that does not match
the package version.

Only the tag workflow creates the GitHub release and publishes to production
PyPI. It uses the same builds as the preview, with the final version. After a
successful release, update the download label in the separate website repository.
Publishing or pushing the application repository does not update that label.
