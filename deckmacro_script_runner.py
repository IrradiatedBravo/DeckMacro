#!/usr/bin/env python3
"""CLI runner for trusted automation scripts; no Tk window required."""
import argparse
import runpy
import signal
import sys
import threading
import time
from pathlib import Path
from deckmacro_core import Cancelled
from deckmacro_hotkeys import Listener, load as load_hotkeys
from deckmacro_api import Registry
from deckmacro_runtime import RuntimeSession
from deckmacro_script_api import Automation
from deckmacro_script_hotkeys import ScriptHotkeys

class QuietMessages:
    def put(self, message):
        if message[0] == 'stopping':
            print('Physical Stop requested or shortcut device disconnected.', flush=True)

class Safety:
    """Adapt the original physical Listener without Tk or run/record dispatch."""
    def __init__(self):
        self.stop = threading.Event()
        self.shutdown = threading.Event()
        self.emergency = threading.Event()
        self.hotkey_settings = load_hotkeys()
        self.hotkey_available = False
        self.device_revision = 0
        self.mode = None
        self.closing = False
        self.messages = QuietMessages()
        self.hotkeys = ScriptHotkeys(self.hotkey_settings)
        self.listener = Listener(self, self.hotkeys)
        self.thread = threading.Thread(target=self.listener.watch, daemon=True)

    def emergency_exit(self):
        print('Emergency stop requested.', flush=True)
        self.emergency.set()
        self.stop.set()

    def start(self):
        self.thread.start()
        deadline = time.monotonic()+5
        while not self.listener.ready(self.hotkey_settings):
            if self.stop.wait(.05): raise Cancelled()
            if time.monotonic() >= deadline:
                raise RuntimeError('Global Stop or emergency keyboard unavailable. Check input-device permissions.')
        self.mode = 'script'
        if not self.listener.ready(self.hotkey_settings) or self.stop.is_set():
            self.stop.set()
            raise Cancelled()

    def close(self):
        self.mode = None
        self.closing = True
        self.shutdown.set()
        if self.thread.is_alive(): self.thread.join(timeout=2)

def run(path, countdown=3, *, invoke=None):
    safety = Safety()
    old_handlers = {}
    def request_stop(signum, frame):
        safety.stop.set()
    for sig in (signal.SIGTERM, signal.SIGINT):
        old_handlers[sig] = signal.signal(sig, request_stop)
    try:
        safety.start()
        registry = Registry.load()
        for warning in registry.errors: print('Plugin warning:', warning, flush=True)
        shortcut=safety.hotkey_settings['stop']
        label='F12' if shortcut=='F12' else shortcut+' or F12'
        print(f"Ready. {label} stops; Ctrl+Shift+F11 emergency stop.", flush=True)
        # Lock and check input devices before executing any user code.
        with RuntimeSession(registry, safety.stop, status=lambda msg: print(msg, flush=True)) as session:
            for seconds in range(countdown, 0, -1):
                print(f'Running in {seconds}… Switch to your target window.', flush=True)
                if safety.stop.wait(1): raise Cancelled()
            session.check()
            dm=Automation(session, absolute_recordings=safety.hotkey_settings['play_mode']=='absolute', hotkeys=safety.hotkeys)
            try:
                if invoke is not None:
                    invoke(dm, safety.stop)
                else:
                    sys.path.insert(0, str(path.parent))
                    try:
                        namespace = runpy.run_path(str(path), run_name='__deckmacro_script__')
                        main = namespace.get('main')
                        if not callable(main):
                            raise ValueError('Script must define main(dm).')
                        main(dm)
                    finally:
                        sys.path.remove(str(path.parent))
            finally:dm._close()
            session.check()
        print('Script completed.', flush=True)
        return 0
    except Cancelled:
        print('Script stopped.', flush=True)
        return 130
    except InterruptedError:
        if safety.stop.is_set():
            print('Script stopped.', flush=True)
            return 130
        raise
    finally:
        safety.close()
        for sig, handler in old_handlers.items(): signal.signal(sig, handler)

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('script', type=Path)
    args = parser.parse_args()
    script = args.script.expanduser().resolve(strict=True)
    sys.exit(run(script))
