"""Phase 1 using fake physical and virtual devices; no real input access."""
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace

from test_runtime import FakeDevice
from deckmacro_api import Registry
from deckmacro_core import E, Cancelled
from deckmacro_hotkeys import DEFAULTS
from deckmacro_runtime import RuntimeSession
from deckmacro_script_api import Automation
from deckmacro_script_hotkeys import ScriptHotkeys
from deckmacro_physical import PhysicalInputs, parse_input


class World:
    def __init__(self):
        self.caps={
            '/fake/keyboard':{E.EV_KEY:[E.KEY_A,E.KEY_B,E.KEY_F8,E.KEY_F12,E.KEY_LEFTCTRL]},
            '/fake/mouse':{E.EV_KEY:[E.BTN_LEFT,E.BTN_SIDE],E.EV_REL:[E.REL_X,E.REL_Y,E.REL_WHEEL,E.REL_HWHEEL]},
            '/fake/pad':{E.EV_KEY:[E.BTN_SOUTH,E.BTN_EAST],E.EV_ABS:[E.ABS_X,E.ABS_Y]},
            '/fake/virtual':{E.EV_KEY:[E.KEY_A,E.KEY_B]},
        }
        self.state={p:set() for p in self.caps}
        self.queues={p:[] for p in self.caps}
        self.handles=[]
        self.lock=threading.Lock()
    def paths(self):return list(self.caps)
    def factory(self,path):
        if path not in self.caps:raise OSError('Disconnected')
        d=Handle(self,path);self.handles.append(d);return d
    def event(self,path,t,c,v):
        with self.lock:
            if t==E.EV_KEY:
                if v==1:self.state[path].add(c)
                elif v==0:self.state[path].discard(c)
            self.queues[path].append(SimpleNamespace(type=t,code=c,value=v))
    def select(self,devices,*args):
        deadline=time.monotonic()+.05
        while time.monotonic()<deadline:
            with self.lock:
                ready=[d for d in devices if self.queues[d.path]]
            if ready:return ready,[],[]
            time.sleep(.002)
        return [],[],[]

class Handle:
    def __init__(self,world,path):
        self.world=world;self.path=path;self.name='DeckMacro Virtual Keyboard' if path.endswith('virtual') else path.split('/')[-1]
        self.closed=False
    def capabilities(self):return self.world.caps[self.path]
    def active_keys(self):
        with self.world.lock:return list(self.world.state[self.path])
    def absinfo(self,code):return SimpleNamespace(value=75,min=0,max=100)
    def read(self):
        with self.world.lock:
            queue=self.world.queues[self.path]
            events=queue[:];queue.clear();return events
    def close(self):self.closed=True

