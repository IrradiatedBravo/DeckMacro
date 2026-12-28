"""Display-only automation API catalogue: independent of device dependencies."""
from dataclasses import dataclass
import re

@dataclass(frozen=True)
class Entry:
    name: str
    group: str
    signature: str
    description: str
    example: str

ENTRIES = (
    Entry('press','Keyboard','press(keys, duration=None)','Tap one key or a chord. Use Linux key names or aliases such as CTRL, SHIFT, ALT and SUPER. Duration is in seconds. Omit it to use the configured default (initially .08).','dm.press("CTRL+A")'),
    Entry('hold','Keyboard','hold(keys, seconds)','Hold a key or chord; releases on completion or cancellation.','dm.hold("W", 1)'),
    Entry('click','Mouse','click(button="LEFT", duration=None)','Click LEFT, RIGHT or MIDDLE. Duration is in seconds. Scripts also support SIDE, EXTRA, FORWARD, BACK and TASK. Default duration is initially .1 seconds and configurable.','dm.click("LEFT")'),
    Entry('move','Mouse','move(dx, dy, duration=None)','Relative input displacement. Positive X is right and positive Y is down. Not necessarily screen pixels. Omit duration to use the configured default (initially 0).','dm.move(100, -50)'),
    Entry('move_to','Mouse','move_to(x, y, duration=None)','Move to logical desktop coordinates. Positive duration enables smooth motion. Omit duration to use the configured default (initially 0).','dm.move_to(500, 300, .2)'),
    Entry('scroll','Mouse','scroll(steps)','Positive wheel steps scroll up, negative steps scroll down.','dm.scroll(3)'),
    Entry('wait','Flow','wait(seconds)','Interruptible delay. Prefer this to time.sleep inside automation scripts. Also dispatches pending events and due timers on the script thread.','dm.wait(.5)'),
    Entry('running','Flow','running()','Return false after Stop. Use as the condition for a long-running loop.','while dm.running():\n    dm.wait(.1)'),
    Entry('run_macro','Modules','run_macro(name)','Run a named DeckMacro library module. Nested linked modules are resolved at the start of this call.','dm.run_macro("My module")'),
    Entry('run_file','Modules','run_file(path)','Run a saved DeckMacro JSON sequence, resolving nested named modules.','dm.run_file("macro.json")'),
    Entry('run_actions','Modules','run_actions(actions)','Execute a complete native action sequence, including any circuit and Message state.','dm.run_actions([{"type": "delay", "seconds": .5}])'),
    Entry('action','Modules','action(kind, **parameters)','Invoke a registered native or plugin action. Use run_actions for multi-row logic.','dm.action("delay", seconds=.5)'),
    Entry('on_hotkey','Hotkeys','on_hotkey(chord, callback, *, when=None)','Register a passive physical shortcut. Callback takes no arguments; call listen() to dispatch. F11, F12 and configured Run/Record/Stop are reserved. Optional when is a zero-argument predicate evaluated at dispatch.','dm.on_hotkey("CTRL+G", lambda: dm.press("H"))'),
    Entry('listen','Hotkeys','listen()','Dispatch registered hotkey callbacks sequentially until Stop. Also dispatches input-event bindings and timers.','dm.listen()'),
    Entry('pixel','Vision','pixel(x, y)','Return an RGB tuple at a screenshot coordinate. Shares an explicitly authorised monitor.','print(dm.pixel(100, 100))'),
    Entry('pixel_matches','Vision','pixel_matches(x, y, colour, tolerance=0)','Check an RGB hex colour at a screenshot pixel. Tolerance is 0–255 per channel.','dm.pixel_matches(100, 100, "#FF0000")'),
    Entry('wait_for_pixel','Vision','wait_for_pixel(x, y, colour, timeout=30, interval=.2, tolerance=0)','Wait interruptibly for a pixel. Returns True on match or False on timeout.','dm.wait_for_pixel(100, 100, "#FF0000", timeout=10)'),
    Entry('ocr','Vision','ocr(region, *, profile=None, threshold=None, polarity="light", alphabet=None, min_confidence=.65, detailed=False, adaptive=False)','Read Latin text (adaptive=True for tiny UI labels) in a capture-pixel region (x,y,w,h). Returns text or None if uncertain. detailed=True returns text, confidence, verification and glyph boxes. Optional JSON font profile, brightness threshold and allowed characters.','print(dm.ocr((100, 100, 300, 40)))'),
    Entry('ocr_find','Vision','ocr_find(text, region, *, profile=None, threshold=None, polarity="light", min_confidence=.65, case_sensitive=False, desktop_coordinates=False)','Find verified text in a small region; return centre or None. No input is sent. Optional logical desktop coordinates.','point = dm.ocr_find("Ready", (900, 900, 300, 80))'),
    Entry('ocr_wait','Vision','ocr_wait(text, region, timeout=30, interval=.2, *, profile=None, threshold=None, polarity="light", min_confidence=.65, case_sensitive=False, desktop_coordinates=False, confirmations=2)','Wait for verified text at a stable point in consecutive frames. Stops on timeout or physical Stop; returns centre or None.','point = dm.ocr_wait("Ready", (900, 900, 300, 80), timeout=10)'),
    Entry('ocr_number','Vision','ocr_number(region, *, profile=None, threshold=None, polarity="light", min_confidence=.65)','Read a fully verified signed integer or decimal. Returns int, float or None. No guessing missing or ambiguous digits.','value = dm.ocr_number((100, 100, 100, 30))'),
    Entry('ocr_train','Vision','ocr_train(region, text, profile, *, threshold=None, polarity="light")','Teach the OCR engine the exact glyphs in the supplied labelled text crop. Save a local JSON profile after segmentation validation. No raw screen images stored.','dm.ocr_train((100, 100, 300, 40), "Ready", "hud-font.json")'),
    Entry('find_image','Vision','find_image(path, *, desktop_coordinates=False, region=None)','Search the selected monitor for an exact PNG. Returns image centre or None. Set desktop_coordinates=True for move_to. Optional region=(x,y,width,height).','point = dm.find_image("target.png", desktop_coordinates=True)'),
    Entry('wait_for_image','Vision','wait_for_image(path, timeout=30, interval=.2, *, desktop_coordinates=False, region=None)','Wait for an exact PNG. Returns image centre or None on timeout; optional desktop coordinate conversion. Optional screenshot region=(x,y,width,height).','point = dm.wait_for_image("target.png", timeout=10)'),
)
ENTRIES += (
    Entry('key_down','Keyboard','key_down(keys)','Hold one or more virtual keyboard keys across subsequent commands. Release with key_up; all held keys are released on normal cleanup.','dm.key_down("W")'),
    Entry('key_up','Keyboard','key_up(keys)','Release specified virtual keyboard keys previously held by key_down. Accepts a chord.','dm.key_up("W")'),
    Entry('key_held','Keyboard','key_held(keys)','Return True if all specified keys are held by this virtual context. Does not read physical keyboard state.','print(dm.key_held("W"))'),
    Entry('key_code','Keyboard','key_code(key)','Convert a single Linux key name to a numeric native action code.','code = dm.key_code("SPACE")'),
    Entry('type_text','Keyboard','type_text(text, interval=None, *, layout="uk")','Type UK or US QWERTY text with a delay between characters. Supports ASCII, Enter, Tab and UK £; the focused desktop layout must match and Caps Lock must be off. Rejects unsupported characters before typing. Default interval is initially .03 seconds and configurable.','dm.type_text("Hello, world!", layout="uk")'),
    Entry('mouse_down','Mouse','mouse_down(button="LEFT")','Keep a virtual mouse button held across subsequent commands. Supports LEFT, RIGHT, MIDDLE, SIDE, EXTRA, FORWARD, BACK and TASK.','dm.mouse_down("LEFT")'),
    Entry('mouse_up','Mouse','mouse_up(button="LEFT")','Release a mouse button held by this virtual context.','dm.mouse_up("LEFT")'),
    Entry('mouse_held','Mouse','mouse_held(button="LEFT")','Return True if the specified virtual mouse button is currently held.','print(dm.mouse_held("LEFT"))'),
    Entry('double_click','Mouse','double_click(button="LEFT", interval=.08)','Send two click actions with an interruptible gap, in seconds. Desktop double-click recognition depends on system settings.','dm.double_click("LEFT")'),
    Entry('drag_to','Mouse','drag_to(x, y, button="LEFT", duration=.3)','Hold a button, smoothly move to a logical desktop point, then release newly held buttons.','dm.drag_to(500, 300)'),
    Entry('mouse_position','Mouse','mouse_position()','Return current logical desktop X,Y coordinates if supported by the pointer backend.','x, y = dm.mouse_position()'),
    Entry('scroll_horizontal','Mouse','scroll_horizontal(steps)','Emit horizontal wheel steps. Positive/negative values are opposite directions; application handling may vary.','dm.scroll_horizontal(3)'),
    Entry('release_inputs','Flow','release_inputs()','Release all keyboard keys and mouse buttons held by this script, including explicit holds.','dm.release_inputs()'),
    Entry('wait_ms','Flow','wait_ms(milliseconds)','Interruptible delay in milliseconds (1000 ms = 1 second).','dm.wait_ms(250)'),
    Entry('stop','Flow','stop()','Request cancellation, release all virtual inputs and end the script.','dm.stop()'),
    Entry('off_hotkey','Hotkeys','off_hotkey(chord)','Remove a registered physical shortcut. Returns True if it existed. Queued triggers for removed bindings are discarded.','dm.off_hotkey("CTRL+G")'),
    Entry('poll_hotkeys','Hotkeys','poll_hotkeys(timeout=0, max_callbacks=32)','Process pending shortcut callbacks without blocking indefinitely. Also processes input callbacks and timers. Timeout is in seconds when waiting for the first event; returns the number of queued triggers processed.','dm.poll_hotkeys(timeout=.1)'),
    Entry('list_macros','Modules','list_macros()','List the names of saved reusable DeckMacro modules. No actions are executed.','print(dm.list_macros())'),
    Entry('available_actions','Modules','available_actions()','List action IDs from the runtime registry, including installed action plugins.','print(dm.available_actions())'),
    Entry('screen_size','Vision','screen_size()','Return width and height of the selected shared screenshot in capture pixels.','width, height = dm.screen_size()'),
    Entry('screen_bounds','Vision','screen_bounds()','Return logical desktop (x, y, width, height) for the shared monitor if the compositor reports geometry.','print(dm.screen_bounds())'),
    Entry('sample_pixels','Vision','sample_pixels(points)','Capture one screenshot and read RGB values for a list of (x,y) screenshot pixel coordinates, in the same order.','colours = dm.sample_pixels([(100, 100), (200, 200)])'),
    Entry('find_pixel','Vision','find_pixel(colour, region=None, tolerance=0, *, desktop_coordinates=False)','Find the first matching colour in the full selected capture or (x,y,width,height) region. Returns a point or None. Optional desktop coordinate conversion.','point = dm.find_pixel("#FF0000", region=(0, 0, 500, 500))'),
    Entry('wait_for_colour','Vision','wait_for_colour(colour, region=None, timeout=30, interval=.2, tolerance=0, *, desktop_coordinates=False)','Wait for a matching pixel somewhere inside a screenshot or region. Returns a point or None on timeout.','point = dm.wait_for_colour("#FF0000", timeout=10)'),
    Entry('screenshot','Vision','screenshot(path, region=None, *, overwrite=False)','Save a PNG from the explicitly shared monitor, optionally cropped to a screenshot region. Existing files are protected unless overwrite=True. Returns the saved path.','dm.screenshot("capture.png", region=(0, 0, 300, 200))'),
)

