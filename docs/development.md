---
title: Development
description: Set up a checkout, run the checks, measure performance and build Rigora.
permalink: /development/
---

## Set up

[Install from source](getting-started.md#install-from-source), then install the
development extra in editable mode, so your changes take effect without reinstalling:

```powershell
.venv\Scripts\python.exe -m pip install -e ".[dev]"
```

On macOS and Linux, use `.venv/bin/python` in every command on this page.

## Check a change

```powershell
.venv\Scripts\python.exe -m ruff check .
.venv\Scripts\python.exe -m bandit -c pyproject.toml -r rigora
.venv\Scripts\python.exe -m pytest tests/ -q
```

Pull requests run the same commands on Windows and Ubuntu, build the packages and the
Windows application, and run Imervue's tests against your change.

Set `QT_QPA_PLATFORM=offscreen` to test without opening windows. Tests that draw with
OpenGL are skipped in that mode, so a green run says nothing about rendering. On
Windows, check rendering with the native verifier:

```powershell
.venv\Scripts\python.exe scripts/verify_gui.py --source --output .audit/native-gui
```

It works through editing, importing, rigging, animation, live input and desktop
characters in a hidden window, and saves a report and pictures. It uses simulated
cameras and microphones. Real devices, visible desktop characters, the tray and stream
receivers still need a person to try them.

After changing an example or a command, also run
`.venv\Scripts\python.exe examples/run_examples.py`, with `--render` to include the
GPU export.

## Change a dependency

The test job installs exactly the versions and hashes in
`packaging/requirements-ci.txt`. After changing a dependency in `pyproject.toml`,
refresh `uv.lock` and write that file again with [uv](https://docs.astral.sh/uv/):

```powershell
uv lock
uv export --locked --extra dev --no-emit-project --no-annotate --no-header -o packaging/requirements-ci.txt
```

`uv lock --upgrade` moves every dependency to its newest version. The wheel check
(`scripts/verify_wheel.py`) always installs the newest versions, so it shows when one
of them breaks Rigora.

## Measure performance

```powershell
.venv\Scripts\python.exe scripts/benchmark.py --gl --soak 300 --output .audit/benchmark
```

The benchmark times startup, opening, saving, motion sampling and frame evaluation on
generated scenes and the bundled character, then runs for a while to find leaks. `--gl`
adds rendering and export through a hidden window on Windows. Compare only reports
from the same machine and settings, and use the median of several runs:
`scripts/benchmark_summary.py` combines them and checks the budgets in
`scripts/perf_budgets.json`.

## Build

**Python packages**

```powershell
.venv\Scripts\python.exe -m build
.venv\Scripts\python.exe scripts/verify_wheel.py dist --readonly
```

The second command installs the wheel into a clean environment outside the checkout
and checks it there.

**Windows application**

You need 64-bit Python 3.12 and the Visual Studio Build Tools with the C++ compiler.

```powershell
.venv\Scripts\python.exe -m pip install ".[gui]" -r packaging/requirements-windows.txt
.venv\Scripts\python.exe scripts/build_windows.py --native
```

The ZIP, checksum and reports are written to `dist/windows/`. `--native` also draws a
character in a hidden window. The
[Windows workflow](https://github.com/Jeffrey-Tool-Projects/Rigora/actions/workflows/windows-release.yml)
builds the same thing for pull requests and by hand, without publishing it.

Neither build publishes anything. [Releasing](releasing.md) explains how a version
becomes public.

## Find your way around

| Path | Responsibility |
| --- | --- |
| `rigora/app.py`, `rigora/editor_window.py` | Startup, the main window, shutdown |
| `rigora/puppet/` | The file format, runtime, editor, import, live input and output |
| `rigora/desktop_pet/` | Desktop characters |
| `rigora/command_ops.py`, `rigora/command_registry.py` | Operations shared by the command line and MCP |
| `rigora/host_api.py` | The interface for applications that embed Rigora |
| `rigora/system/`, `rigora/gui/`, `rigora/i18n/` | Settings and paths, shared widgets, translations |
| `rigora/dependencies/` | Installing optional packages |
| `rigora/resources/` | Examples and schemas that ship with the package |
| `examples/` | Source artwork, model builders and examples |
| `tests/`, `scripts/` | Tests; verification, benchmark and build scripts |

[`architecture.md`](https://github.com/Jeffrey-Tool-Projects/Rigora/blob/main/architecture.md)
explains the boundaries between them.

## Edit the documentation

This site is built by GitHub Pages from `docs/` on `main`.

- Every page needs front matter with `title`, `description` and `permalink`. The layout
  prints the title, so do not repeat it as a heading.
- Add new pages to `docs/_data/navigation.yml`.
- Link to other pages by file name, such as `reference.md#settings`; the site turns
  these into page addresses. Use full GitHub URLs for files outside `docs/`.
- Keep `docs/schemas/` and `docs/examples/` where they are. Other programs use their
  addresses.
- The three puppet guides in the repository root cover the same steps in English,
  Traditional Chinese and Simplified Chinese. Change them together.

### Film and pictures

`scripts/make_intro.py` (Windows, with the `gui` extra) makes the introduction
film and Imeru's part and expression pictures from the program itself, in windows that
never appear on the desktop. Run it again when the character or the editor looks
different, for all three languages:

```powershell
.venv\Scripts\python.exe scripts/make_intro.py --pictures --language en --output docs/assets
.venv\Scripts\python.exe scripts/make_intro.py --language zh-tw --output docs/assets
.venv\Scripts\python.exe scripts/make_intro.py --language zh-cn --output docs/assets
```

`--stills` writes one picture per second instead, to check the scenes first.

## Contribute

Report a problem in [GitHub Issues](https://github.com/Jeffrey-Tool-Projects/Rigora/issues):
what you did, what you expected, what happened, and your operating system and Python
version. For drawing problems, attach a small character you are allowed to share.

Keep a pull request to one subject, add tests for changed behavior, and read the
[third-party notices](https://github.com/Jeffrey-Tool-Projects/Rigora/blob/main/THIRD_PARTY_LICENSES.md)
before adding a dependency or artwork.