class PhaseOneTests(unittest.TestCase):
    def setUp(self):
        self.stop=threading.Event()
        self.hooks=ScriptHotkeys(DEFAULTS)
        self.world=World()
        self.physical=PhysicalInputs(self.stop,self.hooks,device_factory=self.world.factory,
            paths=self.world.paths,selector=self.world.select)
        self.addCleanup(self.physical.close)
        self.virtual=[]
    def session(self):
        def mk(*args,**kwargs):
            d=FakeDevice(*args,**kwargs);self.virtual.append(d);return d
        return RuntimeSession(Registry.load(),self.stop,device_factory=mk,lock=False)
    def api(self,s):return Automation(s,hotkeys=self.hooks,physical=self.physical)
    def test_device_state_and_axis(self):
        with self.session() as s:
            dm=self.api(s)
            self.assertEqual({d['name'] for d in dm.input_devices()},{'keyboard','mouse','pad'})
            self.world.state['/fake/virtual'].add(E.KEY_A)
            self.assertFalse(dm.input_held('A'))
            self.world.state['/fake/keyboard'].update([E.KEY_LEFTCTRL,E.KEY_A])
            self.world.state['/fake/mouse'].add(E.BTN_LEFT)
            self.world.state['/fake/pad'].add(E.BTN_SOUTH)
            self.assertTrue(dm.input_held('CTRL+A'))
            self.assertTrue(dm.input_held('CTRL+MOUSE_LEFT'))
            self.assertTrue(dm.input_held('BTN_SOUTH',device='/fake/pad'))
            self.assertEqual(dm.controller_axis('ABS_X'),.5)
            self.assertEqual(dm.controller_axis('X',normalized=False),75)
            with self.assertRaises(RuntimeError):dm.input_held('A',device='/fake/pad')
            with self.assertRaises(RuntimeError):dm.input_held('A',device='/fake/virtual')
            self.assertFalse(dm.key_held('A'))
            self.assertFalse(dm.wait_for_input('A',False,timeout=.02,interval=.01))
            self.assertTrue(dm.wait_for_input('A',True,timeout=0))
    def test_physical_edges_wheels_controller_and_queue_invalidation(self):
        called=[]
        with self.session() as s:
            dm=self.api(s)
            ident=dm.on_input('A',lambda:called.append('down'))
            dm.on_input('A',lambda:called.append('up'),event='release')
            dm.on_input('WHEEL_UP',lambda:called.append('wheel'))
            dm.on_input('BTN_SOUTH',lambda:called.append('pad'),device='/fake/pad')
            dm.on_input('CTRL+MOUSE_LEFT',lambda:called.append('chord'))
            self.world.event('/fake/keyboard',E.EV_KEY,E.KEY_A,1)
            self.world.event('/fake/keyboard',E.EV_KEY,E.KEY_A,2)
            self.world.event('/fake/keyboard',E.EV_KEY,E.KEY_A,0)
            self.world.event('/fake/mouse',E.EV_REL,E.REL_WHEEL,1)
            self.world.event('/fake/pad',E.EV_KEY,E.BTN_SOUTH,1)
            dm.wait(.15)
            self.assertCountEqual(called,['down','up','wheel','pad'])
            self.assertEqual(len(dm.list_input_bindings()),5)
            self.world.event('/fake/keyboard',E.EV_KEY,E.KEY_LEFTCTRL,1)
            dm.wait(.06)
            self.world.event('/fake/mouse',E.EV_KEY,E.BTN_LEFT,1)
            dm.wait(.08)
            self.assertIn('chord',called)
            called.clear()
            self.world.event('/fake/keyboard',E.EV_KEY,E.KEY_A,1)
            time.sleep(.08) # enqueue, but do not run script callbacks yet
            self.assertTrue(dm.enable_input(ident,False))
            self.assertTrue(dm.enable_input(ident,True))
            dm.poll_events()
            self.assertEqual(called,[])
            self.assertTrue(dm.off_input(ident))
            with self.assertRaises(ValueError):dm.on_input('F12',lambda:None)
            with self.assertRaises(ValueError):dm.on_input('WHEEL_UP',lambda:None,event='release')
    def test_timer_cooperative_nonreentrant_and_cancel(self):
        called=[]
        main_thread=threading.get_ident()
        with self.session() as s:
            dm=self.api(s)
            def tick():
                self.assertEqual(threading.get_ident(),main_thread)
                called.append('start')
                dm.wait(.02)
                called.append('end')
            ident=dm.set_timer(.01,tick)
            one=dm.set_timer(.02,lambda:called.append('once'),repeat=False)
            dm.wait(.12)
            self.assertIn('once',called)
            self.assertEqual(called.count('once'),1)
            self.assertGreaterEqual(called.count('start'),2)
            for i,x in enumerate(called):
                if x=='start':self.assertEqual(called[i+1],'end')
            self.assertFalse(dm.cancel_timer(one))
            self.assertTrue(dm.cancel_timer(ident))
            before=list(called);dm.wait(.05);self.assertEqual(called,before)
            self.assertEqual(dm.list_timers(),[])
            with self.assertRaises(ValueError):dm.set_timer(0,lambda:None)
    def test_hotkey_predicate_and_enable(self):
        called=[];allowed=[False]
        with self.session() as s:
            dm=self.api(s)
            dm.on_hotkey('CTRL+G',lambda:called.append('G'),when=lambda:allowed[0])
            self.hooks.dispatch(E.KEY_G,{E.KEY_LEFTCTRL,E.KEY_G});dm.poll_events()
            self.assertEqual(called,[])
            allowed[0]=True
            self.hooks.dispatch(E.KEY_G,{E.KEY_LEFTCTRL,E.KEY_G})
            dm.enable_hotkey('CTRL+G',False);dm.enable_hotkey('CTRL+G',True);dm.poll_events()
            self.assertEqual(called,[])
            self.hooks.dispatch(E.KEY_G,{E.KEY_LEFTCTRL,E.KEY_G});dm.poll_events()
            self.assertEqual(called,['G'])
            self.assertEqual(dm.list_hotkeys(),[{'chord':'CTRL+G','enabled':True}])
    def test_pause_releases_and_suspends_dispatch(self):
        called=[]
        with self.session() as s:
            dm=self.api(s)
            dm.key_down('W');dm.mouse_down()
            dm.set_timer(.01,lambda:called.append('tick'),repeat=False)
            self.world.state['/fake/keyboard'].add(E.KEY_F8)
            def resume():
                self.world.event('/fake/keyboard',E.EV_KEY,E.KEY_F8,0)
                time.sleep(.06)
                self.world.event('/fake/keyboard',E.EV_KEY,E.KEY_F8,1)
            t=threading.Thread(target=resume);t.start()
            try:self.assertTrue(dm.pause('F8',timeout=1))
            finally:t.join()
            self.assertEqual(s.ctx.held_codes(),set())
            self.assertEqual(called,[])
            dm.wait(.04);self.assertEqual(called,['tick'])
            self.world.state['/fake/keyboard'].discard(E.KEY_F8)
            t=threading.Timer(.03,self.stop.set);t.start()
            try:
                with self.assertRaises(Cancelled):dm.pause('F8')
            finally:t.cancel()
    def test_passive_mapping_and_timing(self):
        with self.session() as s:
            dm=self.api(s)
            dm.set_input_timing(key_duration=.05,mouse_duration=.05,text_interval=0,move_duration=0)
            with self.assertRaises(ValueError):dm.set_input_timing(move_duration=.01)
            mapping=dm.map_input('MOUSE_SIDE','B')
            self.world.event('/fake/mouse',E.EV_KEY,E.BTN_SIDE,1)
            dm.wait(.12)
            self.assertEqual(self.virtual[0].events,[(E.EV_KEY,E.KEY_B,1),(E.EV_KEY,E.KEY_B,0)])
            self.assertTrue(dm.off_input(mapping))
            with self.assertRaises(ValueError):dm.map_input('MOUSE_SIDE','F12')
    def test_dropped_sync_and_disconnect_discard_queued_events(self):
        called=[]
        with self.session() as s:
            dm=self.api(s);dm.on_input('A',lambda:called.append(1))
            path='/fake/keyboard'
            self.world.event(path,E.EV_KEY,E.KEY_A,1)
            self.world.event(path,E.EV_SYN,E.SYN_DROPPED,0)
            self.world.event(path,E.EV_KEY,E.KEY_A,0)
            self.world.event(path,E.EV_SYN,E.SYN_REPORT,0)
            time.sleep(.08)  # ensure resynchronization before pumping the script queue
            dm.wait(.1)
            self.assertEqual(called,[])
            self.world.event(path,E.EV_KEY,E.KEY_A,1)
            time.sleep(.08)
            # Simulate removal: wait for rescan without running callbacks.
            old=self.physical.epochs[path]
            caps=self.world.caps.pop(path)
            until=time.monotonic()+2
            while self.physical.epochs[path]==old and time.monotonic()<until:time.sleep(.02)
            self.assertNotEqual(self.physical.epochs[path],old)
            dm.poll_events();self.assertEqual(called,[])
            self.world.state[path].clear()
            self.world.caps[path]=caps
            until=time.monotonic()+2
            old=self.physical.epochs[path]
            while self.physical.epochs[path]==old and time.monotonic()<until:time.sleep(.02)
            self.assertNotEqual(self.physical.epochs[path],old)
            self.world.event(path,E.EV_KEY,E.KEY_A,1)
            dm.wait(.1);self.assertEqual(called,[1])

    def test_worker_closes_handles(self):
        with self.session() as s:
            dm=self.api(s);dm.on_input('A',lambda:None)
            dm._close()
            self.assertFalse(self.physical.thread.is_alive())
            self.assertTrue(all(d.closed for d in self.world.handles))
    def test_preview_timers_and_physical_calls(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'test.py'
            path.write_text('def main(dm):\n'
                '    calls=[]\n'
                '    dm.set_timer(.02, lambda: calls.append(1), repeat=False)\n'
                '    dm.wait(.06)\n'
                '    assert calls==[1]\n'
                '    assert dm.input_devices()==[]\n'
                '    assert dm.input_held("A") is False\n'
                '    assert dm.wait_for_input("A", pressed=False)\n'
                '    b=dm.on_input("A",lambda:None)\n'
                '    assert dm.enable_input(b,False)\n'
                '    assert dm.off_input(b)\n'
                '    dm.key_down("W")\n'
                '    assert dm.pause("F8")\n'
                '    assert not dm.key_held("W")\n')
            runner=Path(__file__).resolve().parents[1]/'deckmacro_studio_runner.py'
            p=subprocess.run([sys.executable,str(runner),str(path),'--mode','preview'],capture_output=True,text=True,timeout=10)
            self.assertEqual(p.returncode,0,p.stdout+p.stderr)

if __name__=='__main__':unittest.main()
