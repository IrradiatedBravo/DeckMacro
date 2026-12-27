"""Physical global shortcut listener and privacy-preserving activity feedback.
No exclusive grabs, no logging, no virtual device input, no Tk calls in worker.
"""
import json
import glob
import os
import select
import shutil
import subprocess
import threading
import time
from evdev import InputDevice, ecodes as E
from deckmacro_core import CONFIG, AXES, MOUSE_BUTTONS, discover

SETTINGS = os.path.join(os.path.dirname(CONFIG), 'hotkeys.json')
DEFAULTS = {'run':'F9','stop':'F12','record':'F10','record_mode':'relative',
            'play_mode':'absolute','notifications':True}
KEYS = {f'F{i}':getattr(E,f'KEY_F{i}') for i in range(1,25) if hasattr(E,f'KEY_F{i}')}
KEYS.update({'Mouse side':E.BTN_SIDE,'Mouse extra':E.BTN_EXTRA})
ROLES = ('run','stop','record')
CTRL = {E.KEY_LEFTCTRL,E.KEY_RIGHTCTRL}
SHIFT = {E.KEY_LEFTSHIFT,E.KEY_RIGHTSHIFT}

def validate(prefs):
    if not isinstance(prefs,dict): raise ValueError('Invalid shortcut settings.')
    p = {**DEFAULTS, **prefs}
    if any(p[k] not in KEYS for k in ROLES): raise ValueError('Choose a supported shortcut.')
    if len({p[k] for k in ROLES}) != 3: raise ValueError('Run, Stop and Record must use different shortcuts.')
    if any(p[k]=='F12' for k in ('run','record')): raise ValueError('F12 is reserved for Stop.')
    if p['record_mode'] not in ('relative','dual') or p['play_mode'] not in ('relative','absolute'):
        raise ValueError('Invalid mouse mode.')
    if type(p['notifications']) is not bool: raise ValueError('Invalid notification setting.')
    return {k:p[k] for k in DEFAULTS}

def load():
    try:
        with open(SETTINGS,encoding='utf-8') as f: return validate(json.load(f))
    except (OSError,ValueError,TypeError): return DEFAULTS.copy()

def save(prefs):
    prefs=validate(prefs)
    os.makedirs(os.path.dirname(SETTINGS),exist_ok=True)
    with open(SETTINGS+'.tmp','w',encoding='utf-8') as f: json.dump(prefs,f,indent=2)
    os.replace(SETTINGS+'.tmp',SETTINGS)
    return prefs

def reserved_codes(prefs):
    return {KEYS[prefs[k]] for k in ROLES} | {E.KEY_F11,E.KEY_F12}

def command_for(code, held, prefs):
    if held & CTRL and held & SHIFT:
        if code==E.KEY_F11: return 'emergency'
        if code==E.KEY_F12: return None  # retired chord; do not act on it
    if code==E.KEY_F12: return "stop"
    return next((k for k in ROLES if code==KEYS[prefs[k]]),None)

class Feedback:
    def __init__(self):
        self.program=shutil.which('notify-send')
    def notify(self, text, enabled=True, urgent=False):
        if not enabled or not self.program: return
        def send():
            try:
                subprocess.run([self.program,'-a','DeckMacro','-u','critical' if urgent else 'normal',
                                '-t','3500','DeckMacro',text],stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL,timeout=2,check=False)
            except (OSError,subprocess.TimeoutExpired): pass
        threading.Thread(target=send,daemon=True).start()

