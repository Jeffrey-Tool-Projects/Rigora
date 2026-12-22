---
title: Desktop companions
description: Put characters on your desktop, give them lines and behavior rules, and control what they use.
permalink: /desktop-companions/
---

Open the **Desktop Pet** tab, press **Load bundled Imeru** or **Open Puppet…**, and
turn on **Show pet on desktop**.

![The Desktop Pet tab with the Characters page open](assets/pet.png)

## Move and control a character

Drag a character to move it. Right-click it to play a motion, apply an expression,
change its size or hide it. Click it to make it react. You can also drop another
`.puppet` file on it to change its rig. The system tray icon shows or hides it.

| Page | Settings |
| --- | --- |
| **Window** | Size, opacity, edge snapping, click-through, locked position, staying behind other windows, hiding during full-screen apps, and showing at launch |
| **Live drivers** | Breathing, idle motions, blinking, following the mouse, the idle minigame, microphone, music rhythm and webcam |
| **Sounds** | A sound for a click, for picking the character up and putting it down, and for notifications |
| **Pet script** | The lines and rules the character uses |
| **Global hotkeys** | Four shortcuts that work in any program |
| **Characters** | Several characters, layouts and local LLM dialogue |

The first five pages set up the main character. **Copy settings from…** on the
**Characters** page passes its look, drivers, script and sounds on to another one.

With click-through on, the mouse no longer reaches the character. Turn it off again
from the tray icon, the **Window** page or its hotkey.

Global hotkeys need the `hotkeys` extra. Each is one key with or without modifiers:

| Action | Default |
| --- | --- |
| Show / hide pet | Ctrl+Shift+P |
| Lock / unlock position | Ctrl+Shift+L |
| Toggle click-through | Ctrl+Shift+T |
| Speak now | Ctrl+Shift+Space |

## Several characters

The **Characters** page runs up to eight characters. Each has its own window, rig,
script and timers, so stopping one does not affect the others.

| Button | What it does |
| --- | --- |
| **Add…** | Creates a character. If one is selected, its look and behavior settings are copied, but not its position. |
| **Remove** | Deletes that character's settings. The main character can only be stopped. |
| **Start / stop** | Starts or stops the selected character. |
| **Copy settings from…** | Copies size, opacity, drivers, script, dialogue and sound settings. A running character takes them on at once, but this never turns on a microphone or camera. |
| **Change rig…**, **Change script…** | Swaps the rig or script while the character runs. If the new file cannot be used, the old one stays. |
| **Save layout…**, **Restore layout…** | Remembers which characters run and where they stand. Characters added after a layout was saved stay stopped when you restore it. |
| **Stop behaviors** | Stops the selected character's rules at once, including waiting actions. |

Below the buttons you can see what the selected character uses: drawables, textures,
running timers and its frame interval. Characters with the same `.puppet` file share
its textures.

## Lines and scripts

A script is a `.petscript.json` file. **Edit script…** opens it as a form:

| Tab | When the lines are used |
| --- | --- |
| **Greetings** | A click that hits no area with lines of its own |
| **Time of day** | The same, but chosen by morning, afternoon, evening or night |
| **Hit responses** | A click on a certain hit area, such as `Head` |
| **Motion lines** | A click plays that motion and the area has no lines of its own |
| **Scheduled** | Every so many seconds |
| **Behaviors** | Rules, described next |

