"""DeckMacro action API v1. Trusted Python modules run in the app process."""
from dataclasses import dataclass
from importlib import import_module
from pathlib import Path
from typing import Callable
from deckmacro_core import E, MOUSE_BUTTONS, AXES, MAX_EVENTS

API_VERSION = 1
SIGNAL_TYPES = ('vision.pixel_signal','vision.image_signal')
SIGNAL_START_MODES = ('new', 'not')
BUILTINS = {'keyboard', 'movement', 'click', 'hold', 'scroll', 'wait', 'recorded', 'example_wait', 'macro_call'}

@dataclass(frozen=True)
class ActionSpec:
    types: tuple[str, ...]
    label: str | None
    order: int
    prompt: Callable
    validate: Callable
    describe: Callable
    execute: Callable
    key_codes: Callable = lambda action: ()
    needs_absolute: Callable = lambda action: False

class Registry:
    def __init__(self):
        self.actions = {}
        self.buttons = []
        self.errors = []
        self.modules = []

    def register(self, specs):
        pending = {}
        buttons = []
        for spec in specs:
            if not isinstance(spec, ActionSpec) or not isinstance(spec.types, tuple) or not spec.types:
                raise ValueError('Expected ActionSpec with at least one action ID.')
            if spec.label is not None and (not isinstance(spec.label, str) or not spec.label.strip()):
                raise ValueError('Invalid toolbar label.')
            if type(spec.order) is not int:
                raise ValueError('Invalid toolbar order.')
            if not all(callable(getattr(spec, n)) for n in ('prompt','validate','describe','execute','key_codes','needs_absolute')):
                raise ValueError('Action callbacks must be callable.')
            for kind in spec.types:
                if not isinstance(kind, str) or not kind or kind in self.actions or kind in pending:
                    raise ValueError(f'Invalid or duplicate action ID: {kind}')
                pending[kind] = spec
            if spec.label: buttons.append(spec)
        if not pending: raise ValueError('No action specifications exported.')
        self.actions.update(pending)
        self.buttons.extend(buttons)
        self.buttons.sort(key=lambda s: (s.order,s.types[0]))

    @classmethod
    def load(cls):
        registry = cls()
        directory = Path(__file__).resolve().parent / 'functions'
        names = {p.stem for p in directory.glob('*.py') if not p.name.startswith('_') and p.stem.isidentifier()}
        missing = BUILTINS - names
        if missing: raise RuntimeError('Missing built-in modules: ' + ', '.join(sorted(missing)))
        # Built-ins register first, so extensions cannot override their saved action IDs.
        for name in sorted(BUILTINS) + sorted(names - BUILTINS):
            try:
                module = import_module('functions.' + name)
                if getattr(module, 'API_VERSION', API_VERSION) != API_VERSION:
                    raise ValueError('Incompatible action API version.')
                registry.register(module.ACTIONS)
                registry.modules.append(name)
            except Exception as exc:
                if name in BUILTINS:
                    raise RuntimeError(f'Built-in module {name} failed: {exc}') from exc
                registry.errors.append(f'{name}: {exc}')
        # Trusted package plugins: plugins/<name>/actions.py exports ACTIONS.
        plugin_dir = directory.parent / 'plugins'
        for package in sorted(plugin_dir.iterdir()) if plugin_dir.is_dir() else []:
            name = package.name
            if (not package.is_dir() or name.startswith('_') or not name.isidentifier()
                    or not (package / '__init__.py').is_file()
                    or not (package / 'actions.py').is_file()):
                continue
            qualified = 'plugins.' + name + '.actions'
            try:
                module = import_module(qualified)
                if getattr(module, 'API_VERSION', API_VERSION) != API_VERSION:
                    raise ValueError('Incompatible action API version.')
                registry.register(module.ACTIONS)
                registry.modules.append('plugins.' + name)
            except Exception as exc:
                registry.errors.append(f'{qualified}: {exc}')
        return registry

    def get(self, kind):
        if not isinstance(kind,str) or kind not in self.actions:
            raise ValueError(f'Unsupported action: {kind}. Its module may be missing.')
        return self.actions[kind]

    def validate(self, actions, *, sequence=True):
        if not isinstance(actions,list) or len(actions)>MAX_EVENTS:
            raise ValueError('Expected a list of macro actions.')
        count=0
        signal_active=False
        previous_signal=False
        targets={}
        if sequence:
            for a in actions:
                if not isinstance(a,dict): raise ValueError('Invalid action.')
                if 'action_id' in a:
                    ident=a['action_id']
                    if not isinstance(ident,str) or not ident or len(ident)>128 or ident in targets: raise ValueError('Invalid or duplicate action ID.')
                    targets[ident]=a
        for a in actions:
            if not isinstance(a,dict): raise ValueError('Invalid action.')
            result=self.get(a.get('type')).validate(a)
            gate=a.get('signal_gate')
            if 'signal_gate' in a:
                if gate not in ('found','missing') or a['type'] in SIGNAL_TYPES or 'vision_condition' in a or a['type'] in ('vision.pixel_react','vision.image_react'):
                    raise ValueError('Invalid circuit link.')
                if 'vision.pixel_signal' not in self.actions: raise ValueError('Vision signal plugin is unavailable.')
                if sequence and not signal_active: raise ValueError('Linked action needs a preceding signal and contiguous linked rows.')
            if a.get('source')=='match' and a['type']=='position' and gate!='found':
                raise ValueError('Detected target movement must be linked to IF found.')
            if a['type'] in SIGNAL_TYPES:
                if sequence and a.get('combine','new') not in SIGNAL_START_MODES and not previous_signal: raise ValueError('A binary logic gate must immediately follow another signal.')
                signal_active=True
            elif gate is None: signal_active=False
            previous_signal=a['type'] in SIGNAL_TYPES
            if sequence and a['type']=='message':
                from functions.message import candidate
                target=targets.get(a['target_id'])
                if target is None: raise ValueError('Message target was removed or is missing.')
                candidate(self,target,a)
            if 'vision_condition' in a:
                if 'vision.pixel_react' not in self.actions: raise ValueError('Vision reaction plugin is unavailable.')
                from plugins.vision.reactions import validate_condition
                validate_condition(a['vision_condition'])
            # Recorded modules report their event count to retain the existing aggregate limit.
            if a['type']=='recorded':
                count+=result
                if count>MAX_EVENTS: raise ValueError('Recording is too large.')
        return actions

    def describe(self, action):
        label,detail=self.get(action['type']).describe(action)
        if action.get('signal_gate'):
            label += ' [IF]' if action['signal_gate']=='found' else ' [ELSE]'
        if 'vision_condition' in action:
            from plugins.vision.reactions import condition_summary
            return label+' [IF]',detail+' • '+condition_summary(action['vision_condition'])
        return label,detail

    def key_codes(self,action):
        codes=set(self.get(action['type']).key_codes(action))
        if 'vision_condition' in action:
            from plugins.vision.reactions import condition_keys
            codes.update(condition_keys(action['vision_condition']))
        return codes

    def needs_absolute(self,action):
        if 'vision_condition' in action:
            from plugins.vision.reactions import condition_absolute
            if condition_absolute(action['vision_condition']): return True
        return self.get(action['type']).needs_absolute(action)

    def needs_vision(self,action):
        return 'vision_condition' in action or action['type'] in ('vision.pixel_wait','vision.image_wait','vision.pixel_react','vision.image_react',*SIGNAL_TYPES)

    def execute(self,ctx,action):
        if ctx.cancelled: return
        gate=action.get('signal_gate')
        if gate is not None:
            signal=getattr(ctx,'vision_signal',None)
            if signal is None: raise RuntimeError('Linked action has no detection signal.')
            if signal.found != (gate=='found'): return
        elif action['type'] not in SIGNAL_TYPES or action.get('combine','new') in SIGNAL_START_MODES:
            ctx.vision_signal=None
        if action['type'] not in SIGNAL_TYPES:
            ctx.vision_logic_frame=None
        original=lambda:self.get(action['type']).execute(ctx,action)
        if 'vision_condition' in action:
            from plugins.vision.reactions import execute_condition
            execute_condition(ctx,action['vision_condition'],original)
        else: original()

