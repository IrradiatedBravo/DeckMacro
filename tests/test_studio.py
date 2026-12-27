"""Tests of Studio logic and debugger using real isolated preview subprocesses."""
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import unittest
from deckmacro_studio_catalog import clean_paste, completion_prefix, completions, next_indent, search
from deckmacro_studio_debug import Channel, display_value
from deckmacro_studio_runner import PreviewAutomation
import threading

RUNNER=Path(__file__).resolve().parents[1]/'deckmacro_studio_runner.py'

class StudioTests(unittest.TestCase):
    def test_complete_and_search(self):
        self.assertEqual(completion_prefix('    result = dm.wa'),'wa')
        self.assertIsNone(completion_prefix('obj.wa'))
        self.assertEqual([e.name for e in completions('wait')],['wait','wait_for_colour','wait_for_image','wait_for_input','wait_for_pixel','wait_ms'])
        self.assertIn('move_to',[e.name for e in search('mouse logical')])
    def test_paste_and_indent(self):
        source='def main(dm):\n    pass\n'
        self.assertEqual(clean_paste('```python\n'+source+'```'),source)
        self.assertEqual(clean_paste(source),source)
        self.assertEqual(clean_paste("print('```')"),"print('```')")
        self.assertEqual(next_indent('    if True:'),'        ')
        self.assertEqual(next_indent('    dm.wait(1)'), '    ')
    def test_value_display_no_custom_repr(self):
        class Bad:
            def __repr__(self):raise AssertionError('Do not invoke repr')
        self.assertEqual(display_value(Bad()),'<Bad>')
        self.assertEqual(display_value([1,'a']),"[1, 'a']")
    def test_preview_runner_executes(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'test.py';path.write_text('def main(dm):\n    dm.press("H")\n    print("SUCCESS")\n')
            proc=subprocess.run([sys.executable,str(RUNNER),str(path),'--mode','preview'],capture_output=True,text=True,timeout=10)
            self.assertEqual(proc.returncode,0,proc.stderr)
            self.assertIn("[preview] press('H')",proc.stdout);self.assertIn('SUCCESS',proc.stdout)
    def run_debug(self,command_sequence,source,breakpoints):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder).resolve()/'test.py';path.write_text(source)
            a,b=socket.socketpair();channel=Channel(a)
            proc=subprocess.Popen([sys.executable,str(RUNNER),str(path),'--mode','preview','--debug-fd',str(b.fileno()),
                                  '--breakpoints',json.dumps({str(path):breakpoints})],pass_fds=(b.fileno(),),stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
            b.close();events=[]
            try:
                for command in command_sequence:
                    data=channel.receive(5)
                    self.assertIsNotNone(data,'Debugger timeout')
                    self.assertEqual(data['event'],'paused')
                    events.append(data)
                    channel.send({'command':command})
                out,err=proc.communicate(timeout=10)
                return events,proc.returncode,out,err
            finally:
                if proc.poll() is None:proc.kill();proc.wait()
                channel.close()
                if proc.stdout:proc.stdout.close()
                if proc.stderr:proc.stderr.close()
    def test_debug_breakpoint_locals_and_step(self):
        source='def main(dm):\n    value=42\n    dm.press("H")\n    print(value)\n'
        events,code,out,err=self.run_debug(['continue','step','continue'],source,[3])
        self.assertEqual(code,0,err)
        self.assertEqual([e['line'] for e in events],[1,3,4])
        self.assertIn(['value','42'],events[1]['locals'])
        self.assertIn('42',out)
    def test_debug_stop_at_first_line(self):
        events,code,out,err=self.run_debug(['stop'],'def main(dm):\n    raise Exception("not reached")\n',[])
        self.assertEqual(code,130,err)
        self.assertNotIn('not reached',out+err)
    def test_catalog_matches_live_api(self):
        # The API module does require evdev; test_runtime installs a test-only
        # constants stub when evdev is unavailable.
        try:
            from deckmacro_script_api import Automation
        except ImportError:
            import test_runtime
            from deckmacro_script_api import Automation
        from deckmacro_studio_catalog import BY_NAME
        for name in BY_NAME:self.assertTrue(callable(getattr(Automation,name)),name)

if __name__=='__main__':unittest.main()
