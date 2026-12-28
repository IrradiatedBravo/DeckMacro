# DeckMacro developer guide

## Architecture and loading

The main application owns Tkinter, macro editing, recording and playback lifecycle. `deckmacro_editor.py` renders the scrollable palette and sequential circuit connections. `deckmacro_core.py` owns shared input/device utilities. Pointer, cursor tracking and hotkeys are separate modules. `deckmacro_api.Registry` imports standard modules first, then optional flat modules from `functions/`, then trusted packages in `plugins/<name>/` with `__init__.py` and `actions.py`. Names must be valid Python identifiers and not start with `_`. Restart to discover a new module. Optional module errors are reported; missing or failing required built-ins block startup. Duplicate saved action IDs are rejected.

**Trust boundary:** extensions execute Python in the app process, including at import. No sandbox, signature verification or plugin manager is provided. Only install code you trust. Do not perform I/O or start background workers merely on import. Vision native capture is isolated in subprocesses to reduce crash impact; this does not sandbox arbitrary plugin code.

## Action API v1

Export `ACTIONS` (a tuple of `deckmacro_api.ActionSpec` instances) and optionally `API_VERSION = 1`.

| ActionSpec field | Contract |
| --- | --- |
| types | Tuple of globally unique saved action IDs; first is the addable type |
| label | Sidebar label or `None` for a non-addable/legacy action |
| order | Integer ordering in palette |
| prompt(root, old) | UI-thread Tk dialog; returns JSON-compatible action dict or None on cancel |
| validate(action) | Raise ValueError for invalid parameters; no inputs or UI |
| describe(action) | Return `(label, details)` |
| execute(ctx, action) | Worker-thread execution; never call Tk directly |
| key_codes(action) | Optional iterable of all required keyboard codes, declared before virtual device creation |
| needs_absolute(action) | Optional predicate indicating pointer backend requirement |

Example package `plugins/demo_wait/__init__.py` (empty) and `plugins/demo_wait/actions.py`:

```python
from tkinter import simpledialog
from deckmacro_api import ActionSpec

API_VERSION = 1
KIND = 'demo.wait_tenths'

def prompt(root, old=None):
    n = simpledialog.askinteger('Demo wait', 'Tenths of a second:',
        initialvalue=old['tenths'] if old else 5,
        minvalue=0, maxvalue=600, parent=root)
    return None if n is None else {'type': KIND, 'tenths': n}

def validate(a):
    n = a.get('tenths')
    if type(n) is not int or not 0 <= n <= 600:
        raise ValueError('Expected 0–600 tenths.')

def describe(a):
    return 'Demo wait', f"{a['tenths']} tenths"

def execute(ctx, a):
    ctx.wait(a['tenths'] / 10)

ACTIONS = (ActionSpec((KIND,), '+ Demo wait', 200,
                      prompt, validate, describe, execute),)
```

This is an illustrative API example, not an installed plugin. Do not reuse `example.wait_ms`: that ID and `functions/example_wait.py` belong to the built-in millisecond delay. The Message action has its own special editor and explicit supported-field schema; arbitrary plugin parameters are not automatically message-addressable.

## Playback services and safety

- `ctx.cancelled`: cancellation flag; `ctx.wait(seconds)` returns true on stop.
- `ctx.emit(events)`: synchronized `[event_type, code, value]` triples for supported EV_KEY down/up or EV_REL axes. Declare keyboard capabilities beforehand.
- `ctx.hold(codes, seconds)`: interruptible hold with tracked release. Prefer it to independent virtual devices.
- `ctx.absolute.move(x, y)` / `.position()`: prepared pointer adapter, where available. Declare `needs_absolute` first.
- `ctx.vision_signal`: current circuit result; `.found` is circuit truth, `.position()` resolves a valid detected target or raises.
- `ctx.vision_session`: shared capture session when the core has recognised a vision-requiring action. `Registry.needs_vision` currently enumerates built-in Vision IDs/legacy conditions; there is no general vision-needs declaration in ActionSpec yet. Do not assume a third-party action receives a session automatically.

Return promptly on stop, bound all blocking I/O, and use `try/finally` for cleanup. Do not call Tk from workers, intercept emergency shortcuts, or signal unrelated processes. Normal Stop and emergency safe exit use central cleanup; native helper termination is scoped to the specific child. Test failures as well as happy paths. Cooperative cancellation cannot protect against every defective extension.

## Data and execution semantics

Macros are JSON lists of action dictionaries. Preserve existing type IDs. `action_id` is a stable row identifier used for Message targets; do not regenerate it during edits. `signal_gate` stores `found` or `missing`; `combine` stores the signal operation. Registry validates sequence links and messages before playback. Linked actions execute through the existing ActionSpec callbacks. An unlinked non-detector ends a circuit. Binary gates combine adjacent signals left-to-right on one frame. No nested or arbitrary graph edges are implemented.

The run copies macro data before execution. Message changes allowed fields on that copy, and the core precomputes input requirements. Do not extend Message to alter device capabilities or capture lifecycle without updating preparation and validation. Legacy embedded reaction IDs and `vision_condition` remain supported for loading old macros; their hidden registration is deliberate. Older app versions may not interpret newer macro metadata safely.

## Development and validation

Keep standard modules in `functions/`; put larger extensions in their own package. Vision sources and guide live in `plugins/vision/`. Use `python3 -m compileall -q deckmacro.py deckmacro_api.py deckmacro_core.py deckmacro_editor.py functions plugins` as a syntax check; it is not a functional test. Test registry discovery and duplicate handling, validation/JSON round trips, fake input cancellation, GUI dialogs, and live SteamOS separately. Preserve backups before updates and keep release packages free of caches, local logs, archives, credentials, private macros and screenshots. Do not publish a license or claim universal support without a separate decision.

## 2.0 development preview architecture

The Studio now delegates playback to `deckmacro_runtime.play_plan`.
`RuntimeSession` owns input devices, a per-user playback lock, lazy absolute
pointer and Vision backends, and final cleanup. Registry and ActionSpec v1
remain in place. The legacy `deckmacro_core.py` utilities are retained to
avoid breaking imports. Recording and Tk lifecycle remain in the Studio.

`MacroLibrary.compile` snapshots nested named JSON lists into a Plan tree
before playback. Each call site has an independent private action list.
It rejects recursive/missing links, limits depth and aggregate size, and
validates every sequence. Execution preserves parent signal and Message
scope on return. Input and capture are shared within a session. The Studio
snapshots once per run; separate script calls load their module dependencies
at each invocation. Loop mutations persist in the current plan only.

The optional script hotkey adapter extends the same physical Listener
without changing Studio's original default shortcuts. Only registered keys
and modifiers are used for custom bindings, no keystroke logging or grabs.
Callbacks run on the script thread; a bounded queue drops overflow.

The script process executes user-authored Python, not a sandbox. The guarded
runner checks physical stop readiness before opening input devices and
running main(dm). The Studio and runner share the lock. Scripts use cooperative
cancellation; the IDE can terminate only its own child if it fails to exit.
The current script runtime is not a system service. Future daemon, compositor
adapters and standalone library packaging should build on RuntimeSession.

## Experimental OCR

`plugins/vision/neural.py` implements a standard-library dense classifier; `ocr.py` implements segmentation, confidence checks, and font profiles; `ocr_model.py` contains trained weights. Studio exposes the five OCR methods through its existing Automation API, catalog and Preview runner. See [OCR guide](OCR_GUIDE.md).