ENTRIES += (
    Entry('enable_hotkey','Hotkeys','enable_hotkey(chord, enabled=True)','Enable or disable a registered keyboard chord without deleting it. Pending triggers are invalidated.','dm.enable_hotkey("CTRL+G", False)'),
    Entry('list_hotkeys','Hotkeys','list_hotkeys()','List registered keyboard shortcuts as dictionaries with chord and enabled fields.','print(dm.list_hotkeys())'),
    Entry('set_timer','Events','set_timer(interval, callback, *, repeat=True)','Schedule a zero-argument callable in seconds (minimum .01). Repeating timers schedule their next run after the callback finishes. Runs at wait, listen or poll checkpoints, never concurrently.','timer = dm.set_timer(1, lambda: print("Tick"))'),
    Entry('cancel_timer','Events','cancel_timer(timer_id)','Remove a timer by returned ID. Returns True if it existed. Does not interrupt a callback already running.','dm.cancel_timer(timer)'),
    Entry('list_timers','Events','list_timers()','List active timer IDs, intervals and repeat flags.','print(dm.list_timers())'),
    Entry('poll_events','Events','poll_events(timeout=0, max_callbacks=32)','Dispatch pending input and keyboard callbacks and due timers serially. Same dispatcher as poll_hotkeys. Timeout is seconds.','dm.poll_events(timeout=.1)'),
    Entry('input_devices','Physical input','input_devices()','List readable physical devices as dictionaries containing path, name and kinds. DeckMacro virtual devices are excluded.','print(dm.input_devices())'),
    Entry('input_held','Physical input','input_held(chord, *, device=None)','Query whether the named physical key, button or chord is currently held. Use MOUSE_LEFT or Linux BTN_SOUTH etc.; optional device path. Raises when the input is unavailable.','print(dm.input_held("SPACE"))'),
    Entry('wait_for_input','Physical input','wait_for_input(chord, pressed=True, timeout=30, interval=.05, *, device=None)','Poll for a physical press or release state. Returns True if the requested state is reached, False on timeout. State polling may miss very short taps.','dm.wait_for_input("SPACE", pressed=False, timeout=5)'),
    Entry('on_input','Physical input','on_input(chord, callback, *, event="press", device=None, when=None)','Opt-in passive press/release bindings for keyboard, mouse, controller buttons and wheel directions. Callback takes no arguments. Device filter applies to the whole chord. Modifier(s) plus one trigger; optional predicate at dispatch. No original input suppression.','binding = dm.on_input("MOUSE_SIDE", lambda: print("Side button!"))'),
    Entry('off_input','Physical input','off_input(binding_id)','Remove the physical event binding by ID. Queued triggers are invalidated.','dm.off_input(binding)'),
    Entry('enable_input','Physical input','enable_input(binding_id, enabled=True)','Temporarily enable or disable a physical event binding without deleting it. Invalidates queued triggers.','dm.enable_input(binding, False)'),
    Entry('list_input_bindings','Physical input','list_input_bindings()','List binding IDs, chords, event kind, selected device and enabled state.','print(dm.list_input_bindings())'),
    Entry('controller_axis','Physical input','controller_axis(axis, *, device=None, normalized=True)','Read one physical controller axis such as ABS_X. By default scale the reported min/max to -1..1; raw mode returns the driver value. Explicit device required when ambiguous.','print(dm.controller_axis("ABS_X"))'),
    Entry('map_input','Physical input','map_input(chord, keys, *, device=None, when=None)','Register a passive trigger that taps a virtual keyboard chord. Returns input binding ID; does not suppress the original physical event.','mapping = dm.map_input("MOUSE_SIDE", "SPACE")'),
    Entry('pause','Flow','pause(resume_key="F8", *, timeout=None, device=None)','Release virtual inputs and suspend queued callbacks/timers until a fresh physical resume-key press or optional timeout. Returns True on resume, False on timeout; Stop remains active. Resumption uses state polling.','dm.pause("F8")'),
    Entry('set_input_timing','Flow','set_input_timing(*, key_duration=None, mouse_duration=None, text_interval=None, move_duration=None)','Set per-script defaults in seconds for omitted durations in press, click, type_text, move and move_to. None leaves a setting unchanged. Saved native actions and explicit durations are unaffected.','dm.set_input_timing(key_duration=.1, mouse_duration=.08)'),
)

