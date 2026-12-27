# DeckMacro Studio — Command expansion

Studio's public Python API now has 44 methods. Every method is searchable in
the API inspector, has autocomplete, a technical explanation and code example,
and **Bravo's Dummy dum dum explanation**. The new Native tab covers the original
18 action IDs separately. Regular DeckMacro's interface remains unchanged.

## Commands by category

- Keyboard: `press`, `hold`, `key_down`, `key_up`, `key_held`, `key_code`, `type_text`
- Mouse: `click`, `double_click`, `mouse_down`, `mouse_up`, `mouse_held`,
  `move`, `move_to`, `drag_to`, `mouse_position`, `scroll`, `scroll_horizontal`
- Flow: `wait`, `wait_ms`, `running`, `release_inputs`, `stop`
- Hotkeys: `on_hotkey`, `off_hotkey`, `poll_hotkeys`, `listen`
- Modules: `run_macro`, `run_file`, `run_actions`, `action`, `list_macros`, `available_actions`
- Vision: `pixel`, `pixel_matches`, `wait_for_pixel`, `find_image`, `wait_for_image`,
  `screen_size`, `screen_bounds`, `sample_pixels`, `find_pixel`, `wait_for_colour`, `screenshot`

## Holding keys independently

Unlike `hold("W", 2)`, which waits for the hold to finish, `key_down("W")`
lets the next line run immediately. Use a matching key_up to release it.
The runner also cleans up virtual inputs at the end of a session.

```python
def main(dm):
    dm.key_down("W")
    try:
        dm.move(100, 0)
        dm.wait(.5)
    finally:
        dm.key_up("W")
```

`key_held` and `mouse_held` report virtual holds, not the state of your
physical input devices.

## Text and mouse

```python
def main(dm):
    dm.type_text("Hello from DeckMacro!", layout="uk")
    dm.press("ENTER")
    dm.wait_ms(250)
```

Text entry defaults to UK QWERTY, with US QWERTY available. Match your desktop
layout, turn Caps Lock off and release modifiers first. ASCII, Enter, Tab,
and the UK pound sign are supported; arbitrary Unicode is not.

`drag_to(x, y, duration=.3)` moves to a logical desktop point, and
`mouse_position()` queries that position where the backend supports it.

## Vision

```python
def main(dm):
    point = dm.find_pixel("#FF0000", region=(0, 0, 500, 500),
                          desktop_coordinates=True)
    if point is not None:
        dm.move_to(*point)
```

Vision requires explicit monitor sharing. A search region is
`(x, y, width, height)` in screenshot pixels. The optional
`desktop_coordinates=True` converts matching points to logical desktop mouse
coordinates when monitor geometry is available. PNG matching is exact.
`screen_size()` describes capture pixels; `screen_bounds()` describes logical
desktop geometry. `sample_pixels()` reads multiple points from a single frame.
`screenshot("capture.png")` saves a PNG; overwrite requires explicit opt-in.

## Hotkeys and modules

`off_hotkey` removes a binding. `poll_hotkeys` processes queued events inside
your own loop instead of waiting in `listen`. Physical hotkeys are passive
and the safety shortcuts remain reserved.

The Native tab lists all 18 bundled native action IDs and examples. Use
Discover installed actions to load the actual registry including trusted
third-party action plugins; external plugin parameters need their own
documentation. `dm.available_actions()` returns the live registry IDs.
`dm.list_macros()` returns saved macro names.

## Preview and limits

Preview simulates DeckMacro API calls: no real input, screen capture, physical
hotkeys or screenshot writes. Its screen dimensions and pixel results are
synthetic. Ordinary Python still executes normally, so run only trusted code.
The regular F12 and emergency stop behavior remains in place for Live runs.

This is the command baseline, not full AutoHotkey compatibility. Window
management, physical input queries, clipboard, OCR and background services
are potential future additions. Python itself handles variables, control flow,
functions and normal file operations.

## Verification

Run `python3 -m unittest discover -s tests -v` in the DeckMacro folder.
The tests use fake devices and screenshots, and do not actuate your desktop.
Live KDE Wayland and Steam Deck testing is still required.
