# NIDRA QA

**[Latest report and screenshots](https://github.com/paulzerr/nidra/tree/qa-results)** · [Run a preview](https://github.com/paulzerr/nidra/actions/workflows/preview.yml)

NIDRA branch pushes, manual previews and version tags call this repository's
public, commit-pinned reusable QA workflow directly. Each run tests the wheel and
Windows extractor built by that same NIDRA run on the seven-platform OS matrix.
There is no hourly watcher or stored cross-repository credential.

The report includes console-log agreement, GUI/console/figure visibility,
displayed console text and direct stage/probability comparisons across OS peers.
A missing capture or mismatch fails QA; diagnostics remain available. Release
publication waits for QA to pass. Reports, screenshots, logs and CSVs are public
on NIDRA's `qa-results` branch, so review needs no artifact download.

The initial report there is the historical successful run, copied without rerunning
it. It predates the new CSV/DOM captures and automatic peer comparisons. The next
NIDRA run replaces it with the complete report for its exact source SHA.

[Historical standalone results](https://github.com/paulzerr/nidra-qa/tree/results)
remain here. For an independent check, use this repository's **NIDRA QA
(standalone) → Run workflow**, selecting a public source ref. Standalone results
update this repository's `results` branch; they do not publish packages/releases.
After changing QA code, update the immutable QA commit pins in NIDRA's preview and
release workflows to adopt it. Every result records both source and QA commits.

[Cases and references](qa/README.md) · [Platform matrix](qa/platforms.json)

## Desktop GUI in the local application snapshot

This branch adds Neutralino to the application snapshot retained here. The QA
workflows still test the caller-provided application artifacts; this snapshot
is not their build input.

`nidra` opens the GUI in its own Neutralino window. Closing the window stops
NIDRA, including any running scoring job. File and folder selection use native
desktop dialogs; Help opens the bundled manual in your usual browser.

The Python package and Windows installer include the pinned Neutralino runtime;
launching the GUI does not download it. Windows needs Microsoft Edge WebView2
Runtime (normally present on Windows 10/11). macOS uses the built-in WebKit.
Linux needs a graphical desktop, GTK 3, WebKitGTK 4.1 and either Zenity or KDialog
for file pickers (for example,
`sudo apt install libgtk-3-0 libwebkit2gtk-4.1-0 zenity` on Debian/Ubuntu).

For browser mode, set `NIDRA_BROWSER=1` before launching. For a server without
opening any window, set `NIDRA_NO_BROWSER=1`; this takes precedence over browser
mode. `NIDRA_PORT` selects the local server port. Stop headless mode with Ctrl+C.

When running from a Git checkout, first run `python build_support.py` to prepare
the pinned manual and Neutralino binaries, then `python launch_gui.py`.
