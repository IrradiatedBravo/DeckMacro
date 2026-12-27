"""Isolated, single-shot capture. Binary RGB over stdout; diagnostics on stderr."""
import faulthandler
import os
import resource
import signal
import struct
import sys
import threading
import traceback

MAGIC = b'DMV1'


def main():
    # Keep the binary protocol separate from all Python and native-library logs.
    result_fd = os.dup(sys.stdout.fileno())
    os.dup2(sys.stderr.fileno(), sys.stdout.fileno())
    # Avoid writing screen buffers into a conventional core dump.
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    faulthandler.enable(file=sys.stderr)
    stop = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    session = None
    try:
        from .detection import _NativeVisionSession, MAX_PIXELS, check_stop
        session = _NativeVisionSession(stop, fps=5)
        try:
            session.start()
            # Give the user time to switch after the permission dialog.
            if stop.wait(3):
                raise InterruptedError('Capture cancelled.')
            fresh = session.capture(stop, timeout=8)
            w, h = fresh.width, fresh.height
            if not (w > 0 and h > 0 and w*h <= MAX_PIXELS):
                raise ValueError('Unsupported screenshot dimensions.')
            rgb = fresh.rgb
            if len(rgb) != w*h*3:
                raise ValueError('Invalid screenshot buffer.')
        finally:
            session.close()
        check_stop(stop)
        # Only publish a complete frame after successful stream cleanup.
        with os.fdopen(result_fd, 'wb') as output:
            result_fd = None
            output.write(struct.pack('>4sII', MAGIC, w, h))
            output.write(rgb)
        return 0
    except InterruptedError:
        print('Capture cancelled.', file=sys.stderr)
        return 2
    except Exception:
        traceback.print_exc(file=sys.stderr)
        return 1
    finally:
        if result_fd is not None:
            os.close(result_fd)


if __name__ == '__main__':
    sys.exit(main())
