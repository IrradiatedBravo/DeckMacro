# DeckMacro Studio — scripting IDE

DeckMacro is the separate visual recorder and macro builder (`deckmacro.py`).
Studio is the Python automation IDE (`deckmacro_studio.py`). Both share the
runtime and plugin framework. The old `deckmacro_script.py` is a compatibility
launcher for Studio.

## Launch

From the extracted release folder:

```bash
python3 launch.py studio
```

Or run `python3 install.py` to create separate application and Desktop launchers.
See [requirements](REQUIREMENTS.md) before using Live. The installer never
modifies system packages, permissions or your macro library.

## Editors and projects

- Open a project folder in the left panel; expand subdirectories and double
  click text files. Hidden files, cache directories and environments are
  omitted from the project browser.
- New, Open, Save, Save As, Close tab, Find and Go to Line are in the toolbar or
  menus. Multiple tabs can be open at once. An unsaved tab is marked with a dot.
- Lines are numbered. Click the gutter (or press F11 in the editor) to toggle a
  breakpoint. Marks follow edits in the open buffer and last for the session.
- Use Tab to indent four spaces; Return preserves the previous line's
  indentation and adds four spaces after a colon.
- Ctrl+V strips a complete surrounding Python Markdown code fence if present;
  otherwise it pastes the text unchanged. Syntax check points to the offending
  line and column. Double click a traceback's file/line entry in Output to
  open that source location.
- Type `dm.` for completion suggestions, or press Ctrl+Space. Use Up/Down,
  Tab/Enter, or double click a suggestion. The API inspector has collapsible named folders, a searchable index of all 66 public methods, signatures, descriptions, examples and Bravo's Dummy Dum Dum explanations. See [API folders](API_FOLDERS_GUIDE.md). The Modules tab lists saved DeckMacro modules and inserts calls.

Project folder selection controls the script subprocess working directory.
Without a project, the script's parent folder is the working directory.
Python imports and relative asset paths work accordingly; scripts may define
functions, import other Python modules and access installed libraries.

## Optical character recognition (experimental)

The Vision API includes local, dependency-free OCR and font-profile calibration. See [OCR guide](OCR_GUIDE.md) for the five new methods, the read-only smoke test, and limitations.

## Run modes

**Preview** is the default. It executes your Python code and prints calls to the
DeckMacro API without opening input devices or capturing the screen. It
doesn't actually expand library modules, read the display or listen to
physical global hotkeys. Pixel values are mock values and image lookups return
no match; waits are capped at 0.1 seconds in Preview. It is an API simulation,
not a validator of every action parameter.

**Live** uses the existing guarded runner, registry, virtual input devices,
screen-sharing services and physical stop shortcuts. It refuses to start
without a working physical stop/emergency shortcut. A countdown gives you time
to focus a harmless target window.

In either mode, ordinary Python executes as your user. Preview is **not a
sandbox**. Never run code you do not trust, including code copied from the
internet. Python code can access files, run subprocesses and use other system
interfaces independently of the DeckMacro API.

Example:

```python
def main(dm):
    for i in range(3):
        print(i)
        dm.press("H")
        dm.wait(.5)
```

Select a mode and click Run. Use Stop to cancel it. During Live, the configured
physical Stop (F12 backup) requests cancellation. In Preview, use the Studio
Stop button or F12 while Studio has focus.

**Ctrl+Shift+F11** is Studio's emergency exit in both modes and while idle.
Studio has an independent passive physical listener whenever a compatible
keyboard is accessible; the footer reads **Emergency: global** in that case.
If physical input is unavailable, the footer reads **Emergency: focused only**
and the shortcut works while the main Studio window has focus. The Run menu
also provides an emergency-exit command. Emergency exit requests that the
running script stop first, then closes Studio after the runner exits. If a
script is unresponsive, it escalates against the owned runner after four
seconds. Unsaved scripts prompt for save/discard/cancel only after stopping;
cancelling keeps Studio open with the runner stopped. Independent processes
created by scripts are not automatically controlled. No root privileges or
new device permissions are granted by the listener.

## Debug a script

1. Open `examples/studio_debug.py` or write the example above. Choose **Preview**.
2. Click the line-number gutter next to the line you want to inspect.
3. Click **Debug** (F6). The debugger pauses at the first executable line.
4. **Continue** resumes to the next breakpoint. **Step** (F10) advances to
   the next traced line. The highlighted line is the line about to execute.
5. The Debug side tab shows bounded snapshots of local variables and the call
   stack. Code can be inspected while paused. Changes to source files do not
   update the already-loaded Python code; save and restart to use edits.

The initial debugger is line-based in the main script and files with explicit
breakpoints; it is not a complete general-purpose Python debugger. It does not
trace other threads, native code, arbitrary imported libraries or evaluate
expressions. Changes to breakpoints in the open tabs are sent on resume.

Live debugging is also available and activates the same physical safety
checks. Every resume has a three-second countdown because a live action
otherwise could send input into the editor window. Preview is recommended for
debugging logic; use Live only with a safe target application.

## Vision and input tools

- **Tools → Pick screen pixel**: uses the existing KDE screen sharing and
  frozen screen picker to select a pixel. Inserts a `dm.pixel_matches(...)`
  expression using that screenshot coordinate and RGB colour.
- **Tools → Capture PNG reference**: select a crop, choose a project PNG
  filename, and insert a `dm.find_image(..., desktop_coordinates=True)`
  expression. Use the inserted expression's result before moving to its match.
  It requires monitor geometry for desktop coordinates, as before.
- **Tools → Key name tester**: locally displays Tk's focused-window keysym and
  keycode. This is not a global key recorder or an authoritative evdev mapper;
  use the API's documented Linux key strings in scripts.

Screen capture requires the existing Vision dependencies and explicit monitor
selection. Pickers do not run while a script is active. Capture previews are
frozen screenshots; continuous capture is available through the script API.
Use a non-sensitive screen.

## What is not included yet

This version doesn't include a daemon or system-wide scheduler, concurrent
live automations (the existing single playback lock still applies), general
Python IntelliSense/type inference, an integrated terminal, watch-expression
evaluation, persistent project sessions, or a full plugin build/package
manager. The project browser can edit Python plugin files, but loading action
plugins still uses the existing Registry discovery. Fancier debugging and
live inspectors are future improvements.

## Bravo's toolbar quotes

The Deep Aero toolbar includes 53 regular quotes that shuffle without repeats
within each cycle. A rare RGB Easter egg has a 1-in-256 chance at each ordinary
quote transition. Longer quotes scroll inside the clipped toolbar slot. The
animation hides in tight windows and can be customised at the top of
`deckmacro_studio.py`.

## Validation

The public-beta automated suite includes subprocess Preview, debugger line
stepping, cancellation, API folders, quote animation logic and fake-device
runtime checks. A full on-device hardware and GUI validation of the release
bundle has not yet been completed.

To run the tests from the DeckMacro directory:

```bash
python3 -m unittest discover -s tests -v
```
