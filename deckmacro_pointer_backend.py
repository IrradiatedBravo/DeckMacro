"""Display-specific absolute-pointer adapters; the uinput engine stays separate."""
import ctypes
import ctypes.util
import json
import math
import os
import tempfile
import time
import uuid
from deckmacro_core import Cancelled

class KWinCursor:
    """One-shot compositor cursor query over the session bus, without sudo."""
    def __init__(self, stop):
        self.stop = stop
        self.lib = ctypes.CDLL(ctypes.util.find_library('dbus-1') or 'libdbus-1.so.3')
        P, S, I = ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int
        for name, args, result in [
            ('dbus_bus_get_private', [I,P], P),
            ('dbus_bus_get_unique_name', [P], S),
            ('dbus_connection_set_exit_on_disconnect', [P,I], None),
            ('dbus_connection_close', [P], None), ('dbus_connection_unref', [P], None),
            ('dbus_message_new_method_call', [S,S,S,S], P),
            ('dbus_message_append_args', [P,I], I), ('dbus_message_get_args', [P,P,I], I),
            ('dbus_message_unref', [P], None),
            ('dbus_connection_send_with_reply_and_block', [P,P,I,P], P),
            ('dbus_connection_read_write', [P,I], I), ('dbus_connection_pop_message', [P], P),
            ('dbus_message_is_method_call', [P,S,S], I), ('dbus_message_get_path', [P], S),
            ('dbus_message_new_method_return', [P], P),
            ('dbus_connection_send', [P,P,P], I), ('dbus_connection_flush', [P], None),
        ]:
            f=getattr(self.lib,name); f.argtypes=args; f.restype=result
        self.conn = self.lib.dbus_bus_get_private(0,None) # session bus
        if not self.conn: raise RuntimeError('Cannot connect to KDE session bus.')
        self.lib.dbus_connection_set_exit_on_disconnect(self.conn,0)

    def call(self,path,interface,method,args=(),reply_int=False):
        L=self.lib
        msg=L.dbus_message_new_method_call(b'org.kde.KWin',path.encode(),interface.encode(),method.encode())
        if not msg: raise RuntimeError('Could not create KDE cursor request.')
        try:
            strings=[ctypes.c_char_p(a.encode()) for a in args]
            if strings:
                varargs=[]
                for v in strings: varargs.extend((ctypes.c_int(ord('s')),ctypes.byref(v)))
                if not L.dbus_message_append_args(msg,*varargs,ctypes.c_int(0)):
                    raise RuntimeError('Could not encode KDE cursor request.')
            reply=L.dbus_connection_send_with_reply_and_block(self.conn,msg,800,None)
            if not reply: raise RuntimeError('KDE did not accept '+method+'.')
            try:
                if reply_int:
                    value=ctypes.c_int()
                    if not L.dbus_message_get_args(reply,None,ord('i'),ctypes.byref(value),ctypes.c_int(0)):
                        raise RuntimeError('Unexpected KDE script response.')
                    return value.value
            finally: L.dbus_message_unref(reply)
        finally: L.dbus_message_unref(msg)

    def position(self):
        if self.stop.is_set(): raise Cancelled()
        L=self.lib; token=uuid.uuid4().hex; plugin='deckmacro-'+token
        path='/DeckMacro/Cursor'+token
        unique=L.dbus_bus_get_unique_name(self.conn).decode()
        script=('var p = workspace.cursorPos; callDBus('+json.dumps(unique)+','+json.dumps(path)
                +',"org.deckmacro.Cursor","Report",String(p.x)+","+String(p.y));')
        filename=None; loaded=False
        try:
            with tempfile.NamedTemporaryFile(mode='w',suffix='.js',delete=False,encoding='utf-8') as f:
                filename=f.name; f.write(script)
            ident=self.call('/Scripting','org.kde.kwin.Scripting','loadScript',(filename,plugin),True)
            if ident<0: raise RuntimeError('KDE could not load the cursor query.')
            loaded=True
            if self.stop.is_set(): raise Cancelled()
            try: self.call('/Scripting/Script'+str(ident),'org.kde.kwin.Script','run')
            except RuntimeError:
                if self.stop.is_set(): raise Cancelled()
                self.call('/'+str(ident),'org.kde.kwin.Script','run')
            deadline=time.monotonic()+1.5
            while time.monotonic()<deadline:
                if self.stop.is_set(): raise Cancelled()
                L.dbus_connection_read_write(self.conn,50)
                while True:
                    msg=L.dbus_connection_pop_message(self.conn)
                    if not msg: break
                    try:
                        if not L.dbus_message_is_method_call(msg,b'org.deckmacro.Cursor',b'Report') or L.dbus_message_get_path(msg)!=path.encode(): continue
                        value=ctypes.c_char_p()
                        if not L.dbus_message_get_args(msg,None,ord('s'),ctypes.byref(value),ctypes.c_int(0)): continue
                        reply=L.dbus_message_new_method_return(msg)
                        if reply:
                            L.dbus_connection_send(self.conn,reply,None); L.dbus_message_unref(reply); L.dbus_connection_flush(self.conn)
                        x,y=map(float,value.value.decode().split(','))
                        if not (math.isfinite(x) and math.isfinite(y)): raise ValueError('Invalid cursor coordinates.')
                        return round(x),round(y)
                    finally: L.dbus_message_unref(msg)
            raise RuntimeError('KDE did not report the cursor position. Try instant absolute movement instead.')
        finally:
            if loaded:
                try: self.call('/Scripting','org.kde.kwin.Scripting','unloadScript',(plugin,))
                except Exception: pass
            if filename:
                try: os.unlink(filename)
                except OSError: pass

    def close(self):
        if self.conn:
            self.lib.dbus_connection_close(self.conn); self.lib.dbus_connection_unref(self.conn); self.conn=None


