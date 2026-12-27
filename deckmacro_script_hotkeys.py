"""Bounded, serial hotkey/timer dispatcher; worker threads never invoke user code."""
from dataclasses import dataclass
from deckmacro_core import E, parse_keys
from deckmacro_event_queue import EventDispatcher
from deckmacro_hotkeys import reserved_codes

MODIFIERS = {E.KEY_LEFTCTRL, E.KEY_RIGHTCTRL, E.KEY_LEFTSHIFT, E.KEY_RIGHTSHIFT,
             E.KEY_LEFTALT, E.KEY_RIGHTALT, E.KEY_LEFTMETA, E.KEY_RIGHTMETA}

@dataclass
class Binding:
    chord: str
    callback: object
    when: object = None
    enabled: bool = True
    generation: int = 0

class ScriptHotkeys(EventDispatcher):
    def __init__(self, prefs):
        super().__init__()
        self.reserved = reserved_codes(prefs)
        self.bindings = {}

    def _key(self, chord):
        codes = parse_keys(chord)
        primary = codes[-1]
        mods = frozenset(codes[:-1])
        if primary in MODIFIERS or not mods <= MODIFIERS or set(codes) & self.reserved:
            raise ValueError('Use modifiers followed by one non-reserved key. Run, Record, Stop, F11 and F12 are reserved.')
        return (mods, primary)

    def bind(self, chord, callback, when=None):
        if not callable(callback) or (when is not None and not callable(when)):
            raise TypeError('Hotkey callback and optional predicate must be callable.')
        key=self._key(chord)
        with self.lock:
            if key in self.bindings:raise ValueError('Hotkey already registered.')
            if len(self.bindings)>=64:raise ValueError('At most 64 hotkey bindings per script.')
            self.bindings[key] = Binding(chord,callback,when)

    def unbind(self, chord):
        key=self._key(chord)
        with self.lock:return self.bindings.pop(key,None) is not None

    def enable(self,chord,enabled=True):
        if type(enabled) is not bool:raise ValueError('enabled must be boolean.')
        key=self._key(chord)
        with self.lock:
            b=self.bindings.get(key)
            if b is None:return False
            b.enabled=enabled;b.generation+=1
            return True

    def list_hotkeys(self):
        with self.lock:return [{'chord':b.chord,'enabled':b.enabled} for b in self.bindings.values()]

    def codes(self):
        with self.lock:
            return {primary for _,primary in self.bindings} | (MODIFIERS if self.bindings else set())

    def dispatch(self, code, held):
        key = (frozenset(held & MODIFIERS), code)
        with self.lock:
            b = self.bindings.get(key)
            if b is None or not b.enabled:return
            generation=b.generation
        def invoke():
            with self.lock:
                current=self.bindings.get(key)
                valid=current is b and b.enabled and b.generation==generation
            if valid and (b.when is None or b.when()):b.callback()
        self.enqueue(invoke)