class PlaybackContext:
    """Worker-thread services. Release all inputs centrally on stop or failure."""
    def __init__(self,stop,keyboard,mouse,absolute=None):
        self.stop=stop
        self._keyboard=keyboard
        self._mouse=mouse
        self.absolute=absolute
        self._held=set()
        self.vision_signal=None
        self.vision_logic_frame=None
        self.message_targets={}

    @property
    def cancelled(self): return self.stop.is_set()

    def wait(self,seconds):
        """Interruptible wait. Returns True if a stop was requested."""
        return self.stop.wait(seconds)

    def _device(self,t,c):
        return self._mouse if t==E.EV_REL or c in MOUSE_BUTTONS else self._keyboard

    def emit(self,events):
        """Emit EV_KEY / EV_REL events as a synchronized frame."""
        touched=set()
        for t,c,v in events:
            if t==E.EV_KEY:
                if v not in (0,1): raise ValueError('Only key down/up is supported.')
                if v==1 and self.cancelled: continue
            elif t==E.EV_REL and c in AXES:
                if self.cancelled: continue
            else: raise ValueError('Unsupported input event.')
            device=self._device(t,c)
            if t==E.EV_KEY and v: self._held.add((device,c))
            device.write(t,c,v); touched.add(device)
            if t==E.EV_KEY and not v: self._held.discard((device,c))
        for device in touched: device.syn()

    def hold(self,codes,seconds):
        newly_held=[]
        try:
            for c in codes:
                if self.cancelled: break
                device=self._device(E.EV_KEY,c)
                if (device,c) not in self._held:
                    newly_held.append(c)
                    self.emit([[E.EV_KEY,c,1]])
            self.wait(seconds)
        finally:
            for c in reversed(newly_held):
                self.emit([[E.EV_KEY,c,0]])

    def held_codes(self):
        """Snapshot of keys/buttons currently held by this virtual context."""
        return {c for _, c in self._held}

    def release_all(self, keep_codes=()):
        """Release held inputs, except explicit script-owned holds if requested."""
        keep=set(keep_codes)
        error=None
        for device,c in list(self._held):
            if c in keep: continue
            try:
                device.write(E.EV_KEY,c,0); device.syn(); self._held.discard((device,c))
            except Exception as exc:
                if error is None: error=f'Virtual input release: {exc}'
        return error
