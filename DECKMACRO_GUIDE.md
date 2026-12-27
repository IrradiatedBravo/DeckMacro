# DeckMacro — visual macro builder

Desktop Mode macro automation for Steam Deck / SteamOS. Built with Python, Tkinter and Linux virtual input devices, with an extensible action framework and an optional Vision workflow.

**Status:** initial public beta. The visual builder and Studio share one automation engine. A full on-device integration test is still required.

## Quick start

1. Open Desktop Mode and launch DeckMacro from its desktop shortcut (or run `python3 launch.py deckmacro` from the extracted release folder).
2. Open **Settings → Input devices** to select readable physical keyboard and mouse interfaces. In **Global hotkeys**, verify the shortcuts and default recording/playback modes.
3. Add actions from the scrollable Functions sidebar. Select rows to edit, remove or reorder them. Standard functions include keyboard combinations, mouse movement, clicks, holds, scrolling, Wait, Wait (ms) and Message.
4. Open or Save macro sequences as JSON. Keep your saved macros and their referenced PNGs together when backing up or transferring them; absolute paths may need updating.
5. Run a harmless test in a blank text editor before using automation elsewhere. The countdown gives you time to change windows. Stop before leaving a macro unattended.

## Controls and recording

| Shortcut (defaults) | Action |
| --- | --- |
| F9 | Run |
| F10 | Record |
| F12 | Stop (also a reserved backup stop) |
| Ctrl+Shift+F11 | Emergency safe exit |

Run, Record and Stop can be reassigned to supported function keys or mouse side buttons. Emergency exit is fixed. Shortcuts listen to compatible readable physical devices even when the window is unfocused and pass through to the focused application. DeckMacro's own virtual inputs are excluded. Do not use the retired Ctrl+Shift+F12 chord. Check the global-stop status before running. A safe exit requests cleanup; it is not a guarantee against a hung extension. If necessary, close DeckMacro specifically via the desktop task manager; do not terminate unrelated processes.

Recording captures the chosen keyboard and mouse, including timing and held inputs. It appends recorded blocks to the sequence. Relative-only mode stores movement deltas; Absolute + relative also captures actual cursor coordinates when supported. Dual-mode recordings can use either playback mode. Older relative-only recordings cannot recover original absolute coordinates. Recorded blocks do not automatically become individual semantic Hold or Click actions. Do not record passwords or other private input.

Mouse movement supports relative offsets, absolute desktop coordinates and detected targets, with instant or smooth movement. Relative offsets are input deltas, not guaranteed screen pixels. Smooth absolute movement needs a supported starting-position query. Display layout, scaling and input permissions may vary by system.

## Loops, logic and messages

**Settings → Loop macro from the beginning** repeats the sequence until stopped. This is an application-wide saved preference, off by default; one countdown occurs per run. Input and circuit state are reset between passes. Message updates persist within that run. Check whether Loop ON is displayed before starting.

Vision actions are separate from ordinary keyboard/mouse actions. Pixel/Image wait pauses until a match or timeout. Pixel/Image signal checks once and controls contiguous IF/ELSE-linked actions. See [Vision guide](plugins/vision/README.md) for configuration and gates.

Message updates a validated setting on another existing action. Add the target first, then insert a Message before or after it. Supported fields: Hold duration, Wait seconds, Wait (ms) milliseconds, mouse movement X/Y/duration, Scroll amount and Click button. Select the target, parameter and value. Stable action IDs survive row reordering. A later target uses the value when reached; an earlier target uses it on a later loop. Messages affect the private running copy, not the saved file; last executed message wins. Deleting a target makes the macro invalid until repaired.

Example: add a Hold W action, then insert a Pixel signal and two Message rows before it. IF true sets the Hold duration to 0.5 seconds; ELSE false sets it to 2 seconds. Unlink the Hold so it runs after either branch. All actions remain independently editable.

## System requirements and permissions

Developed on SteamOS Desktop Mode (KDE/Wayland), with Python 3, Tkinter and `evdev`, readable physical `/dev/input/event*` devices and writable `/dev/uinput`. Vision additionally uses Python GI/GStreamer and D-Bus, the PipeWire GStreamer source and KDE/desktop ScreenCast portal. The tested Deck already provided these; no pip, compiler, Pillow or NumPy installation was needed. Other installations may have different libraries or device permissions. Do not loosen system input permissions indiscriminately. The current build is not a universal SteamOS installer or a Game Mode compatibility guarantee.

Vision requires explicit monitor-sharing permission. Only share a non-sensitive screen; screenshot previews are held in memory, and reference PNGs are saved only when requested. Ordinary macros do not initiate screen capture. Use automation only where permitted, including applicable game rules.

## Project layout

```text
DeckMacro/
  deckmacro.py                    Main UI and lifecycle
  deckmacro_api.py                Action registration and execution context
  deckmacro_core.py               Device discovery and validation
  deckmacro_editor.py             Sidebar and circuit rendering
  deckmacro_hotkeys.py            Global shortcuts and feedback
  deckmacro_cursor_recording.py    Cursor tracking for dual recordings
  deckmacro_pointer_backend.py    Pointer adapters
  deckmacro_position.py           Virtual absolute pointer
  functions/                     Standard actions and optional flat extensions
  plugins/vision/                Capture, detection, tools and circuits
  DECKMACRO_GUIDE.md             This guide
  DEVELOPER.md                    Extension API and architecture
  DEVELOPMENT_HISTORY.md          Project development record
```

Preferences normally live under `~/.config/deckmacro/` (or `$XDG_CONFIG_HOME/deckmacro`), including `devices.json`, `hotkeys.json` and `playback.json`. They are independent of saved macros. Python creates `__pycache__` automatically.

## Troubleshooting and release checks

- Missing functions: review plugin-load warnings and keep the active `functions/` and `plugins/` packages intact. In particular, `functions/example_wait.py` is now a required built-in despite its historical filename.
- Hotkeys not ready: check readable physical interfaces and settings; do not bypass the playback safety check.
- Vision errors: select the correct monitor and check screenshot size, region and exact PNG match. A capture/search error stops playback rather than taking the ELSE branch.
- Crash diagnosis: close the app and launch `python3 -X faulthandler -u deckmacro.py` from its directory. Keep logs private; do not distribute recordings, reference images or local settings without review.
- Before release: test recording/playback, all four movement combinations, device reconnects, global stop and safe exit, repeated Vision runs, all gates, Message forward/backward targets and looping, then test on another Deck. Review license and dependency distribution obligations before publishing.

See [developer guide](DEVELOPER.md) and [development history](DEVELOPMENT_HISTORY.md). See the repository for its licensing terms.

## 2.0 development preview: shared runtime

Start with [START_HERE.md](START_HERE.md) for the upgrade instructions,
module library, separate Python editor, API and hardware test checklist.
The original sections above describe the existing Studio features.

New files: `deckmacro_runtime.py` (shared session and playback),
`deckmacro_library.py` (named linked macro snapshots),
`functions/macro_call.py` (Studio action),
`deckmacro_script.py` (separate IDE),
`deckmacro_script_runner.py` (guarded subprocess runner),
`deckmacro_script_api.py` (Python automation API), and
`deckmacro_script_hotkeys.py` (registered passive chords).
