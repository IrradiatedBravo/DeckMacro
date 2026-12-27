"""Studio emergency shortcut and exit flow without actual devices or a Tk display."""
import queue
import unittest
from unittest.mock import Mock
from deckmacro_studio import Studio, StudioEmergencyMonitor
# Load the same test-only Linux evdev constants fallback as the runtime suite.
import test_runtime
from deckmacro_hotkeys import command_for, DEFAULTS
from deckmacro_core import E


def fake_studio():
    studio=Studio.__new__(Studio)
    studio.process=None;studio.channel=None;studio.messages=queue.Queue()
    studio.paused=False;studio.closing=False;studio.stop_pending_proc=None
    studio.emergency_pending=False;studio.close_prompt_active=False;studio.destroyed=False
    studio.emergency_monitor=None;studio.root=Mock()
    studio.status=Mock();studio.emergency_status=Mock();studio.output=Mock()
    studio.editors={'tab':object()};studio.confirm=Mock(return_value=True)
    studio.clear_debug=Mock();studio.mode_widget=Mock();studio.side_tabs=Mock()
    studio.vars_tab=object();studio.run_button=Mock();studio.debug_button=Mock();studio.stop_button=Mock()
    return studio


class EmergencyTests(unittest.TestCase):
    def test_physical_chord_and_monitor_ignores_unrelated_hotkeys(self):
        monitor=StudioEmergencyMonitor()  # do not start real hardware thread
        monitor.listener.publish(True,False,{E.KEY_F11,E.KEY_F12})
        self.assertTrue(monitor.available.is_set())
        for command in ('stop','run','record',None):monitor.listener.dispatch(command)
        self.assertFalse(monitor.consume())
        for ctrl in (E.KEY_LEFTCTRL,E.KEY_RIGHTCTRL):
            for shift in (E.KEY_LEFTSHIFT,E.KEY_RIGHTSHIFT):
                command=command_for(E.KEY_F11,{ctrl,shift,E.KEY_F11},DEFAULTS)
                self.assertEqual(command,'emergency')
                monitor.listener.dispatch(command)
        # Repeated requests coalesce instead of producing multiple close dialogs.
        self.assertTrue(monitor.consume());self.assertFalse(monitor.consume())
        self.assertNotEqual(command_for(E.KEY_F11,{E.KEY_F11},DEFAULTS),'emergency')
        monitor.close()
        self.assertTrue(monitor.shutdown.is_set());self.assertFalse(monitor.available.is_set())

    def test_idle_emergency_closes_editor(self):
        s=fake_studio();s.emergency_monitor=Mock()
        self.assertTrue(s.emergency_exit())
        s.confirm.assert_called_once_with(s.editors['tab'])
        s.emergency_monitor.close.assert_called_once()
        s.root.destroy.assert_called_once()
        self.assertTrue(s.destroyed)
        self.assertFalse(s.emergency_exit());s.root.destroy.assert_called_once()

    def test_global_request_while_idle_closes_from_poll(self):
        s=fake_studio();s.emergency_monitor=Mock()
        s.emergency_monitor.available.is_set.return_value=True
        s.emergency_monitor.consume.return_value=True
        s.poll()
        self.assertTrue(s.destroyed)
        s.emergency_status.set.assert_called_with('Emergency: global')
        s.root.destroy.assert_called_once();s.root.after.assert_not_called()

    def test_idle_cancel_preserves_unsaved_work(self):
        s=fake_studio();s.confirm.return_value=False
        self.assertFalse(s.emergency_exit())
        self.assertFalse(s.destroyed);self.assertFalse(s.emergency_pending)
        s.root.destroy.assert_not_called()
        s.confirm.return_value=True
        self.assertTrue(s.emergency_exit())

    def test_active_emergency_stops_before_asking_to_close(self):
        s=fake_studio();proc=Mock();proc.poll.return_value=None;s.process=proc
        self.assertFalse(s.emergency_exit())
        proc.terminate.assert_called_once();s.confirm.assert_not_called();s.root.destroy.assert_not_called()
        self.assertTrue(s.emergency_pending)
        # Double notification from the focused binding plus global listener.
        self.assertFalse(s.emergency_exit());proc.terminate.assert_called_once()
        # A hung runner escalates only against the tracked subprocess.
        delay,callback=s.root.after.call_args.args
        self.assertEqual(delay,4000);callback();proc.kill.assert_called_once()
        # Close only after the runner reports that it has exited.
        s.messages.put((proc,'done',130));s.poll()
        s.confirm.assert_called_once();s.root.destroy.assert_called_once();self.assertTrue(s.destroyed)

    def test_active_emergency_cancel_leaves_stopped_editor_open(self):
        s=fake_studio();proc=Mock();proc.poll.return_value=None;s.process=proc;s.confirm.return_value=False
        s.emergency_exit();s.messages.put((proc,'done',130));s.poll()
        self.assertIsNone(s.process);self.assertFalse(s.emergency_pending);self.assertFalse(s.destroyed)
        proc.terminate.assert_called_once();s.root.destroy.assert_not_called()

    def test_stop_escalation_never_kills_a_later_runner(self):
        s=fake_studio();first=Mock();first.poll.return_value=None;s.process=first;s.stop()
        _,escalate=s.root.after.call_args.args
        second=Mock();s.process=second;escalate()
        first.kill.assert_not_called();second.kill.assert_not_called()


if __name__=='__main__':unittest.main()