Lines take turns, so the same one is not repeated straight away. Two ready scripts
are in
[`examples/desktop_pet/`](https://github.com/Jeffrey-Tool-Projects/Rigora/tree/main/examples/desktop_pet).

## Behavior rules
{: #behavior-rules }

Rules let a character react to events. They are the `behaviors` section of the
script:

```json
{"behaviors": {
  "initial": "idle", "states": ["idle", "happy"],
  "rules": [
    {"id": "pat", "on": "click:Head", "when": {"state": "idle"}, "priority": 10,
     "cooldown": 4, "do": [{"say": "Hehe"}, {"motion_group": "TapHead"}, {"state": "happy"}]},
    {"id": "calm", "on": "state:happy", "do": [{"wait": 20}, {"state": "idle"}]}
  ]}}
```

A pat on the head makes this character happy for 20 seconds, and it ignores further
pats until it has calmed down.

**Events** go in `on`:

| Event | Happens when |
| --- | --- |
| `start` | The script is loaded. For a hidden character, when it is next shown. |
| `click:<hit area>`, `click:*` | A hit area is clicked. `*` matches any click. |
| `drop:puppet`, `drop:file` | A rig or another file is dropped on the character |
| `hotkey:<action>` | A global hotkey is pressed |
| `beat` | Music rhythm hears a beat |
| `every:<seconds>` | Again and again |
| `at:HH:MM` | Once a day at that time |
| `idle:<seconds>` | That long passes without a click, drop or hotkey, and again each time as much passes |
| `state:<name>` | The character enters that state |
| any other name | Another rule sends it with `emit` |

**Conditions** go in `when` and must all be true:

| Condition | Meaning |
| --- | --- |
| `state` | The current state |
| `hours` | `[start, end]` in hours |
| `weekdays` | A list of days; 0 is Monday |
| `chance` | A probability from 0 to 1 |

**Actions** go in `do` and run in order: `say`, `motion`, `motion_group`,
`expression`, `state`, `emit` and `wait`. A `wait` lasts at most 600 seconds and
delays the actions after it.

Limits keep rules from running away:

- One event runs one rule: the one with the highest `priority` whose conditions hold.
- `cooldown` sets the seconds before a rule can run again, and `max_per_minute`
  (30 unless you set it) how often it may run.
- Events sent with `emit` can trigger each other at most four levels deep, and one
  event performs at most 32 actions.

### Check and preview

In the script editor's **Behaviors** tab, **Check** lists every problem and where it
is, such as `rules[2].do[0]: unknown action 'shout'`. It also warns about rules that
cannot fire, such as a hit area the rig does not have. A script with a broken rule is
not loaded.

**Preview events** tries the rules on a list of events, one `<seconds> <event>` per
line, with `tick` to let time pass. It shows which rule ran, which were skipped and
why, and the state afterwards. A preview says and plays nothing on the desktop.

## Music, sounds and idle play
{: #music-sounds-and-idle-play }

**Music rhythm** on the **Live drivers** page makes the character sway to what the
computer plays, and rules can react to the `beat` event. It needs the `lipsync` extra
and a WASAPI loopback device on Windows. If either is missing, the switch turns
itself off again and the line at the bottom says why.

**Idle minigame** gives the character something to do when nobody clicks it. After 15
seconds it looks around as if following something, unless **Mouse gaze** is on. After
one minute it plays a motion from the rig's `Yawn` group and after five minutes one
from its `Sleep` group, if the rig has them.

On the **Sounds** page, turn on **Play sounds** and choose a WAV file for each moment
that should make one. The rest stay silent. **Notification** is for plug-ins that let
the character announce something.

## Local LLM dialogue
{: #local-llm-dialogue }

A click can also ask a language model for a fresh line. Rigora talks to
[Ollama](https://ollama.com) or a server with the same interface; install the server
and a model yourself.

1. On the **Characters** page, select a character.
2. Check **Server** and **Model**. Leave a field empty for its default. A server on
   another computer must use HTTPS.
3. Turn on **Ask a local model for a fresh line on a click**. **Speech bubble on
   click** on the **Window** page must be on too.
4. While the character is running, **Check connection** shows whether the server
   answers and has the model.

The character first says a line from its script, and the reply replaces it when it
arrives. **Cancel reply** drops a reply that is still on its way.

- A reply can only speak and play up to two of the character's own motions or
  expressions. It is cut to 200 characters, and nothing in it runs as a command.
- After three failed requests, Rigora waits 30 seconds before contacting the server
  again.
- **Keep conversation history between sessions** is off by default. When on, recent
  lines are saved with the character's settings and sent to the model so it repeats
  itself less. Turning it off, or **Clear history**, deletes them.

## Screens and sleep

Rigora remembers a character's place on its monitor. When a monitor is unplugged,
the resolution, scaling or taskbar changes, or the computer wakes from sleep, it
checks each character:

- If at least half of it is still on a screen, it is pulled fully inside.
- If its monitor is gone, it moves to the same relative place on the monitor it was
  saved on, or on the primary one.
- If it has no saved place, it goes to the bottom-right corner.

## What a character costs

A character draws 30 frames a second while you interact with it, it speaks or a rule
runs, and 15 after ten quiet seconds. A hidden character draws nothing and its timers
pause, unless its virtual camera is streaming. Stopping a character or closing Rigora
ends its timers, sounds, hotkeys, network connections and background threads.

Placement on several real monitors, click-through, the tray and global keys have not
been verified on every setup; see [platform support](platform-matrix.md).