# The exact native action IDs used by the original visual macro tool. Every
# installed plugin can still be accessed through action() or run_actions().
# Static help below is only for the built-ins. Plugin IDs are discovered in
# the inspector and linked to their defining code rather than guessing schemas.
NATIVE_HELP = {
    'key':('Tap a keyboard key using its numeric Linux code.',
           'dm.action("key", code=dm.key_code("H"))','The old-school tap-one-key action. Use key_code to avoid guessing a random number.'),
    'combo':('Tap a chord of up to eight keyboard codes.',
             'dm.action("combo", codes=[dm.key_code("CTRL"), dm.key_code("A")])','Press a bunch of keys together; use press("CTRL+A") for a much easier way.'),
    'hold':('Hold keyboard codes or a mouse button. Keyboard target requires codes; mouse target requires button.',
            'dm.action("hold", target="keyboard", codes=[dm.key_code("W")], duration=1)','Glue your finger to W for one second. This is the original visual Hold action.'),
    'click':('Click LEFT, RIGHT or MIDDLE with the original fixed click timing.',
             'dm.action("click", button="LEFT")','Clicky clicky, the old DeckMacro edition.'),
    'move':('Move by relative input displacement with optional duration (seconds).',
            'dm.action("move", x=100, y=-20, duration=.1)','Move the mouse that way, not to an exact desktop spot.'),
    'position':('Move to a logical desktop coordinate. In a circuit, a position with source="match" uses the detected target plus offsets.',
                'dm.action("position", x=500, y=300, duration=.2)','Teleport or glide the mouse to a specific spot.'),
    'scroll':('Vertical mouse wheel steps.',
              'dm.action("scroll", amount=3)','Wheel goes up or down depending on the sign.'),
    'delay':('Interruptible wait duration, in seconds.',
             'dm.action("delay", seconds=.5)','Tell the macro to chill for half a second.'),
    'example.wait_ms':('Interruptible wait in milliseconds. Historical saved action ID.',
                       'dm.action("example.wait_ms", milliseconds=250)','Same wait thingy, but in milliseconds.'),
    'recorded':('Replay native EV_KEY and EV_REL frames. Frames contain dt in seconds and event triples. Existing recorded JSON is preferable to hand-authoring events.',
                'dm.run_actions([{"type": "recorded", "delay": 0, "frames": [{"dt": 0, "events": [[1, dm.key_code("H"), 1]]}, {"dt": .08, "events": [[1, dm.key_code("H"), 0]]}]}])','This is the raw stuff recorded by DeckMacro: when each key or mouse movement happens. Usually just record a macro and call it.'),
    'macro.call':('Invoke a named reusable module; nested references are resolved and checked for recursion before execution.',
                   'dm.action("macro.call", name="My module")','Run another macro instead of copying a giant sequence.'),
    'message':('Change a supported field on another row by stable action_id. Must be used within a complete sequence, not as an isolated action.',
               'dm.run_actions([{"type": "message", "target_id": "wait1", "field": "seconds", "value": .25}, {"type": "delay", "action_id": "wait1", "seconds": 1}])','Tell a later action to change its settings while the sequence is running. Here we change the wait from 1 second to .25.'),
    'vision.pixel_wait':('Wait for an exact or tolerant fixed-coordinate RGB pixel. Timeout aborts this native macro action.',
                        'dm.action("vision.pixel_wait", x=100, y=100, colour="#FF0000", tolerance=0, timeout=10, interval=.2)','Wait until that one tiny pixel turns the colour you want. Native wait errors on timeout.'),
    'vision.image_wait':('Wait for an exact PNG at an absolute reference path; optionally restrict region. Timeout aborts the native action.',
                        'dm.action("vision.image_wait", path="/absolute/path/target.png", timeout=10, interval=.2)','Look for the exact PNG thingy until it appears or the timeout stops you. Replace the path.'),
    'vision.pixel_signal':('Check a pixel once and feed contiguous signal_gate rows in a full sequence. Combine modes include new, not, and, or, xor, nand, nor, xnor.',
                          'dm.run_actions([{"type": "vision.pixel_signal", "combine": "new", "detector": {"type": "vision.pixel_wait", "x": 100, "y": 100, "colour": "#FF0000", "tolerance": 0, "timeout": 1, "interval": .1}}, {"type": "key", "code": dm.key_code("H"), "signal_gate": "found"}])','Is the pixel the right colour? If yes, do the linked thing. You need the signal and linked row in the same sequence.'),
    'vision.image_signal':('Check an exact PNG once and feed contiguous signal_gate rows in a full sequence. Use an absolute reference path.',
                          'dm.run_actions([{"type": "vision.image_signal", "combine": "new", "detector": {"type": "vision.image_wait", "path": "/absolute/path/target.png", "timeout": 1, "interval": .1}}, {"type": "key", "code": dm.key_code("H"), "signal_gate": "found"}])','Find the picture and decide whether a linked action should happen. Put the whole lot in run_actions.'),
    'vision.pixel_react':('Legacy native standalone pixel reaction. Requires detector, then/else branch objects and repeat. Prefer ordinary Python if statements for new scripts.',
                         'dm.action("vision.pixel_react", detector={"type": "vision.pixel_wait", "x": 100, "y": 100, "colour": "#FF0000", "tolerance": 0, "timeout": 5, "interval": .2}, then={"original": False, "mode": "Click", "button": "LEFT", "duration": .1}, **{"else": {"original": False, "mode": "None"}}, repeat=False)','Old combined action: see a particular colour, then do a reaction. In new Python scripts, an if dm.pixel_matches(...) is much easier.'),
    'vision.image_react':('Legacy native standalone image reaction. Requires detector, then/else branches and repeat. Prefer find_image or wait_for_image for new scripts.',
                         'dm.action("vision.image_react", detector={"type": "vision.image_wait", "path": "/absolute/path/target.png", "timeout": 5, "interval": .2}, then={"original": False, "mode": "Click", "button": "LEFT", "duration": .1}, **{"else": {"original": False, "mode": "None"}}, repeat=False)','Old combined action: find the picture, then react. Use ordinary Python flow if writing something new.'),
}

