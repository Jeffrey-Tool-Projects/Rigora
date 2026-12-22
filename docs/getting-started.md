---
title: Getting started
description: Install Rigora and play your first motion with the bundled character, Imeru.
permalink: /getting-started/
---

[繁體中文]({{ '/getting-started-zh-tw/' | relative_url }})

New to Rigora? The [introduction film]({{ '/' | relative_url }}#see-what-it-does) shows it
in 37 seconds.

## Choose how to install

| | Windows download | From source |
| --- | --- | --- |
| Needs | 64-bit Windows 10 (1809 or later) or 11 | Git and Python 3.11 or newer |
| Version | 0.1.1 | The current `main` branch, with every feature in this handbook |
| Best for | A quick look | Regular use, live tracking, macOS and Linux |

For the download, follow the [Windows guide](windows.md), then continue at
[Play a motion](#play-a-motion).

## Install from source
{: #install-from-source }

The editor needs a desktop with working OpenGL. Get the code:

```text
git clone https://github.com/Jeffrey-Tool-Projects/Rigora.git
cd Rigora
```

On Windows, in PowerShell:

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install ".[gui]"
.venv\Scripts\python.exe -m rigora
```

On macOS or Linux:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install ".[gui]"
.venv/bin/python -m rigora
```

Calling the environment's Python by its path means you never have to activate it
and always launch the copy you installed into. To update later, run `git pull` and
the install command again.

## Play a motion

1. Choose **File > Examples > Imeru**.
2. Click `wave` in the **Motions** dock. It plays at once.
3. Drag a slider in the **Parameters** dock to pose her yourself.
4. Press **Reset to rest** to return to the neutral pose.
5. Before you change anything you want to keep, choose **File > Save As…** and
   work on your own copy.

To use another language, choose it under **Rigora > Language** and restart.

To open a character directly, add its path:

```powershell
.venv\Scripts\python.exe -m rigora path/to/model.puppet
```

Next, read the [user guide](user-guide.md) to import your own art, record a motion
or go live.

## Add live features
{: #add-an-optional-input }

Webcam tracking, lip-sync, virtual camera and NDI need extra packages. Turn the
feature on in the editor, and Rigora offers to install what is missing;
**File > Install dependencies…** installs the packages for all four.

To install them yourself, or to add global hotkeys for desktop characters, name the
extras when you install:

```powershell
.venv\Scripts\python.exe -m pip install ".[gui,webcam,lipsync]"
```

The [reference](reference.md#optional-features) lists every extra. Webcam tracking
also downloads a face model of about 4 MB the first time you use it.

## Use only the command line

Install without extras to inspect, validate, import and repair characters without
opening a window:

```powershell
.venv\Scripts\python.exe -m pip install .
.venv\Scripts\rigora.exe puppet-validate examples/puppet/imeru.puppet --json
```

On macOS and Linux the command is `.venv/bin/rigora`. These commands never start Qt
or OpenGL, although the base install currently includes PySide6. The
[reference](reference.md) lists them all.

## If something goes wrong

| Problem | What to do |
| --- | --- |
| `No module named rigora` | Run the install command from the repository folder, with the same Python you launch with. |
| `PySide6` or `OpenGL` is missing | Install `".[gui]"` into that environment. |
| `rigora` is not recognized | Use its full path, such as `.venv\Scripts\rigora.exe`, or activate the environment. |
| No window, or an OpenGL error | Update the graphics driver and make sure you are in a desktop session. On Linux, Qt may also need the system's EGL, OpenGL, PulseAudio and VA-API libraries. |
| The camera or microphone does nothing | Allow access in the system's privacy settings, then see [Troubleshooting](https://github.com/Jeffrey-Tool-Projects/Rigora/blob/main/puppet_guide.md#troubleshooting). |

Still stuck? [Open an issue](https://github.com/Jeffrey-Tool-Projects/Rigora/issues)
with your operating system, Python version and the full error text.
