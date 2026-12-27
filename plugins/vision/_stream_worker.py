"""Native capture process: one portal session; send frames only when requested."""
import faulthandler
import resource
import signal
import socket
import struct
import sys
import threading
import time
import traceback
from .stream import HEADER, MAX_ERROR, frame_layout


def serve(sock, fps, stop, backend_factory=None):
    backend=None
    try:
        if backend_factory is None:
            from .capture import PortalCapture
            backend_factory=PortalCapture
        backend=backend_factory(fps=fps,stop=stop)
        backend.start()
        bounds=getattr(backend,'monitor_bounds',None)
        payload=struct.pack('>iiii',*bounds) if bounds is not None else b''
        sock.sendall(HEADER.pack(b'R',0,0,0,0,len(payload))+payload)
        sock.settimeout(.2)
        while not stop.is_set():
            try: cmd=sock.recv(1)
            except socket.timeout: continue
            if cmd in (b'',b'Q'): break
            if cmd != b'F': raise ValueError('Invalid capture command.')
            deadline=time.monotonic()+8
            frame=None
            while frame is None and not stop.is_set():
                remaining=deadline-time.monotonic()
                if remaining<=0: raise TimeoutError('No fresh screen frame arrived.')
                frame=backend.pull(min(.1,remaining))
            if stop.is_set(): break
            w,h,stride,offset,n=frame.width,frame.height,frame.stride,frame.offset,len(frame.data)
            frame_layout(w,h,stride,offset,n)
            sock.settimeout(5)
            sock.sendall(HEADER.pack(b'F',w,h,stride,offset,n))
            sock.sendall(frame.data)
            del frame
            sock.settimeout(.2)
        return 0
    except (BrokenPipeError, ConnectionResetError, InterruptedError):
        return 0 if stop.is_set() else 1
    except Exception as exc:
        traceback.print_exc()
        msg=(str(exc) or type(exc).__name__).encode('utf-8',errors='replace')[:MAX_ERROR]
        try:
            sock.settimeout(.5)
            sock.sendall(HEADER.pack(b'E',0,0,0,0,len(msg))+msg)
        except OSError: pass
        return 1
    finally:
        if backend is not None: backend.close()


def main():
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    faulthandler.enable()
    stop=threading.Event()
    signal.signal(signal.SIGTERM,lambda *_:stop.set())
    signal.signal(signal.SIGINT,lambda *_:stop.set())
    with socket.socket(fileno=int(sys.argv[1])) as sock:
        return serve(sock,int(sys.argv[2]),stop)

if __name__=='__main__': sys.exit(main())
