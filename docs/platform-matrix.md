---
title: Platform support
description: What has been checked on Windows, Linux and macOS, and what has not.
permalink: /platform-matrix/
---

Rigora is developed on Windows. This page claims support only where a check actually
ran. The checks are from 2026-11-12 unless a row says otherwise.

- **Verified**: the feature ran and was checked on that system.
- **Tests only**: automated tests pass without a real window or graphics card, which
  does not prove that anything is drawn.
- **Stand-in**: the feature ran with a simulated device instead of a real one.
- **Not checked**: it may work, but nobody has verified it.

| Feature | Windows 11 | Linux | macOS |
| --- | --- | --- | --- |
| Files, runtime, commands and MCP | Verified | Tests only (Ubuntu, Python 3.12) | Not checked |
| Editor windows and docks | Verified | Tests only | Not checked |
| Drawing characters with OpenGL | Verified (NVIDIA RTX 5060 Laptop, OpenGL 4.6) | Not checked | Not checked |
| Desktop characters: settings, scripts, rules, several at once | Verified | Tests only | Not checked |
| Desktop characters: click-through, tray, several monitors | Stand-in | Not checked | Not checked |
| Webcam tracking | Verified on one camera (2026-11-13): starting, tracking, stopping. Calibration and reconnecting: stand-in | Not checked | Not checked |
| Microphone lip-sync | Stand-in | Not checked | Not checked |
| Global hotkeys | Conflict checks only | Not checked | Not checked |
| Virtual camera, NDI | Stand-in; no real receiver | Not checked | Not checked |
| VTS API | Verified with local clients | Tests only | Not checked |
| Portable download | Built and started by the release workflow | Not offered | Not offered |

The tests run on every pull request with Python 3.11 and 3.13 on Windows and 3.12 on
Ubuntu.

## What is missing

- **Linux drawing:** the native check uses Windows functions to prove its window
  stayed hidden. An equivalent is needed for a Linux desktop with a real driver.
- **macOS:** there is no test job or machine yet. Rigora draws with OpenGL functions
  that macOS offers only in its deprecated OpenGL 2.1 mode, so even whether the canvas
  appears is unknown.
- **Devices and receivers:** a person has to try real cameras, microphones, monitors,
  OBS and an NDI receiver.

If you run Rigora on a system marked *Not checked*,
[tell us how it went](https://github.com/Jeffrey-Tool-Projects/Rigora/issues).

The full evidence is in the verification records (in Chinese):
[R0–R1](r0-r1-verification.md), [R2 and R7](r2-r7-verification.md),
[R2–R8](r2-r8-verification.md).
