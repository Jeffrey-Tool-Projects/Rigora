---
title: Releasing
description: How versions are numbered, what a release must pass, and how to publish or withdraw one.
permalink: /releasing/
---

Building and checking a release happens on your machine and publishes nothing.
Publishing is a separate step that the maintainer decides on.

## Version numbers

Rigora has four, and they change independently.

| Number | Where | Rule |
| --- | --- | --- |
| Package | `version` in `pyproject.toml`, tag `vX.Y.Z` | Semantic versioning. Before 1.0, a minor version adds or deprecates and a patch only fixes. From 1.0, a major version breaks commands, MCP, the host API or saved files. |
| `.puppet` format | `version` in `puppet.json`, now 1 | Optional additions keep the version, and the [specification](https://github.com/Jeffrey-Tool-Projects/Rigora/blob/main/rigora/puppet/FORMAT.md#compatibility-of-compositions-and-take) says how older readers treat them. A change an older reader would misread raises it. |
| Host API | `API_VERSION` in `rigora.host_api`, now 1.0 | See the [integration contract](public-api.md#start-with-rigorahost_api). |
| Commands | `rigora.command_registry` | Names, options, exit statuses and error codes stay the same within a package major version. New commands are a minor change. |

## Prepare and check

Work in a clean checkout of the commit you want to release. `python` below is the
checkout's `.venv\Scripts\python.exe`.

1. In [`CHANGELOG.md`](https://github.com/Jeffrey-Tool-Projects/Rigora/blob/main/CHANGELOG.md),
   move the *Unreleased* entries under the new version and date. Set `version` in
   `pyproject.toml`. Update the version notes in `README.md` and in this site's
   overview, getting-started and Windows pages.
2. Run the tests and checks:

   ```powershell
   $env:QT_QPA_PLATFORM = 'offscreen'; python -m pytest tests -q
   python -m ruff check .
   python -m bandit -c pyproject.toml -r rigora
   ```

3. Run the native checks, which the offscreen tests skip:

   ```powershell
   $env:QT_QPA_PLATFORM = 'windows'
   python scripts/verify_gui.py --source --output .audit/release-gui
   python examples/run_examples.py --render
   ```

4. Check performance. Run the benchmark three times, then compare it with the budgets:

   ```powershell
   python scripts/benchmark.py --gl --output .audit/release-bench-1
   python scripts/benchmark_summary.py .audit/release-bench-*/benchmark.json --budgets scripts/perf_budgets.json --output .audit/release-bench --enforce
   ```

5. Build the packages and install each in a clean environment:

   ```powershell
   python -m build --outdir dist
   python scripts/verify_wheel.py dist --gui
   python scripts/verify_wheel.py dist --sdist
   ```

6. Build the Windows application:

   ```powershell
   python scripts/build_windows.py --output dist/windows --native --tag vX.Y.Z
   ```

7. Check upgrading from the previous release and going back to it. Each version must
   open the other's files with every motion, and the settings must survive both ways:

   ```powershell
   python scripts/verify_upgrade.py --old-tag vPREVIOUS --output .audit/release-upgrade --old-exe PREVIOUS\Rigora.exe --new-exe dist\windows\Rigora.dist\Rigora.exe
   ```

8. Write the checksums, and check them again before you upload:

   ```powershell
   python scripts/release_checksums.py dist
   python scripts/release_checksums.py dist --check
   ```

Write down the test counts, reports, checksums and everything you skipped before you
publish.

## Publish

> Pushing a tag that starts with `v` publishes. The
> [Windows workflow](https://github.com/Jeffrey-Tool-Projects/Rigora/blob/main/.github/workflows/windows-release.yml)
> builds the application, checks that the tag matches the package version, and creates
> the GitHub release.

Before you push it, confirm that:

- the maintainer has agreed to publish, and where: GitHub only, or PyPI too;
- the repository is as visible as you intend;
- the tag does not exist yet and, for PyPI, the name `rigora` is free or already ours;
- the files are the ones you checked, by comparing `SHA256SUMS.txt`.

A version number, a local tag or a built file is not a release. Call a version released
only when people can download it. Then open the release page, download the ZIP and check
it against its checksum.

## Withdraw

Never replace a file under an existing version, and keep every earlier release.

- **GitHub:** mark the faulty release as a pre-release so it is no longer *latest*,
  point to the previous one, and publish a fixed patch version.
- **PyPI:** yank the faulty version instead of deleting it, then publish a fixed patch.

People can go back to the previous version without losing work; step 7 checks that.
Compositions and the details of recorded takes are the only things an older version
drops when it saves a file.
