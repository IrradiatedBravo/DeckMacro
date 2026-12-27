# DeckMacro Studio — Phase 1: Input and events

This update adds 17 public functions, for a total of 61, without removing the
previous 44 or the 18 original native action IDs. All are in the API inspector,
autocomplete, examples and Bravo's Dummy dum dum explanation. Regular
DeckMacro retains its own GUI and macro formats.

## New commands

| Category | Functions |
|---|---|
| Keyboard hotkeys | enable_hotkey, list_hotkeys |
| Timers and events | set_timer, cancel_timer, list_timers, poll_events |
| Physical input | input_devices, input_held, wait_for_input, on_input, off_input, enable_input, list_input_bindings, controller_axis, map_input |
| Flow/defaults | pause, set_input_timing |

The existing on_hotkey accepts an optional `when` predicate. Existing
`wait`, `wait_ms`, `listen` and `poll_hotkeys` now also dispatch events and
timers. Callback functions take no arguments. Default press, click, text and
mouse-move durations can be configured; explicit arguments and native actions
are unchanged. The initial defaults are unchanged.

## Timers

```python
def main(dm):
    timer = dm.set_timer(1, lambda: print("Tick"))
    dm.wait(5)
    dm.cancel_timer(timer)
    print("Done")
```

Timers use seconds, minimum .01; `repeat=False` runs a callback once.
Timer callbacks and input callbacks are serialized on the script thread.
Repeating timers schedule their next run after completion, not at a fixed wall
clock rate; missed ticks are not replayed. No callback executes inside a native
hold, recorded macro, vision operation or arbitrary Python computation. Use
`dm.wait`, `dm.listen` or `dm.poll_events` to give the event loop a chance to
run. A callback's own waits are interruptible but never recursively dispatch
another callback. A bounded queue discards excessive physical events.

## Physical versus virtual state

```python
def main(dm):
    print(dm.input_devices())
    print(dm.input_held("SPACE"))
    print(dm.input_held("MOUSE_LEFT"))
    print(dm.key_held("SPACE"))  # DeckMacro virtual hold, not your actual key
```

Only currently readable physical evdev interfaces are enumerated. DeckMacro
virtual output and sysfs virtual devices are excluded. There are no new root
or permission changes. Device paths may change after reconnect; enumerate again.
The script reads named inputs on demand and does not store keystroke history.
Unavailable inputs raise an error rather than reporting a false state.
Controller support depends on physical evdev exposure. Steam Input devices
that exist only as virtual controllers are not included, and virtual gamepad
output is not implemented.

`wait_for_input("SPACE", pressed=False, timeout=5)` waits for the current
state, not a queued press/release event. State polling can miss very brief taps.

## Passive input events and mappings

```python
def main(dm):
    press = dm.on_input("F6", lambda: print("F6 down"))
    release = dm.on_input("F6", lambda: print("F6 up"), event="release")
    dm.on_input("WHEEL_UP", lambda: print("Wheel up"))
    dm.listen()
```

The binding does not intercept or suppress the physical event. Use Linux key
names, MOUSE_LEFT / MOUSE_RIGHT / MOUSE_SIDE, BTN_SOUTH etc., or WHEEL_UP /
WHEEL_DOWN / WHEEL_LEFT / WHEEL_RIGHT. Wheel directions have only press events.
A chord can use modifiers plus one trigger, e.g. CTRL+MOUSE_LEFT; extra
modifiers are allowed for on_input, and required modifiers must still be held
at a release event. A device filter applies to every key in that chord.
Controllers are queried using `dm.controller_axis("ABS_X")` (or a device path
from input_devices). Values map the reported bounds linearly to -1..1,
including triggers; `normalized=False` returns the raw driver value.
Auto-repeat is ignored for press/release triggers. High-resolution-only wheel
events are not currently supported.

`dm.map_input("MOUSE_SIDE", "SPACE")` additionally taps SPACE when the
physical side button is pressed; the side button still reaches the focused
app. This is a passive mapping, NOT full key replacement. Exclusive grabs
and globally blocking keyboard/mouse input are deliberately not included.
Context predicates can use Python state, but window-specific predicates will
need the next window-management update.

Bindings can be removed or temporarily disabled by their returned ID. A
generation check discards stale queued events on disable, disconnect or
dropped synchronization. Selected-device event bindings compare device
identity, not just the event-number path.

## Pause, stop and safety

```python
def main(dm):
    dm.key_down("W")
    dm.wait(.5)
    dm.pause("F8")
    print("Resumed; W was released and stays released")
```

Pause releases every virtual hold, discards pending triggers and freezes timer
deadlines until a new physical F8 press (or supplied resume chord). If that
key is already down it must first be released. An optional timeout returns
False and resumes; a fresh press returns True. Resume is polled, so hold the
resume key briefly. F12 and Ctrl+Shift+F11 remain independently monitored.
Configured Run/Record/Stop shortcuts and F11/F12 cannot be registered as new
input triggers. Stop will cancel waits and release virtual inputs. Scripts
are trusted Python, not a sandbox.

## Preview and testing

Preview does not open hardware. It reports simulated released input state,
zero axis values, empty physical device lists and no physical callbacks.
Pause immediately simulates release/resume. Timers use real timing; waits are
shortened only when no timers exist. Ordinary Python still executes normally.

Open examples/phase1_smoke.py in Studio, select Live, then Run. After the
countdown, F6 press/release should print corresponding messages. F7 prints
the current F6 state. The repeating timer prints every second. F12 stops.
The test prints only; it does not inject input. If F6/F7 are configured as
reserved shortcuts, change the test's keys. Use a keyboard with F12 available.

The automated suite uses fake physical and virtual devices, and verifies state,
mapping, timers, predicates, cancellation, dropped-sync/reconnect behavior,
cleanup, Preview and all API documentation. Run:
`python3 -m unittest discover -s tests -v` from the project.
Live SteamOS validation remains necessary.