BY_NAME={entry.name:entry for entry in ENTRIES}

def search(query):
    terms=query.casefold().split()
    return [entry for entry in ENTRIES if all(term in (entry.name+' '+entry.group+' '+entry.signature+' '+entry.description).casefold() for term in terms)]

# The basics are shortcuts to canonical API entries, not separate commands.
BASICS_FOLDER = 'The Basics.'
BASIC_NAMES = ('press','hold','type_text','click','move','move_to','wait','stop')
API_FOLDER_LABELS = {
    'Keyboard':'Keyboard',
    'Mouse':'Mouse',
    'Flow':'Flow & Safety',
    'Hotkeys':'Hotkeys',
    'Physical input':'Physical Input',
    'Events':'Timers & Events',
    'Vision':'Screen & Vision',
    'Modules':'Modules & Macros',
}


@dataclass(frozen=True)
class FolderHelp:
    description: str
    bravo: str


# Keyed by displayed folder name, not internal group IDs. The Basics is a
# shortcut collection: its overview intentionally covers multiple groups.
API_FOLDER_HELP = {
    BASICS_FOLDER: FolderHelp(
        "Start here if you are new to DeckMacro Studio. These shortcuts cover "
        "the actions needed for a simple script: press or hold keys, type text, "
        "click and move the mouse, wait between actions, and stop safely. The "
        "same commands also live in their normal categories.",
        "This is the starter kit. Tell the macro to boop a key, wiggle the mouse, "
        "click a thingy, chill for a second, then stop. You can make a simple "
        "macro without touching any of the fancy stuff."
    ),
    "Keyboard": FolderHelp(
        "Send keyboard input from your script: tap or hold keys and combinations, "
        "type supported text, or explicitly release keys. key_held checks keys "
        "held by this script, not the physical keyboard. Use Physical Input "
        "to read what you are actually pressing.",
        "Make the computer press keyboard thingies for you. press is a quick "
        "boop; hold keeps it down for a set time. key_down keeps it held until "
        "you release it. This folder does the pressing, not the listening."
    ),
    "Mouse": FolderHelp(
        "Control the pointer, buttons and wheel. Click, double-click, drag, "
        "hold or release mouse buttons, scroll, and inspect pointer position. "
        "move sends relative displacement; move_to targets logical desktop "
        "coordinates when the pointer backend supports it.",
        "This is the virtual mouse. Tell it to move a little bit with move, "
        "go to an exact desktop spot with move_to, click the thingy, or drag it "
        "somewhere else. It can scroll for you too."
    ),
    "Flow & Safety": FolderHelp(
        "Control how a script progresses and ends. Use interruptible waits, "
        "running checks, pauses, input timing defaults and safe stop or "
        "release commands. Prefer dm.wait to time.sleep in automation loops "
        "so pending events and timers can run and Stop remains responsive.",
        "This folder tells the macro WHEN to do stuff. Wait a moment, keep "
        "looping while it is running, pause for you, or let go of everything "
        "and stop. F12 is still your stop button."
    ),
    "Hotkeys": FolderHelp(
        "Register physical keyboard shortcuts that trigger your Python "
        "callbacks. Enable, disable, list or remove bindings. Call listen, "
        "wait or poll to dispatch queued callbacks; they run sequentially, "
        "not in parallel. Reserved Studio shortcuts cannot be reassigned here.",
        "Make a shortcut that does a thing when YOU press it. Bind Ctrl+G to "
        "a function, then tell the macro to listen for it. It's like giving your "
        "script extra buttons without making a whole new window."
    ),
    "Physical Input": FolderHelp(
        "Read available physical keyboards, mice and controllers. Query held "
        "keys or buttons, wait for input states, read controller axes, and "
        "register input callbacks or additive mappings. Device access must be "
        "available. These bindings observe the original input; they do not "
        "block it or replace it.",
        "Ask what you're actually pressing on your real keyboard, mouse or "
        "controller. Make the macro react when you press or release a thingy. "
        "A mapping can do an extra action, but your original button still works."
    ),
    "Timers & Events": FolderHelp(
        "Schedule one-shot or repeating callbacks, check active timers, "
        "cancel them, and process queued events. Timers and input callbacks "
        "are dispatched at wait, listen and poll checkpoints on the script "
        "thread. They do not run simultaneously or interrupt a busy function.",
        "Tell a little timer to do something every few seconds, or once later. "
        "You can switch it off when you're done. Think of it like a queue of "
        "jobs waiting for the macro to give them a turn."
    ),
    "Screen & Vision": FolderHelp(
        "Inspect an explicitly shared monitor: read pixels and colours, search "
        "for PNG images, take screenshots and wait for visual conditions. The "
        "experimental OCR commands read text and numbers or calibrate a font "
        "profile. Capture pixels and logical desktop coordinates can differ; "
        "always check uncertain results before sending input.",
        "Give your macro eyes. It can check if a thingy is red, find a picture, "
        "read some words or numbers, and wait until something appears. Then "
        "your own script decides what to do. It doesn't click just because "
        "it saw something."
    ),
    "Modules & Macros": FolderHelp(
        "Reuse saved DeckMacro modules or JSON macro files from Studio. "
        "Compose native action sequences and call registered plugin actions "
        "without rewriting the whole routine. List saved modules and available "
        "action IDs to discover what can be reused.",
        "Imagine you already made a macro that opens a menu. Instead of writing "
        "all those buttons again every time, just call that saved macro. "
        "You can make little reusable thingies and combine them into bigger "
        "scripts like Lego."
    ),
}

