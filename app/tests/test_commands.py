"""Command catalogue, extended API and native examples. No real input devices."""
import inspect
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

from test_runtime import FakeDevice, FakePointer, FakeVision
from deckmacro_api import Registry
from deckmacro_core import E, Cancelled, parse_keys
from deckmacro_library import MacroLibrary
from deckmacro_runtime import RuntimeSession
from deckmacro_script_api import Automation
from deckmacro_script_hotkeys import ScriptHotkeys
from deckmacro_hotkeys import DEFAULTS
from deckmacro_text_keys import text_codes
from deckmacro_studio_catalog import BY_NAME, NATIVE_HELP
from deckmacro_studio import BRAVO_EXPLANATIONS, BRAVO_HEADING, api_detail_text
from plugins.vision.detection import load_png


class CommandTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.lib = MacroLibrary(self.root / 'macros')
        self.registry = Registry.load()
        self.event = threading.Event()
        self.devices = []
        self.pointers = []
        self.hooks = ScriptHotkeys(DEFAULTS)

    def session(self):
        def device(*args, **kwargs):
            d = FakeDevice(*args, **kwargs)
            self.devices.append(d)
            return d
        def pointer(*args):
            p = FakePointer(*args)
            self.pointers.append(p)
            return p
        return RuntimeSession(self.registry, self.event, device_factory=device,
                              pointer_factory=pointer, vision_factory=FakeVision, lock=False)

    def api(self, session):
        return Automation(session, self.lib, hotkeys=self.hooks)

    def test_explicit_holds_survive_other_commands(self):
        with self.session() as s:
            dm = self.api(s)
            dm.key_down('W')
            dm.press('B', .05)
            dm.mouse_down('LEFT')
            dm.move(10, 0)
            self.assertTrue(dm.key_held('W'))
            self.assertTrue(dm.mouse_held())
            self.assertEqual(s.ctx.held_codes(), {E.KEY_W, E.BTN_LEFT})
            dm.drag_to(20, 30, duration=.05)
            self.assertTrue(dm.mouse_held())
            dm.mouse_up()
            dm.key_up('W')
            self.assertEqual(s.ctx.held_codes(), set())
            dm.key_down('A')
        self.assertEqual(self.devices[0].events, [(E.EV_KEY,E.KEY_W,1),
            (E.EV_KEY,E.KEY_B,1), (E.EV_KEY,E.KEY_B,0), (E.EV_KEY,E.KEY_W,0),
            (E.EV_KEY,E.KEY_A,1), (E.EV_KEY,E.KEY_A,0)])
        self.assertTrue(all(d.closed for d in self.devices))
        self.assertEqual(self.pointers[0].points[-1], (20,30))

    def test_failure_and_stop_release_inputs(self):
        with self.session() as s:
            dm = self.api(s)
            dm.key_down('W')
            with self.assertRaises(ValueError):
                dm.action('not.a.real.action')
            self.assertEqual(s.ctx.held_codes(), set())
            dm.key_down('W')
            dm.mouse_down('RIGHT')
            with self.assertRaises(Cancelled):dm.stop()
            self.assertEqual(s.ctx.held_codes(), set())
            self.assertFalse(dm.running())

    def test_text_layout_and_prevalidation(self):
        self.assertEqual(text_codes('@#£', 'uk'), [parse_keys('SHIFT+APOSTROPHE'),
            parse_keys('BACKSLASH'), parse_keys('SHIFT+3')])
        self.assertEqual(text_codes('@#', 'us'), [parse_keys('SHIFT+2'),parse_keys('SHIFT+3')])
        with self.session() as s:
            dm = self.api(s)
            self.assertEqual(dm.key_code('A'), E.KEY_A)
            with self.assertRaises(ValueError):dm.type_text('abc😀')
            self.assertEqual(self.devices[0].events, [])
            dm.type_text('aB!', 0)
            self.assertEqual([c for t,c,v in self.devices[0].events if v==1],
                [E.KEY_A,E.KEY_LEFTSHIFT,E.KEY_B,E.KEY_LEFTSHIFT,E.KEY_1])
            self.assertEqual(s.ctx.held_codes(), set())

    def test_mouse_commands(self):
        with self.session() as s:
            dm = self.api(s)
            self.assertEqual(dm.mouse_position(), (0,0))
            dm.double_click('SIDE', interval=0)
            dm.scroll_horizontal(-2)
            dm.drag_to(10,20,duration=.05)
            self.assertFalse(dm.mouse_held())
            self.assertIn((E.EV_REL,E.REL_HWHEEL,-2),self.devices[1].events)
            self.assertEqual(self.devices[1].events.count((E.EV_KEY,E.BTN_SIDE,1)),2)

    def test_vision_and_screenshot(self):
        image = self.root / 'red.png'
        with self.session() as s:
            dm = self.api(s)
            self.assertEqual(dm.screen_size(), (2,2))
            self.assertEqual(dm.screen_bounds(), (10,20,2,2))
            self.assertEqual(dm.sample_pixels([(0,0),(1,1)]), [(255,0,0)]*2)
            self.assertEqual(dm.find_pixel('#FF0000', region=(1,1,1,1)),(1,1))
            self.assertEqual(dm.find_pixel('#FF0000', region=(1,1,1,1),desktop_coordinates=True),(11,21))
            self.assertIsNone(dm.find_pixel('#0000FF'))
            self.assertEqual(dm.wait_for_colour('#FF0000', timeout=1),(0,0))
            with self.assertRaises(ValueError):dm.find_pixel('#FF0000', region=(1,1,2,2))
            self.assertEqual(dm.screenshot(image, region=(1,1,1,1)),str(image))
            frame=load_png(image)
            self.assertEqual((frame.width,frame.height),(1,1))
            self.assertEqual(tuple(frame.pixel(0,0)),(255,0,0))
            with self.assertRaises(FileExistsError):dm.screenshot(image)
            self.assertEqual(dm.find_image(image,region=(1,1,1,1)),(1,1))
            self.assertEqual(dm.wait_for_image(image,timeout=1,region=(1,1,1,1),desktop_coordinates=True),(11,21))

    def test_hotkey_unbind_and_discovery(self):
        with self.session() as s:
            dm = self.api(s)
            called = []
            dm.on_hotkey('CTRL+G',lambda:called.append(1))
            self.hooks.dispatch(E.KEY_G,{E.KEY_LEFTCTRL,E.KEY_G})
            self.assertTrue(dm.off_hotkey('CTRL+G'))
            self.assertEqual(dm.poll_hotkeys(),1)
            self.assertFalse(called)
            self.assertFalse(dm.off_hotkey('CTRL+G'))
            dm.on_hotkey('CTRL+G',lambda:called.append(2))
            self.hooks.dispatch(E.KEY_G,{E.KEY_LEFTCTRL,E.KEY_G})
            self.assertEqual(dm.poll_hotkeys(),1)
            self.assertEqual(called,[2])
            self.lib.save('Example',[{'type':'delay','seconds':0}],self.registry)
            self.assertEqual(dm.list_macros(),['Example'])
            self.assertEqual(set(dm.available_actions()),set(NATIVE_HELP))

    def test_every_command_has_help_and_valid_native_example(self):
        public={name for name,_ in inspect.getmembers(Automation,inspect.isfunction) if not name.startswith('_')}
        self.assertEqual(public,set(BY_NAME))
        self.assertEqual(public,set(BRAVO_EXPLANATIONS))
        for entry in BY_NAME.values():
            self.assertIn(entry.description,api_detail_text(entry))
            self.assertIn(BRAVO_HEADING,api_detail_text(entry))
            compile(entry.example,'<example>','exec')
        self.assertEqual(set(NATIVE_HELP),set(self.registry.actions))
        registry=self.registry
        class Validator:
            def key_code(self,key):return parse_keys(key)[0]
            def action(self,kind,**kwargs):self.run_actions([{'type':kind,**kwargs}])
            def run_actions(self,actions):registry.validate(actions)
        for name,(_,example,_) in NATIVE_HELP.items():
            with self.subTest(action=name):
                exec(compile(example,'<native example>','exec'),{'dm':Validator()})

    def test_preview_new_commands(self):
        path = self.root / 'preview.py'
        image = self.root / 'no.png'
        path.write_text('def main(dm):\n'
            '    dm.key_down("W")\n'
            '    assert dm.key_held("W")\n'
            '    dm.drag_to(2,3)\n'
            '    assert dm.mouse_position()==(2,3)\n'
            '    dm.key_up("W")\n'
            '    assert not dm.key_held("W")\n'
            '    assert dm.find_pixel("#FF0000") is None\n'
            f'    dm.screenshot({str(image)!r})\n'
            '    dm.stop()\n'
            '    raise RuntimeError("Stop failed")\n')
        runner=Path(__file__).resolve().parents[1]/'deckmacro_studio_runner.py'
        p=subprocess.run([sys.executable,str(runner),str(path),'--mode','preview'],capture_output=True,text=True,timeout=10)
        self.assertEqual(p.returncode,130,p.stdout+p.stderr)
        self.assertFalse(image.exists())


if __name__ == '__main__':
    unittest.main()
