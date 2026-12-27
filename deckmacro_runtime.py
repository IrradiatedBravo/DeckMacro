"""Shared playback runtime for Studio, Python scripts and future front ends."""
import fcntl
import os
from pathlib import Path
from evdev import UInput
from deckmacro_core import CONFIG, E, MOUSE_BUTTONS, AXES, Cancelled, KEY_NAMES
from deckmacro_api import PlaybackContext
from deckmacro_pointer_backend import position_backend

def default_keys():
    return {getattr(E, 'KEY_'+c) for c in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ'} | {E.KEY_ENTER, E.KEY_SPACE, E.KEY_LEFTCTRL, E.KEY_LEFTSHIFT, E.KEY_ESC}

def all_keyboard_keys():
    return {code for code, names in KEY_NAMES.items() if code > 0 and code not in MOUSE_BUTTONS
            and any(n.startswith('KEY_') and n not in ('KEY_MAX', 'KEY_CNT') for n in (names if isinstance(names, (list, tuple)) else [names]))}

class RuntimeSession:
    """One owner of the virtual devices; backends can be injected for testing."""
    def __init__(self, registry, stop, keys=None, *, status=lambda s: None, device_factory=UInput,
                 pointer_factory=position_backend, vision_factory=None, lock=True):
        self.registry, self.stop, self.status = registry, stop, status
        self.keys = set(keys if keys is not None else all_keyboard_keys()) - MOUSE_BUTTONS
        self.device_factory, self.pointer_factory, self.vision_factory = device_factory, pointer_factory, vision_factory
        self.lock = lock
        self.lock_file = self.keyboard = self.mouse = self.absolute = self.vision = self.ctx = None

    def check(self):
        if self.stop.is_set():
            raise Cancelled('Automation stopped.')

    def __enter__(self):
        try:
            self.check()
            if self.lock:
                path = Path(CONFIG).parent / 'playback.lock'
                path.parent.mkdir(parents=True, exist_ok=True)
                self.lock_file = path.open('a')
                try:
                    fcntl.flock(self.lock_file, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError as exc:
                    raise RuntimeError('Another DeckMacro playback or script is running.') from exc
            self.keyboard = self.device_factory({E.EV_KEY: sorted(self.keys)}, name='DeckMacro Virtual Keyboard')
            self.mouse = self.device_factory({E.EV_KEY: sorted(MOUSE_BUTTONS), E.EV_REL: sorted(AXES)}, name='DeckMacro Virtual Mouse')
            self.ctx = PlaybackContext(self.stop, self.keyboard, self.mouse)
            self.ctx.vision_session = None
            self.check()
            return self
        except BaseException:
            self.close()
            raise

    def ensure_absolute(self):
        self.check()
        if self.absolute is None:
            self.status('Preparing absolute pointer…')
            self.absolute = self.pointer_factory(self.stop)
            self.ctx.absolute = self.absolute
        self.check()

    def ensure_vision(self):
        self.check()
        if self.vision is None:
            self.status('Select one monitor in the screen-sharing dialog…')
            factory = self.vision_factory
            if factory is None:
                from plugins.vision.detection import VisionSession
                factory = VisionSession
            self.vision = factory(self.stop, fps=10)
            self.vision.start()
            self.ctx.vision_session = self.vision
        self.check()

    def prepare(self, plan):
        actions = list(plan.all_actions())
        required = set().union(*(self.registry.key_codes(a) for a in actions)) - MOUSE_BUTTONS
        if not required <= self.keys:
            raise ValueError('A macro uses keys that were not declared for this playback session.')
        if any(self.registry.needs_absolute(a) for a in actions):
            self.ensure_absolute()
        if any(self.registry.needs_vision(a) for a in actions):
            self.ensure_vision()

    def execute_plan(self, plan):
        """Isolate message IDs and circuit state per call; share input and capture."""
        self.check()
        ctx = self.ctx
        previous = (ctx.message_targets, ctx.vision_signal, ctx.vision_logic_frame, getattr(ctx, 'run_module', None))
        ctx.message_targets = {a['action_id']: a for a in plan.actions if 'action_id' in a}
        ctx.vision_signal = ctx.vision_logic_frame = None
        children = {id(plan.actions[i]): child for i, child in plan.children.items()}
        ctx.run_module = lambda a: self.execute_plan(children[id(a)])
        try:
            for a in plan.actions:
                self.check()
                self.registry.execute(ctx, a)
            self.check()
        finally:
            ctx.message_targets, ctx.vision_signal, ctx.vision_logic_frame, ctx.run_module = previous

    def close(self):
        errors = []
        if self.ctx is not None:
            try:
                error = self.ctx.release_all()
                if error: errors.append(error)
            except Exception as exc:
                errors.append(str(exc))
            self.ctx = None
        for name in ('vision', 'absolute', 'mouse', 'keyboard', 'lock_file'):
            resource = getattr(self, name)
            if resource is not None:
                try: resource.close()
                except Exception as exc: errors.append(f'{name} cleanup: {exc}')
                setattr(self, name, None)
        return errors

    def __exit__(self, typ, exc, tb):
        errors = self.close()
        if errors:
            self.status('; '.join(errors))
            if exc is None or isinstance(exc, Cancelled):
                raise RuntimeError('; '.join(errors))
        return False

def play_plan(registry, plan, stop, loop=False, *, status=lambda s: None, countdown=lambda: True,
              stop_label='F12', session_factory=RuntimeSession):
    keys = default_keys()
    for action in plan.all_actions():
        keys.update(registry.key_codes(action))
    try:
        with session_factory(registry, stop, keys, status=status) as session:
            session.prepare(plan)
            if not countdown(): raise Cancelled()
            iteration = 0
            while plan.actions and not stop.is_set():
                iteration += 1
                session.ctx._last_recorded_absolute = 0
                status(('PLAYING • Loop %d • ' % iteration if loop else 'PLAYING • ') +
                       stop_label + ' stops • Ctrl+Shift+F11 exits.')
                session.execute_plan(plan)
                if not loop or stop.is_set(): break
                error = session.ctx.release_all()
                if error: raise RuntimeError(error)
                if stop.wait(.15): break
        return stop.is_set(), None
    except Cancelled:
        return True, None
    except InterruptedError as exc:
        return stop.is_set(), None if stop.is_set() else str(exc)
    except Exception as exc:
        return stop.is_set(), str(exc)
