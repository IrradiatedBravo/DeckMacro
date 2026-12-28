#!/usr/bin/env python3
"""Studio launcher: real automation or API-only simulation; optional debugger."""
import argparse
import json
from pathlib import Path
import runpy
import signal
import socket
import sys
import threading
import time
from deckmacro_event_queue import EventDispatcher
from deckmacro_studio_debug import Channel, LineDebugger, DebugStopped
from deckmacro_studio_catalog import BY_NAME, NATIVE_HELP

class PreviewAutomation:
    """Simulate DeckMacro calls only. Ordinary Python code still runs normally."""
    def __init__(self, stop):
        self._stop=stop
        self.hotkeys={}
        self.inputs={};self.next_input=1
        self.events=EventDispatcher()
        self.keys=set();self.buttons=set();self.position=(0,0)
    def running(self):
        return not self._stop.is_set()
    def wait(self,seconds):
        print(f'[preview] wait({seconds!r})',flush=True)
        # Active timers use real monotonic time. Other delays are shortened.
        delay=max(float(seconds),0)
        if not self.events.list_timers():delay=min(delay,.1)
        deadline=time.monotonic()+delay
        while True:
            self.events.poll(self._stop,min(.05,max(0,deadline-time.monotonic())))
            self._check()
            if time.monotonic()>=deadline:break
    def on_hotkey(self,chord,callback,*,when=None):
        self.hotkeys[chord.upper()]={'chord':chord,'enabled':True}
        print(f'[preview] registered {chord!r}; physical hotkeys are not listened to in Preview.',flush=True)
    def listen(self):
        print('[preview] listen() dispatches simulated timers until Stop; no physical events.',flush=True)
        self.events.listen(self._stop)
        raise DebugStopped('Preview stopped.')
    def off_hotkey(self,chord):
        print(f'[preview] off_hotkey({chord!r})',flush=True)
        return self.hotkeys.pop(chord.upper(),None) is not None
    def enable_hotkey(self,chord,enabled=True):
        item=self.hotkeys.get(chord.upper())
        if item is None:return False
        item['enabled']=enabled;return True
    def list_hotkeys(self):
        return [dict(item) for item in self.hotkeys.values()]
    def set_timer(self,interval,callback,*,repeat=True):
        print(f'[preview] set_timer({interval!r}, repeat={repeat!r})',flush=True)
        return self.events.set_timer(interval,callback,repeat)
    def cancel_timer(self,timer_id):
        return self.events.cancel_timer(timer_id)
    def list_timers(self):
        return self.events.list_timers()
    def poll_hotkeys(self,timeout=0,max_callbacks=32):
        result=self.events.poll(self._stop,timeout,max_callbacks)
        self._check();return result
    def poll_events(self,timeout=0,max_callbacks=32):
        return self.poll_hotkeys(timeout,max_callbacks)
    def input_devices(self):
        print('[preview] no physical input devices are opened.',flush=True);return []
    def input_held(self,chord,*,device=None):
        print(f'[preview] input_held({chord!r}) — simulated released state.',flush=True);return False
    def wait_for_input(self,chord,pressed=True,timeout=30,interval=.05,*,device=None):
        print(f'[preview] wait_for_input({chord!r}, pressed={pressed!r}) — no physical events.',flush=True)
        return not pressed
    def on_input(self,chord,callback,*,event='press',device=None,when=None):
        ident=self.next_input;self.next_input+=1
        self.inputs[ident]={'id':ident,'chord':chord,'event':event,'device':device,'enabled':True}
        print(f'[preview] on_input({chord!r}) — registered, not listening to hardware.',flush=True)
        return ident
    def off_input(self,binding_id):
        return self.inputs.pop(binding_id,None) is not None
    def enable_input(self,binding_id,enabled=True):
        if binding_id not in self.inputs:return False
        self.inputs[binding_id]['enabled']=enabled;return True
    def list_input_bindings(self):
        return [dict(item) for item in self.inputs.values()]
    def controller_axis(self,axis,*,device=None,normalized=True):
        print(f'[preview] controller_axis({axis!r}) — simulated zero.',flush=True);return 0.0 if normalized else 0
    def map_input(self,chord,keys,*,device=None,when=None):
        return self.on_input(chord,lambda:None,device=device,when=when)
    def pause(self,resume_key='F8',*,timeout=None,device=None):
        self.release_inputs()
        print(f'[preview] pause({resume_key!r}) — simulated immediate resume.',flush=True)
        return True
    def set_input_timing(self,**settings):
        print(f'[preview] set_input_timing({settings!r})',flush=True)
    def _check(self):
        if self._stop.is_set():raise DebugStopped('Preview stopped.')
    @staticmethod
    def _keys(chord):
        aliases={'CTRL':'LEFTCTRL','CONTROL':'LEFTCTRL','SHIFT':'LEFTSHIFT','ALT':'LEFTALT','SUPER':'LEFTMETA','ESCAPE':'ESC'}
        return {aliases.get(k,k) for k in (part.strip().upper().removeprefix('KEY_') for part in chord.split('+'))}
    def key_down(self,keys):
        self._check();self.keys.update(self._keys(keys));print(f'[preview] key_down({keys!r})',flush=True)
    def key_up(self,keys):
        self.keys.difference_update(self._keys(keys));print(f'[preview] key_up({keys!r})',flush=True)
    def key_held(self,keys):
        return self._keys(keys)<=self.keys
    def key_code(self,key):
        try:
            from deckmacro_core import parse_keys
        except ImportError:
            print('[preview] native key codes need evdev; returning a simulated 0.',flush=True)
            return 0
        codes=parse_keys(key)
        if len(codes)!=1:raise ValueError('Specify one keyboard key.')
        return codes[0]
    def mouse_down(self,button='LEFT'):
        self._check();self.buttons.add(button.upper());print(f'[preview] mouse_down({button!r})',flush=True)
    def mouse_up(self,button='LEFT'):
        self.buttons.discard(button.upper());print(f'[preview] mouse_up({button!r})',flush=True)
    def mouse_held(self,button='LEFT'):
        return button.upper() in self.buttons
    def release_inputs(self):
        self.keys.clear();self.buttons.clear();print('[preview] release_inputs()',flush=True)
    def move(self,dx,dy,duration=0):
        self._check();self.position=(self.position[0]+dx,self.position[1]+dy)
        print(f'[preview] move({dx!r}, {dy!r}, duration={duration!r})',flush=True)
    def move_to(self,x,y,duration=0):
        self._check();self.position=(x,y);print(f'[preview] move_to({x!r}, {y!r}, duration={duration!r})',flush=True)
    def drag_to(self,x,y,button='LEFT',duration=.3):
        self._check();self.position=(x,y);print(f'[preview] drag_to({x!r}, {y!r}, button={button!r}, duration={duration!r})',flush=True)
    def mouse_position(self):
        return self.position
    def wait_ms(self,milliseconds):
        self.wait(milliseconds/1000)
    def stop(self):
        self._stop.set()
        self.release_inputs()
        raise DebugStopped('Preview stopped.')
    def list_macros(self):
        try:
            from deckmacro_library import MacroLibrary
            return MacroLibrary().names()
        except ImportError:return []
    def available_actions(self):
        return sorted(NATIVE_HELP)
    def screen_size(self):return (1920,1080)
    def screen_bounds(self):return (0,0,1920,1080)
    def sample_pixels(self,points):return [(0,0,0) for _ in points]
    def screenshot(self,path,region=None,*,overwrite=False):
        self._check();print(f'[preview] screenshot({path!r}) — no file is written.',flush=True)
        return str(Path(path).expanduser().resolve())
    def __getattr__(self,name):
        if name not in BY_NAME:raise AttributeError(name)
        def simulated(*args,**kwargs):
            if self._stop.is_set():raise DebugStopped('Preview stopped.')
            print('[preview] '+name+'('+', '.join([*(repr(a)[:200] for a in args),*(f'{k}={v!r}'[:200] for k,v in kwargs.items())])+')',flush=True)
            if name=='ocr' and kwargs.get('detailed'):
                return {'text':'','confidence':0.,'verified':False,'lines':[]}
            if name=='ocr_train':
                print('[preview] No OCR profile or screenshot was written.',flush=True)
                return None
            if name=='pixel':return (0,0,0)
            if name in ('pixel_matches','wait_for_pixel'):return False
            if name in ('find_image','wait_for_image','find_pixel','wait_for_colour'):return None
            return None
        return simulated