class UInputPosition:
    """Use the separately tested DeckMacro absolute-pointer module on Wayland."""
    def __init__(self, stop):
        self.stop = stop
        try:
            from deckmacro_position import AbsolutePointer
        except ImportError as exc:
            raise RuntimeError('Place deckmacro_position.py beside deckmacro.py in the DeckMacro folder.') from exc
        try:
            self.pointer = AbsolutePointer(stop=stop)
        except InterruptedError:
            if stop.is_set(): raise Cancelled()
            raise

    def position(self):
        # Only read the actual starting cursor position; never ask KWin to move it.
        if self.stop.is_set(): raise Cancelled()
        cursor = None
        try:
            cursor = KWinCursor(self.stop)
            return cursor.position()
        except Cancelled:
            raise
        except Exception as exc:
            if self.stop.is_set(): raise Cancelled()
            raise RuntimeError('Cannot read the starting cursor position for smooth absolute movement. '
                               'Use Instant (displace) for this action. Details: ' + str(exc)) from exc
        finally:
            if cursor is not None: cursor.close()

    def move(self, x, y):
        if self.stop.is_set(): raise Cancelled()
        try:
            self.pointer.move(x, y)
        except InterruptedError:
            if self.stop.is_set(): raise Cancelled()
            raise

    def close(self):
        self.pointer.close()


class X11Position:
    def __init__(self,stop):
        self.stop=stop; self.display=None
        self.lib=ctypes.CDLL(ctypes.util.find_library('X11') or 'libX11.so.6')
        for name,args,ret in [('XOpenDisplay',[ctypes.c_char_p],ctypes.c_void_p),
            ('XDefaultRootWindow',[ctypes.c_void_p],ctypes.c_ulong),
            ('XWarpPointer',[ctypes.c_void_p,ctypes.c_ulong,ctypes.c_ulong,ctypes.c_int,ctypes.c_int,ctypes.c_uint,ctypes.c_uint,ctypes.c_int,ctypes.c_int],ctypes.c_int),
            ('XQueryPointer',[ctypes.c_void_p,ctypes.c_ulong,ctypes.POINTER(ctypes.c_ulong),ctypes.POINTER(ctypes.c_ulong),ctypes.POINTER(ctypes.c_int),ctypes.POINTER(ctypes.c_int),ctypes.POINTER(ctypes.c_int),ctypes.POINTER(ctypes.c_int),ctypes.POINTER(ctypes.c_uint)],ctypes.c_int),
            ('XSync',[ctypes.c_void_p,ctypes.c_int],ctypes.c_int),('XCloseDisplay',[ctypes.c_void_p],ctypes.c_int)]:
            f=getattr(self.lib,name); f.argtypes=args; f.restype=ret
        self.display=self.lib.XOpenDisplay(None)
        if not self.display: raise RuntimeError('Could not connect to the X11 display.')
    def position(self):
        if self.stop.is_set(): raise Cancelled()
        root=ctypes.c_ulong(); child=ctypes.c_ulong(); x=ctypes.c_int(); y=ctypes.c_int()
        wx=ctypes.c_int(); wy=ctypes.c_int(); mask=ctypes.c_uint()
        if not self.lib.XQueryPointer(self.display,self.lib.XDefaultRootWindow(self.display),ctypes.byref(root),ctypes.byref(child),ctypes.byref(x),ctypes.byref(y),ctypes.byref(wx),ctypes.byref(wy),ctypes.byref(mask)):
            raise RuntimeError('Could not read X11 pointer position.')
        return x.value,y.value
    def move(self,x,y):
        if self.stop.is_set(): raise Cancelled()
        self.lib.XWarpPointer(self.display,0,self.lib.XDefaultRootWindow(self.display),0,0,0,0,x,y)
        self.lib.XSync(self.display,0)
    def close(self):
        if self.display: self.lib.XCloseDisplay(self.display); self.display=None


def position_backend(stop):
    if os.environ.get('XDG_SESSION_TYPE','').lower()=='wayland' or os.environ.get('WAYLAND_DISPLAY'):
        return UInputPosition(stop)
    if os.environ.get('DISPLAY'): return X11Position(stop)
    raise RuntimeError('No supported desktop display is available.')

