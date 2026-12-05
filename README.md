# NIDRA private QA

**[View the latest results and screenshots](https://github.com/paulzerr/nidra-qa/tree/results)** · [Workflow runs](https://github.com/paulzerr/nidra-qa/actions)

Every source push to `main` runs the installed wheel and Windows extractor across
the configured Windows, macOS and Linux matrix. The workflow updates the private
`results` branch even when cases fail. Green = passed; red = failed; grey = not run.
No manual artifact download is needed to view the table and screenshots.

This repository contains the v0.2.4 candidate snapshot under test. Its source origin
is recorded in [qa/source_snapshot.json](qa/source_snapshot.json). Public upstream
changes are not automatically imported; push an updated candidate here for a new
run, or use Actions → NIDRA Private QA → Run workflow. Results identify the exact
tested commit. No production release, tag, PyPI or TestPyPI upload is configured.

[Cases and reference provenance](qa/README.md) · [Platform matrix](qa/platforms.json)
