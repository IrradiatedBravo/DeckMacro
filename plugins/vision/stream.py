"""Bounded, in-memory transport to the isolated Vision capture process."""
import select
import socket
import struct
import subprocess
import sys
import time
from pathlib import Path

# One response per request, no background queue. Frame payload is RGBx.
HEADER = struct.Struct('>cIIIII')
MAX_PIXELS = 16_000_000
MAX_BYTES = 128_000_000
MAX_ERROR = 8192


def frame_layout(w, h, stride, offset, n):
    if not (0 < w and 0 < h and w*h <= MAX_PIXELS and stride >= w*4
            and 0 <= offset and offset+(h-1)*stride+w*4 <= n <= MAX_BYTES):
        raise ValueError('Invalid isolated capture frame layout.')


class IsolatedCapture:
    def __init__(self, fps, stop):
        if not isinstance(fps, int) or not 1 <= fps <= 30:
            raise ValueError('FPS must be an integer between 1 and 30.')
        self.fps = fps
        self.stop = stop
        self.child = None
        self.sock = None
        self.ready = False
        self.monitor_bounds = None
        self.broken = False
        self.closed = False

    def _check(self, stop=None):
        if (self.stop is not None and self.stop.is_set()) or (stop is not None and stop.is_set()):
            raise InterruptedError('Vision cancelled.')

    def _exit_error(self):
        code = self.child.poll() if self.child else None
        if code is None and self.child:
            try: code = self.child.wait(timeout=.2)
            except subprocess.TimeoutExpired: pass
        return RuntimeError(f'Vision capture helper disconnected (exit code {code if code is not None else "unknown"}). Macro stopped.')

    def _read(self, n, deadline, stop=None):
        out = bytearray(n)
        view = memoryview(out)
        pos = 0
        while pos < n:
            self._check(stop)
            left = deadline-time.monotonic()
            if left <= 0:
                raise TimeoutError('Vision capture helper timed out. Macro stopped.')
            if not select.select([self.sock], [], [], min(.05,left))[0]:
                if self.child.poll() is not None: raise self._exit_error()
                continue
            count = self.sock.recv_into(view[pos:], min(n-pos, 1024*1024))
            if not count: raise self._exit_error()
            pos += count
        self._check(stop)
        return out

    def _response(self, deadline, stop=None):
        kind,w,h,stride,offset,n = HEADER.unpack(self._read(HEADER.size,deadline,stop))
        if kind == b'E':
            if not 0 < n <= MAX_ERROR: raise RuntimeError('Invalid capture helper error message.')
            message = self._read(n,deadline,stop).decode('utf-8',errors='replace')
            raise RuntimeError('Vision capture: '+message)
        if kind == b'R' and (w,h,stride,offset)==(0,0,0,0) and n in (0,16):
            if self.ready: raise RuntimeError('Unexpected repeated readiness response.')
            if n:
                bounds=struct.unpack('>iiii',self._read(n,deadline,stop))
                if bounds[2]<=0 or bounds[3]<=0: raise RuntimeError('Invalid monitor geometry.')
                self.monitor_bounds=bounds
            return None
        if kind != b'F': raise RuntimeError('Unexpected capture helper response.')
        frame_layout(w,h,stride,offset,n)
        from .capture import Frame  # pure Python dataclass; does not initialise GI/D-Bus
        return Frame(w,h,stride,offset,self._read(n,deadline,stop))

    def start(self):
        if self.closed or self.child is not None: raise RuntimeError('Capture session cannot be reused.')
        self._check()
        self.sock, peer = socket.socketpair()
        try:
            self.child = subprocess.Popen(
                [sys.executable,'-X','faulthandler','-u','-m','plugins.vision._stream_worker',
                 str(peer.fileno()),str(self.fps)],
                cwd=Path(__file__).resolve().parents[2], pass_fds=(peer.fileno(),),
                stdin=subprocess.DEVNULL, start_new_session=True)
        except BaseException:
            self.sock.close(); self.sock=None; self.closed=True
            raise
        finally:
            peer.close()
        try:
            if self._response(time.monotonic()+165) is not None:
                raise RuntimeError('Capture helper sent a frame before it was requested.')
            self.ready=True
        except BaseException:
            self.broken=True
            self.close()
            raise

    def capture(self, stop=None, timeout=8):
        if not self.ready or self.closed or self.broken:
            raise RuntimeError('Vision capture session is not available.')
        self._check(stop)
        try:
            self.sock.sendall(b'F')
            frame=self._response(time.monotonic()+timeout,stop)
            if frame is None: raise RuntimeError('Capture helper did not return a frame.')
            return frame
        except BaseException:
            self.broken=True
            raise

    def close(self):
        if self.closed: return
        self.closed=True
        child=self.child
        cancelled = self.stop is not None and self.stop.is_set()
        graceful = self.ready and not self.broken and not cancelled
        if self.sock is not None:
            if graceful and child is not None and child.poll() is None:
                try: self.sock.sendall(b'Q')
                except OSError: graceful=False
            self.sock.close(); self.sock=None
        if child is None: return
        if graceful:
            try:
                code=child.wait(timeout=5)
                if code != 0: raise RuntimeError(f'Vision helper cleanup failed (exit code {code}).')
                return
            except subprocess.TimeoutExpired:
                graceful=False
        # Only this Popen child is signalled, never a process group or desktop process.
        if child.poll() is None:
            child.terminate()
            try: child.wait(timeout=2)
            except subprocess.TimeoutExpired:
                child.kill(); child.wait(timeout=2)
        if not cancelled and not self.broken:
            raise RuntimeError('Vision helper did not shut down normally. Macro stopped.')