class Listener:
    def __init__(self,app,script_hotkeys=None):
        self.app=app
        self.script_hotkeys=script_hotkeys
        self.epoch=0
        self.revision=-1
        self.keyboard=False
        self.mouse=False
        self.available_codes=set()
        self.device_count=0
        self.error=""
        self.last_trigger=""
    def ready(self,prefs):
        # A working keyboard is mandatory for the independent emergency chord.
        return self.keyboard and KEYS[prefs['stop']] in self.available_codes
    def publish(self,keyboard,mouse,codes):
        old=(self.keyboard,self.mouse,self.available_codes)
        self.keyboard,self.mouse,self.available_codes=keyboard,mouse,codes
        self.app.hotkey_available=keyboard
        if old!=(keyboard,mouse,codes):
            self.app.messages.put(('devices',(keyboard,mouse)))
        if self.app.mode and not self.ready(self.app.hotkey_settings):
            self.app.stop.set()
            self.app.messages.put(('stopping',None))
    def dispatch(self,cmd):
        app=self.app
        self.last_trigger=cmd.title()
        if cmd=='emergency': app.emergency_exit(); return
        if cmd=='stop':
            self.epoch+=1
            if app.mode:
                app.stop.set(); app.messages.put(('stopping',None))
        elif cmd and not app.mode and not app.closing and self.ready(app.hotkey_settings):
            self.epoch+=1
            app.messages.put(('hotkey',(cmd,self.epoch,time.monotonic())))
    def watch(self):
        # All physical shortcut-capable interfaces, independent of recording selection.
        # Never grab devices, save typed keys, or listen to our own virtual output.
        app=self.app
        while not app.shutdown.is_set() and not app.emergency.is_set():
            try:
                self._listen()
            except Exception as exc:
                self.error=f'{type(exc).__name__}: {exc}'
                self.publish(False,False,set())
                if app.shutdown.wait(.5): break

    def _listen(self):
        app=self.app
        devices={}; held={}; caps={}; mice=set(); rejected=set()
        next_scan=0; last_activity=0; activity=set()
        function_codes=set(KEYS.values())-MOUSE_BUTTONS
        base_interesting=function_codes | CTRL | SHIFT | (set(KEYS.values()) & MOUSE_BUTTONS)
        extra_codes=set()
        interesting=base_interesting.copy()
        def remove(path):
            d=devices.pop(path,None)
            if d is not None:
                try: d.close()
                except Exception: pass
            held.pop(path,None); caps.pop(path,None); mice.discard(path)
        def publish():
            codes=set().union(*caps.values())
            self.device_count=len(devices)
            self.publish({E.KEY_F11,E.KEY_F12}.issubset(codes) and bool(codes & CTRL) and bool(codes & SHIFT),bool(mice),codes)
        def physical_paths():
            # The sysfs virtual subtree contains uinput devices. Never listen to these.
            return {p for p in glob.glob('/dev/input/event*')
                    if '/virtual/' not in os.path.realpath('/sys/class/input/'+os.path.basename(p)+'/device')}
        try:
            while not app.shutdown.is_set() and not app.emergency.is_set():
                now=time.monotonic()
                registered=self.script_hotkeys.codes() if self.script_hotkeys is not None else set()
                if registered!=extra_codes:
                    extra_codes=registered
                    interesting=base_interesting | extra_codes
                    # Refresh capability filters atomically before publishing readiness.
                    for path in list(devices): remove(path)
                    rejected.clear()
                    next_scan=0
                if now>=next_scan or self.revision!=app.device_revision:
                    self.revision=app.device_revision; next_scan=now+1
                    wanted=physical_paths(); rejected.intersection_update(wanted)
                    for path in set(devices)-wanted: remove(path)
                    failures=[]
                    for path in sorted(wanted-set(devices)-rejected):
                        d=None
                        try:
                            d=InputDevice(path)
                            if 'deckmacro' in d.name.lower():
                                rejected.add(path); continue
                            info=d.capabilities(); keys=set(info.get(E.EV_KEY,[])); rel=set(info.get(E.EV_REL,[]))
                            is_mouse={E.REL_X,E.REL_Y}.issubset(rel) and E.BTN_LEFT in keys
                            if not (keys & (function_codes | CTRL | SHIFT) or is_mouse or keys & (interesting & MOUSE_BUTTONS) or keys & extra_codes):
                                rejected.add(path); continue
                            try: initial=set(d.active_keys()) & interesting
                            except OSError: initial=set()
                            devices[path]=d; held[path]=initial; caps[path]=keys & interesting
                            if is_mouse: mice.add(path)
                            d=None
                        except Exception as exc:
                            failures.append(f'{os.path.basename(path)}: {exc}')
                        finally:
                            if d is not None:
                                try: d.close()
                                except Exception: pass
                    # Reconsider rejected paths regularly: event numbers can be reused.
                    rejected.clear()
                    publish()
                    self.error='' if self.keyboard else (failures[0] if failures else 'No readable physical F11/F12/Ctrl/Shift keyboard found')
                if not devices:
                    app.shutdown.wait(.1); continue
                try: readable,_,_=select.select(list(devices.values()),[],[],.1)
                except (OSError,ValueError) as exc:
                    self.error=str(exc)
                    for path in list(devices): remove(path)
                    publish(); next_scan=0; continue
                for d in readable:
                    path=d.path
                    if path not in devices: continue
                    try: batch=list(d.read())
                    except BlockingIOError: continue
                    except OSError:
                        remove(path); publish(); next_scan=0; continue
                    for ev in batch:
                        if ev.type==E.EV_SYN and ev.code==E.SYN_DROPPED:
                            try: held[path]=set(d.active_keys()) & interesting
                            except OSError: held[path].clear()
                            continue
                        if ev.type==E.EV_REL and path in mice and ev.code in AXES:
                            activity.add('mouse'); continue
                        if ev.type!=E.EV_KEY: continue
                        if ev.code in MOUSE_BUTTONS: activity.add('mouse')
                        elif caps[path] & function_codes: activity.add('keyboard')
                        if ev.code not in interesting or ev.code not in caps[path]: continue
                        if ev.value==0: held[path].discard(ev.code); continue
                        if ev.value!=1 or ev.code in held[path]: continue
                        held[path].add(ev.code)
                        all_held=set().union(*held.values())
                        cmd=command_for(ev.code,all_held,app.hotkey_settings)
                        if cmd:
                            self.dispatch(cmd)
                            if cmd=='emergency': return
                        elif self.script_hotkeys is not None and ev.code in extra_codes:
                            self.script_hotkeys.dispatch(ev.code,all_held)
                now=time.monotonic()
                if activity and now-last_activity>=.25:
                    app.messages.put(('activity',tuple(sorted(activity))))
                    activity.clear(); last_activity=now
        finally:
            for path in list(devices): remove(path)
            publish()
