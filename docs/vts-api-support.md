---
title: VTS API
description: Which VTube Studio API requests Rigora accepts, who may connect, and what the limits are.
permalink: /vts-api-support/
---

Trackers and plug-ins written for the VTube Studio public API can send parameter
values to Rigora. It is a **small, compatible part** of that API, not a replacement
for VTube Studio.

Turn on **Output > VTS API** in the editor. The server listens on
`ws://127.0.0.1:8001`. To try it without a tracker, run the
[example client](https://github.com/Jeffrey-Tool-Projects/Rigora/blob/main/examples/README.md#live-streaming).

## Supported requests

| Request | In Rigora |
| --- | --- |
| `APIStateRequest` | Says the API is active and whether this connection is authenticated |
| `AuthenticationTokenRequest` | Issues a token. `pluginName` and `pluginDeveloper` must be 3–32 characters. |
| `AuthenticationRequest` | Accepts a valid token. Names that are sent must match those it was issued to. |
| `CurrentModelRequest` | Says whether a rig is open, always under the name `puppet` |
| `Live2DParameterListRequest` | Lists the rig's parameters with value, range and default |
| `ParameterValueRequest` | Returns one parameter's value (authenticated) |
| `ParameterCreationRequest` | Adds a parameter to the open rig (authenticated) |
| `InjectParameterDataRequest` | Writes values (authenticated) |

Injection supports `mode` `set` and `add` and a `weight` from 0 to 1 for each value.
Values are kept inside the parameter's range. A request is checked completely first,
then applied as a whole or not at all.

A parameter created this way becomes part of the open character: it is saved with the
file, and **Undo** removes it. The pose, expressions and view stay as they are.

Any other request is answered with an `APIError`, `errorID` 5, and the connection
stays open. That includes hotkeys, expressions, loading or moving models, items, art
meshes, tinting, physics overrides, NDI settings, events, deleting parameters, the UDP
discovery broadcast and permission pop-ups.

## Who can connect

- Only programs on this computer: the server listens on `127.0.0.1`.
- Not web pages, unless they come from localhost. Any website could otherwise reach
  the server through your browser.
- Local programs get a token without a pop-up, because they already run as you.

Tokens last 12 hours and end when you turn the API off. **Output > Live status… >
Revoke plug-in access** ends them at once, and plug-ins must authenticate again. Rigora
keeps only a hash of each token, in memory.

## Limits

| Limit | Value | Beyond it |
| --- | --- | --- |
| Connected plug-ins | 8 | The new connection is closed |
| Message size | 1 MiB | The connection is closed |
| Injections for each connection | 120 a second, in bursts up to 240 | `errorID` 6000; nothing is applied |
| Values in one request | 100 | `errorID` 6001; nothing is applied |

## Sharing a parameter

Each plug-in counts as its own input. A slider you drag wins over a plug-in, and a
plug-in wins over a playing motion, the webcam and everything else. While one plug-in
drives a parameter, another's write to it gets `errorID` 454 until the first has been
quiet for 0.25 seconds. A plug-in that disconnects lets go of its parameters.
**Live > Input sources…** shows who controls what.

## Error numbers

| `errorID` | Meaning |
| --- | --- |
| 0 | Internal error |
| 5 | Unknown request type |
| 8 | Authentication required |
| 52, 53 | Invalid plug-in or developer name |
| 100 | Token missing |
| 150 | No rig open |
| 300 | Parameter not found |
| 350, 351 | New parameter is invalid, or already exists |
| 450–455 | Injection: no data, invalid value, invalid weight, unknown parameter, controlled by another plug-in, unknown mode |
| 6000, 6001 | Rigora's own: too many requests, too many values |

Numbers below 6000 follow VTube Studio's published API. They have not been compared
with a running VTube Studio.
