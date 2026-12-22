# Examples

Five working examples, each built from files in this repository. Every section
gives the source, the steps and the result you should see.

To build and check all of them at once, run this from the repository root with
the Python environment Rigora is installed in:

```text
python examples/run_examples.py
```

Add `--render` on a desktop with OpenGL to include the frame export; without it
that step is reported as skipped. `--output DIR` keeps the results.

Everything here is part of Rigora and released under the
[MIT License](../LICENSE), including the character Imeru. The commands below are
written for the repository root.

| Example | Shows |
| --- | --- |
| [Basic rig](#basic-rig) | A character from one PNG |
| [Advanced rigging](#advanced-rigging) | Imeru: 36 separate parts, 3D head turns, physics, expressions |
| [Animation production](#animation-production) | Composing, baking and rendering motions |
| [Live streaming](#live-streaming) | An external tracker and an input profile |
| [Desktop pet scripts](#desktop-pet-scripts) | Voice lines and behavior rules |

## Basic rig

Turn one transparent PNG into a rig with the standard parameters.

- **Source:** [`puppet/imeru/preview.png`](puppet/imeru/preview.png)
- **License:** MIT
- **Steps:**

  ```text
  rigora puppet-from-png examples/puppet/imeru/preview.png --destination basic.puppet --cell-size 64
  rigora puppet-inspect basic.puppet
  rigora puppet-validate basic.puppet --json
  rigora editor basic.puppet
  ```

- **Expected result:** a valid rig with one drawable and 27 standard parameters.
  Nothing is bound to the parameters yet, so the sliders do not move the image
  until you add deformers.

## Advanced rigging

Imeru, the bundled character: separate parts with morphs taken from a 3D model,
jointed arms, three physics chains, hit areas, 8 motions and 7 expressions.

![Hair, clothes, hands, eyes and the other parts of Imeru, each on its own tile](../docs/assets/imeru-parts.png)

- **Source:** [`puppet/imeru/`](puppet/imeru/) for the build scripts and
  artwork, [`puppet/imeru.puppet`](puppet/imeru.puppet) for the result
- **License:** MIT
- **Steps:**

  ```text
  python examples/puppet/imeru/build.py
  rigora puppet-inspect examples/puppet/imeru.puppet
  rigora rig-doctor examples/puppet/imeru.puppet
  rigora rig-doctor examples/puppet/imeru.puppet --fixes "[\"safe\"]" --destination imeru-checked.puppet
  ```

- **Expected result:** 40 drawables, 4 deformers and 3 physics chains. The rig
  doctor reports no errors and two informational findings, and the repaired copy
  validates. In the editor, **Tools > Rig doctor…**, **Physics chains…** and
  **Part templates…** show the same rig interactively.

How the character is put together is described in
[`puppet/README.md`](puppet/README.md).

## Animation production

Arrange Imeru's motions in a composition, bake it into a motion and render it.

- **Source:** [`puppet/imeru.puppet`](puppet/imeru.puppet); `animation()` in
  [`run_examples.py`](run_examples.py) creates the same composition in code
- **License:** MIT
- **Steps:**

  1. Open Imeru and choose **Edit > Compositions…**, then **New**. Name it
     `hello` and set its duration to 4 seconds.
  2. Add an override layer `body` with `idle_breath` (looping, 4 s) and `wave`
     (starting at 0.5 s, with 0.3 s fades).
  3. Add an additive layer `face` at weight 0.6 with `greet`.
  4. Press **Save and bake into motion** and save the rig as
     `imeru-hello.puppet`.
  5. Render it with **Output > Export animation…**, or from the command line:

  ```text
  rigora bake-composition imeru-hello.puppet --composition hello --destination imeru-hello-baked.puppet
  rigora export-animation imeru-hello-baked.puppet --motion "hello (baked)" --destination hello-frames --width 256 --height 416 --fps 12
  ```

- **Expected result:** a 4-second motion `hello (baked)` that drives 12
  parameters, and 48 transparent PNG frames (4 s × 12 fps).

## Live streaming

Drive the rig from an external tracker and tune live input.

- **Source:** [`live/vts_client.py`](live/vts_client.py), a minimal tracker, and
  [`live/desk.input-profile.json`](live/desk.input-profile.json), an input
  profile
- **License:** MIT
- **Steps:**

  1. Open Imeru and turn on **Output > VTS API**.
  2. Run `python examples/live/vts_client.py --seconds 10`.
  3. While it runs, open **Live > Input sources…**.
  4. To try the profile, enter its values in
     **Live > Input devices and calibration…**.

- **Expected result:** the head sways for ten seconds. Input sources shows
  `ParamAngleX` and `ParamAngleY` controlled by *External plug-in (Rigora example
  tracker)*. Dragging a slider takes the parameter over, and the tracker's writes
  are refused until you let go.

`run_examples.py` sends the same messages inside one process, so it checks the
protocol without opening a connection.

## Desktop pet scripts

Two scripts for desktop characters: Imeru's voice lines, and a set of behavior
rules covering clicks, moods, dropped files, music, a nap and a weekday reminder.

- **Source:** [`desktop_pet/imeru.petscript.json`](desktop_pet/imeru.petscript.json)
  and [`desktop_pet/greeter.petscript.json`](desktop_pet/greeter.petscript.json)
- **License:** MIT
- **Steps:**

  1. In the **Desktop Pet** tab, press **Load bundled Imeru**.
  2. Under **Pet script**, press **Load script…** and pick a file.
  3. Press **Edit script…**, open **Behaviors**, then press **Check** and
     **Preview events**.

- **Expected result:** both scripts load without problems. With the greeter, a
  click on the head says "Hehe", plays a `TapHead` motion and makes the character
  happy for 20 seconds; clicking again while she is happy says "Again?".

The [desktop companions guide](../docs/desktop-companions.md) lists every event
and action.

## Embedding Rigora

[`extensions/example_adapter.py`](extensions/example_adapter.py) shows how a
host application uses the versioned host API. It is covered by
`tests/test_host_contract.py`; the rules are in the
[integration contract](../docs/public-api.md).