def invoke(path,dm,debugger=None):
    def execute():
        # Script-local imports without shadowing the studio runtime itself.
        sys.path.insert(0,str(path.parent))
        try:
            namespace=runpy.run_path(str(path),run_name='__deckmacro_script__')
            main=namespace.get('main')
            if not callable(main):raise ValueError('Script must define main(dm).')
            return main(dm)
        finally:sys.path.remove(str(path.parent))
    result=debugger.run(execute) if debugger else execute()
    # Catch a Stop that arrives at the last line or inside uninstrumented code.
    if not dm.running():raise DebugStopped('Studio run stopped.')
    return result

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('script',type=Path)
    parser.add_argument('--mode',choices=('live','preview'),default='live')
    parser.add_argument('--debug-fd',type=int)
    parser.add_argument('--breakpoints',default='{}')
    args=parser.parse_args()
    path=args.script.expanduser().resolve(strict=True)
    channel=Channel(socket.socket(fileno=args.debug_fd)) if args.debug_fd is not None else None
    points=json.loads(args.breakpoints)
    stop=threading.Event()
    def request_stop(signum,frame):stop.set()
    def execute(dm,live_stop):
        debugger=LineDebugger(channel,path,points,live_stop,resume_delay=3 if args.mode=='live' else 0) if channel else None
        return invoke(path,dm,debugger)
    try:
        if args.mode=='live':
            from deckmacro_script_runner import run
            # The existing runner still owns physical stop, device lock, and cleanup.
            return run(path,invoke=lambda dm,live_stop:execute(dm,live_stop))
        signal.signal(signal.SIGTERM,request_stop)
        signal.signal(signal.SIGINT,request_stop)
        print('Preview: DeckMacro API calls are simulated (mock screen size 1920×1080). Python code itself is not sandboxed.',flush=True)
        execute(PreviewAutomation(stop),stop)
        print('Preview completed.',flush=True)
        return 0
    except (DebugStopped,EOFError) as exc:
        print(str(exc) or 'Studio run stopped.',flush=True)
        return 130
    finally:
        if channel is not None:channel.close()

if __name__=='__main__':sys.exit(main())