def api_folders(query=''):
    """Build ordered folder rows for the API browser without changing search or completion."""
    terms=query.casefold().split()
    basic=tuple(BY_NAME[name] for name in BASIC_NAMES)
    # The special folder acts as a shortcut collection. Hide duplicate search
    # results unless the user explicitly searches for the folder itself.
    if not terms:
        result=[(BASICS_FOLDER,basic)]
    elif any(term in ('basic','basics','basics.') for term in terms):
        other=[term for term in terms if term not in ('the','basic','basics','basics.')]
        matched=tuple(e for e in basic if all(term in (e.name+' '+e.group+' '+e.signature+' '+e.description).casefold() for term in other))
        return [(BASICS_FOLDER,matched)] if matched else []
    else:
        result=[]
    # Typing a complete displayed folder name is a direct folder lookup.
    exact_group=next((g for g,label in API_FOLDER_LABELS.items() if label.casefold()==query.strip().casefold()),None)
    if exact_group is not None:
        return [(API_FOLDER_LABELS[exact_group],tuple(sorted((e for e in ENTRIES if e.group==exact_group),key=lambda e:e.name)))]
    ordered_groups=list(API_FOLDER_LABELS)
    ordered_groups.extend(group for group in dict.fromkeys(e.group for e in ENTRIES) if group not in API_FOLDER_LABELS)
    for group in ordered_groups:
        label=API_FOLDER_LABELS.get(group,group)
        entries=tuple(sorted((e for e in ENTRIES if e.group==group and all(
            term in (label+' '+e.name+' '+e.group+' '+e.signature+' '+e.description).casefold()
            for term in terms)),key=lambda e:e.name))
        if entries:result.append((label,entries))
    return result

def completions(prefix):
    return sorted((e for e in ENTRIES if e.name.startswith(prefix)),key=lambda e:e.name)

def completion_prefix(line_before_cursor):
    match=re.search(r'\bdm\.([A-Za-z_][A-Za-z_0-9]*|)$',line_before_cursor)
    return None if match is None else match.group(1)

_FENCE = re.compile(r'\A[ \t]*```(?:python|py)?[ \t]*\r?\n(.*?)\r?\n[ \t]*```[ \t]*(?:\r?\n)?\Z',re.I|re.S)
def clean_paste(text):
    """Only remove a complete surrounding Python Markdown fence."""
    match=_FENCE.fullmatch(text)
    return match.group(1)+'\n' if match else text

def next_indent(line):
    leading=line[:len(line)-len(line.lstrip(' \t'))].expandtabs(4)
    return leading+('    ' if line.rstrip().endswith(':') else '')
