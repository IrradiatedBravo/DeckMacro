"""Headless regression tests, all device actions go to explicit fakes.
Run with python3 -m unittest discover -s tests -v.
"""
import os
import sys
import tempfile
import threading
import types
import unittest
from pathlib import Path
from unittest.mock import patch

# A test-only fallback for build machines without python-evdev. It never
# creates devices and is not included in runtime module paths.
try:
    import evdev
except ImportError:
    import re
    constants = {}
    header = Path('/usr/include/linux/input-event-codes.h')
    if not header.is_file(): raise RuntimeError('Tests require python-evdev or Linux input event headers.')
    for name, value in re.findall(r'^#define\s+([A-Z0-9_]+)\s+(0x[\da-fA-F]+|\d+)\b', header.read_text(), re.M):
        constants[name] = int(value,0)
    keys = {}
    for name, val in constants.items():
        if name.startswith(('KEY_', 'BTN_')): keys.setdefault(val, []).append(name)
    keys = {code: tuple(names) if len(names)>1 else names[0] for code,names in keys.items()}
    codes = types.SimpleNamespace(**constants, ecodes=constants, bytype={constants['EV_KEY']:keys})
    def denied(*args, **kwargs): raise AssertionError('Real devices are forbidden in these tests.')
    sys.modules['evdev'] = types.SimpleNamespace(ecodes=codes,InputDevice=denied,UInput=denied)
    print('TEST MODE: using Linux header constants, no evdev devices.')

from deckmacro_api import Registry, ActionSpec
from deckmacro_core import E, Cancelled, KEY_NAMES, key_name
from deckmacro_library import MacroLibrary
from deckmacro_runtime import RuntimeSession, default_keys, all_keyboard_keys, play_plan
from deckmacro_script_api import Automation
from deckmacro_hotkeys import DEFAULTS
from deckmacro_script_hotkeys import ScriptHotkeys
from plugins.vision.detection import Frame

class FakeDevice:
    def __init__(self, caps, name):
        self.caps=caps
        self.name=name
        self.events=[]
        self.closed=False
    def write(self,*event):
        assert not self.closed
        self.events.append(event)
    def syn(self):pass
    def close(self):self.closed=True

class FakePointer:
    def __init__(self,stop):
        self.points=[]
        self.closed=False
    def move(self,x,y):self.points.append((x,y))
    def position(self):return (0,0)
    def close(self):self.closed=True

class FakeVision:
    def __init__(self,stop,fps):
        self.backend=types.SimpleNamespace(monitor_bounds=(10,20,2,2))
        self.started=0
        self.closed=False
        self.frames=0
    def start(self):self.started+=1
    def capture(self,*args):
        self.frames+=1
        return Frame(2,2,bytes([255,0,0]*4))
    def close(self):self.closed=True

def module(name,**extra):return {'type':'macro.call','name':name,**extra}
def key(code):return {'type':'key','code':code}
def delay(seconds=0,**extra):return {'type':'delay','seconds':seconds,**extra}
def signal(**extra):return {'type':'vision.pixel_signal','combine':'new',
    'detector':{'type':'vision.pixel_wait','x':0,'y':0,'colour':'#FF0000',
                'tolerance':0,'timeout':1,'interval':.1},**extra}

class RuntimeTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.library=MacroLibrary(Path(self.tmp.name)/'macros')
        self.registry=Registry.load()
        self.stop=threading.Event()
        self.devices=[]
        self.pointers=[]
        self.visions=[]

    def device(self,*args,**kwargs):
        obj=FakeDevice(*args,**kwargs);self.devices.append(obj);return obj
    def pointer(self,*args):
        obj=FakePointer(*args);self.pointers.append(obj);return obj
    def vision(self,*args,**kwargs):
        obj=FakeVision(*args,**kwargs);self.visions.append(obj);return obj
    def session(self,registry=None,stop=None,keys=None,**kwargs):
        return RuntimeSession(registry or self.registry,stop or self.stop,keys,device_factory=self.device,
            pointer_factory=self.pointer,vision_factory=self.vision,lock=False,**kwargs)
    def plan(self,actions):
        return self.library.compile(actions,self.registry)
    def save(self,name,actions,overwrite=False):
        return self.library.save(name,actions,self.registry,overwrite=overwrite)
    def events(self):
        return self.devices[0].events

    def test_evdev_tuple_aliases(self):
        with patch.dict(KEY_NAMES,{E.KEY_A:('KEY_A','KEY_ALIAS_A')}):
            self.assertIn(E.KEY_A,all_keyboard_keys())
            self.assertEqual(key_name(E.KEY_A),'A')
            self.registry.validate([{'type':'hold','target':'keyboard','codes':[E.KEY_A],'duration':.05}])

    def test_registry_loads_legacy_and_new(self):
        self.assertEqual(self.registry.errors,[])
        for name in ('key','combo','click','recorded','move','position','hold','scroll','delay',
                     'example.wait_ms','message','vision.image_wait','vision.pixel_signal','macro.call','vision.pixel_react'):
            self.assertIn(name,self.registry.actions)

    def test_legacy_json_round_trip(self):
        actions=[key(E.KEY_A),delay(),{'type':'example.wait_ms','milliseconds':0}]
        self.save('Legacy',actions)
        self.assertEqual(self.library.load('Legacy'),actions)

    def test_linked_snapshot_and_update(self):
        self.save('Leaf',[key(E.KEY_A)])
        self.save('Parent',[module('Leaf')])
        previous=self.plan([module('Parent')])
        self.save('Leaf',[key(E.KEY_B)],overwrite=True)
        current=self.plan([module('Parent')])
        with self.session() as session:
            session.prepare(previous);session.execute_plan(previous)
            session.prepare(current);session.execute_plan(current)
        self.assertEqual(self.events(),[(E.EV_KEY,E.KEY_A,1),(E.EV_KEY,E.KEY_A,0),
                                       (E.EV_KEY,E.KEY_B,1),(E.EV_KEY,E.KEY_B,0)])
        self.assertTrue(all(d.closed for d in self.devices))

    def test_recursion_missing_and_overwrite(self):
        with self.assertRaisesRegex(ValueError,'Recursive'):self.save('Self',[module('Self')])
        with self.assertRaisesRegex(ValueError,'not found'):self.plan([module('Missing')])
        self.save('A',[delay()])
        self.save('B',[module('A')])
        with self.assertRaisesRegex(ValueError,'Recursive'):self.save('A',[module('B')],True)
        self.assertEqual(self.library.load('A'),[delay()])
        with self.assertRaises(FileExistsError):self.save('A',[delay(2)])
        with self.assertRaises(ValueError):self.library.path('../outside')

    def test_distinct_call_instances_and_message_scope(self):
        self.save('Child',[{'type':'message','target_id':'same','field':'seconds','value':.01},delay(action_id='same')])
        plan=self.plan([delay(action_id='same'),module('Child'),module('Child')])
        self.assertIsNot(plan.children[1].actions[1],plan.children[2].actions[1])
        with self.session() as session:
            session.prepare(plan);session.execute_plan(plan)
            self.assertEqual(session.ctx.message_targets,{})
        self.assertEqual(plan.actions[0]['seconds'],0)
        self.assertEqual(plan.children[1].actions[1]['seconds'],.01)
        self.assertEqual(self.library.load('Child')[1]['seconds'],0)

    def test_nested_vision_and_gate_state(self):
        self.save('Child',[signal(),key(E.KEY_B)|{'signal_gate':'found'}])
        plan=self.plan([signal(),module('Child',signal_gate='found'),key(E.KEY_A)|{'signal_gate':'found'},
                        key(E.KEY_C)|{'signal_gate':'missing'}])
        with self.session() as session:
            session.prepare(plan);session.execute_plan(plan)
        self.assertEqual([c for _,c,v in self.events() if v==1],[E.KEY_B,E.KEY_A])
        self.assertEqual(len(self.visions),1)
        self.assertEqual(self.visions[0].frames,2)
        self.assertTrue(self.visions[0].closed)

    def test_nested_absolute_requirements(self):
        self.save('Move',[{'type':'position','x':10,'y':20,'duration':0}])
        plan=self.plan([module('Move')])
        with self.session() as session:
            session.prepare(plan);session.execute_plan(plan)
        self.assertEqual(self.pointers[0].points,[(10,20)])
        self.assertTrue(self.pointers[0].closed)

    def test_cleanup_when_extension_fails(self):
        def fail(ctx,a):
            ctx.emit([[E.EV_KEY,E.KEY_A,1]])
            raise RuntimeError('test failure')
        self.registry.register((ActionSpec(('test.fail',),None,999,lambda *a:None,lambda a:None,
                                          lambda a:('failure',''),fail,key_codes=lambda a:[E.KEY_A]),))
        plan=self.plan([{'type':'test.fail'}])
        result=play_plan(self.registry,plan,self.stop,session_factory=self.session)
        self.assertEqual(result,(False,'test failure'))
        self.assertEqual(self.events(),[(E.EV_KEY,E.KEY_A,1),(E.EV_KEY,E.KEY_A,0)])
        self.assertTrue(all(d.closed for d in self.devices))

    def test_cancellation_releases_key_and_skips_remaining(self):
        actions=[{'type':'hold','target':'keyboard','codes':[E.KEY_A],'duration':2},key(E.KEY_B)]
        plan=self.plan(actions)
        timer=threading.Timer(.05,self.stop.set)
        timer.start()
        try:result=play_plan(self.registry,plan,self.stop,session_factory=self.session)
        finally:timer.cancel()
        self.assertEqual(result,(True,None))
        self.assertEqual(self.events(),[(E.EV_KEY,E.KEY_A,1),(E.EV_KEY,E.KEY_A,0)])
        self.assertTrue(all(d.closed for d in self.devices))

    def test_script_api_and_shared_modules(self):
        self.save('User module',[key(E.KEY_A)])
        with self.session() as session:
            dm=Automation(session,self.library)
            dm.run_macro('User module')
            dm.press('CTRL+B')
            dm.click()
            dm.move_to(300,200)
            self.assertEqual(dm.pixel(0,0),(255,0,0))
            self.assertTrue(dm.pixel_matches(1,1,'#FF0000'))
            self.assertTrue(dm.wait_for_pixel(0,0,'#FF0000'))
            self.stop.set()
            self.assertFalse(dm.running())
            with self.assertRaises(Cancelled):dm.press('A')
        self.assertEqual(self.pointers[0].points,[(300,200)])
        self.assertEqual(len(self.visions),1)

    def test_registered_hotkeys_and_reserved_shortcut(self):
        hooks=ScriptHotkeys(DEFAULTS)
        called=[]
        hooks.bind('CTRL+G',lambda:called.append('G'))
        with self.assertRaises(ValueError):hooks.bind('F12',lambda:None)
        with self.assertRaises(ValueError):hooks.bind('CTRL+G',lambda:None)
        hooks.dispatch(E.KEY_G,{E.KEY_G})
        self.assertTrue(hooks.pending.empty())
        hooks.dispatch(E.KEY_G,{E.KEY_G,E.KEY_LEFTCTRL})
        hooks.pending.get_nowait()()
        self.assertEqual(called,['G'])

    def test_playback_lock(self):
        path=str(Path(self.tmp.name)/'devices.json')
        with patch('deckmacro_runtime.CONFIG',path):
            with RuntimeSession(self.registry,self.stop,default_keys(),device_factory=self.device):
                with self.assertRaisesRegex(RuntimeError,'Another DeckMacro'):
                    with RuntimeSession(self.registry,self.stop,default_keys(),device_factory=self.device):pass

if __name__=='__main__':unittest.main()
