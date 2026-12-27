"""Read actual desktop coordinates while recording. Never injects input.
KWin: a temporary script reports cursor changes over a private D-Bus connection.
X11: poll the root pointer at up to 120 Hz. No global hooks outside recording.
"""
import ctypes
import json
import math
import os
import tempfile
import time
import uuid
from deckmacro_core import Cancelled
from deckmacro_pointer_backend import KWinCursor, X11Position


class KWinPositionStream:
    def __init__(self, stop):
        self.stop = stop
        self.bus = KWinCursor(stop)
        self.plugin = 'deckmacro-record-' + uuid.uuid4().hex
        self.path = '/DeckMacro/Record' + uuid.uuid4().hex
        self.filename = None
        self.loaded = False
        self.initial = None
        try:
            unique = self.bus.lib.dbus_bus_get_unique_name(self.bus.conn).decode()
            # Integer logical pixels. Suppress duplicates but retain the final point.
            # A finite lifespan bounds overhead if the process is forcibly killed.
            script = '''var last = ""; var started = Date.now();
function report() {
    if (Date.now() - started > 3600000) { workspace.cursorPosChanged.disconnect(report); return; }
    var p = workspace.cursorPos;
    var xy = String(Math.round(p.x)) + "," + String(Math.round(p.y));
    if (xy === last) return;
    last = xy;
    callDBus(%s, %s, "org.deckmacro.Cursor", "Report", String(Date.now()) + "," + xy);
}
workspace.cursorPosChanged.connect(report);
report();
''' % (json.dumps(unique), json.dumps(self.path))
            with tempfile.NamedTemporaryFile(mode='w', suffix='.js', delete=False, encoding='utf-8') as f:
                self.filename = f.name
                f.write(script)
            ident = self.bus.call('/Scripting','org.kde.kwin.Scripting','loadScript',(self.filename,self.plugin),True)
            if ident < 0: raise RuntimeError('KDE could not load the cursor recording script.')
            self.loaded = True
            if stop.is_set(): raise Cancelled()
            try: self.bus.call('/Scripting/Script'+str(ident),'org.kde.kwin.Script','run')
            except RuntimeError:
                if stop.is_set(): raise Cancelled()
                self.bus.call('/'+str(ident),'org.kde.kwin.Script','run')
            deadline = time.monotonic()+2
            while not stop.is_set() and time.monotonic()<deadline:
                samples = self.read()
                if samples:
                    self.initial = samples[-1]
                    return
                stop.wait(.01)
            if stop.is_set(): raise Cancelled()
            raise RuntimeError('KDE did not report cursor coordinates. Record in Relative mode instead.')
        except BaseException:
            try: self.close()
            except Exception: pass
            raise

    def read(self):
        L=self.bus.lib; conn=self.bus.conn; samples=[]
        if not L.dbus_connection_read_write(conn,0):
            raise RuntimeError('Cursor recording connection was lost.')
        for _ in range(2048):
            msg=L.dbus_connection_pop_message(conn)
            if not msg: break
            try:
                if not L.dbus_message_is_method_call(msg,b'org.deckmacro.Cursor',b'Report') or L.dbus_message_get_path(msg)!=self.path.encode(): continue
                value=ctypes.c_char_p()
                if not L.dbus_message_get_args(msg,None,ord('s'),ctypes.byref(value),ctypes.c_int(0)): continue
                reply=L.dbus_message_new_method_return(msg)
                if reply:
                    L.dbus_connection_send(conn,reply,None); L.dbus_message_unref(reply)
                stamp,x,y=map(float,value.value.decode().split(','))
                if not all(map(math.isfinite,(stamp,x,y))) or abs(x)>100000 or abs(y)>100000:
                    raise RuntimeError('Invalid desktop coordinates from KDE.')
                samples.append((stamp/1000,round(x),round(y)))
            finally: L.dbus_message_unref(msg)
        # Nonblocking pump to send queued replies.
        L.dbus_connection_read_write(conn,0)
        return samples

    def close(self):
        try:
            if self.loaded:
                self.loaded=False
                self.bus.call('/Scripting','org.kde.kwin.Scripting','unloadScript',(self.plugin,))
        finally:
            try: self.bus.close()
            finally:
                if self.filename:
                    try: os.unlink(self.filename)
                    except OSError: pass
                    self.filename=None


class X11PositionStream:
    def __init__(self,stop):
        self.reader=X11Position(stop)
        try:
            x,y=self.reader.position()
            self.initial=(time.time(),x,y)
            self.last=(x,y)
        except BaseException:
            self.reader.close(); raise
    def read(self):
        x,y=self.reader.position()
        if (x,y)==self.last: return []
        self.last=(x,y)
        return [(time.time(),x,y)]
    def close(self): self.reader.close()


def open_stream(stop):
    if os.environ.get('XDG_SESSION_TYPE','').lower()=='wayland' or os.environ.get('WAYLAND_DISPLAY'):
        return KWinPositionStream(stop)
    if os.environ.get('DISPLAY'): return X11PositionStream(stop)
    raise RuntimeError('No supported desktop display for absolute recording.')


def build_dual_recording(timeline, start):
    """Merge raw evdev frames and actual cursor coordinates by timestamp.
    Both streams stay in the saved macro; playback chooses one movement stream.
    """
    from deckmacro_core import E
    actions=[]; last=start; group_start=None
    for stamp, events, pos in sorted(timeline,key=lambda item:(item[0],item[2] is None)):
        stamp=max(last,stamp)
        frame={'dt':0.0,'events':events}
        if pos is not None: frame['position']=list(pos)
        movement=(pos is not None or bool(events) and all(t==E.EV_REL and c in (E.REL_X,E.REL_Y) for t,c,v in events))
        delay=stamp-last
        if movement and group_start is not None and stamp-group_start<=.25 and delay<=.08:
            frame['dt']=delay; actions[-1]['frames'].append(frame)
        else:
            actions.append({'type':'recorded','delay':delay,'frames':[frame],'dual_mouse':True})
            group_start=stamp if movement else None
        last=stamp
    return actions
