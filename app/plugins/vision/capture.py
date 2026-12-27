#!/usr/bin/env python3
"""DeckMacro Capture v0.2: read-only PipeWire benchmark. No saved frames/input."""
import argparse
import os
import resource
import sys
import time
import uuid
from dataclasses import dataclass

PORTAL = 'org.freedesktop.portal.Desktop'
ROOT = '/org/freedesktop/portal/desktop'
CAST = 'org.freedesktop.portal.ScreenCast'
REQUEST = 'org.freedesktop.portal.Request'
SESSION = 'org.freedesktop.portal.Session'

@dataclass(frozen=True)
class Frame:
    width: int
    height: int
    stride: int
    offset: int
    data: bytes

    def pixel(self, x, y):
        if not (0 <= x < self.width and 0 <= y < self.height):
            raise ValueError('Pixel outside captured frame')
        i = self.offset + y * self.stride + x * 4
        if i < 0 or i + 3 > len(self.data):
            raise ValueError('Invalid frame layout')
        return tuple(self.data[i:i+3])

class PortalCapture:
    def __init__(self, fps=10, stop=None):
        if not 1 <= fps <= 30:
            raise ValueError('FPS must be between 1 and 30')
        self.fps = fps
        self.monitor_bounds = None
        self.stop = stop
        self._disposed = False
        self._next_frame_at = 0.0
        self.session = None
        self.pipeline = None
        self.fd = None
        self.closed = False
        self.fd_given_to_pipeline = False
        self.session_match = None
        import dbus
        from dbus.mainloop.glib import DBusGMainLoop
        import gi
        gi.require_version('Gst', '1.0')
        gi.require_version('GstVideo', '1.0')
        from gi.repository import GLib, Gst, GstVideo
        DBusGMainLoop(set_as_default=True)
        Gst.init(None)
        self.dbus, self.GLib, self.Gst, self.GstVideo = dbus, GLib, Gst, GstVideo
        self.bus = dbus.SessionBus(private=True)
        self.portal = dbus.Interface(self.bus.get_object(PORTAL, ROOT), CAST)
        self.sender = self.bus.get_unique_name()[1:].replace('.', '_')

    def _check_stop(self):
        if self.stop is not None and self.stop.is_set():
            raise InterruptedError("Screen capture cancelled.")

    def _request(self, method, args, options, timeout=120):
        self._check_stop()
        d = self.dbus
        token = 'dm_' + uuid.uuid4().hex
        path = ROOT + '/request/' + self.sender + '/' + token
        options = dict(options, handle_token=d.String(token))
        result = []
        match = self.bus.add_signal_receiver(
            lambda status, values: result.append((int(status), values)),
            signal_name='Response', dbus_interface=REQUEST, bus_name=PORTAL,
            path=path)
        completed = False
        actual = path
        try:
            actual = str(method(*args, d.Dictionary(options, signature='sv'), timeout=15))
            if actual != path:
                raise RuntimeError('Portal returned an unexpected request path; capture not started')
            deadline = time.monotonic() + timeout
            context = self.GLib.MainContext.default()
            while not result:
                self._check_stop()
                while context.pending():
                    context.iteration(False)
                if time.monotonic() >= deadline:
                    raise TimeoutError('Screen-sharing request timed out')
                if not result:
                    time.sleep(.02)
            completed = True
            status, values = result[0]
            if status:
                raise RuntimeError(f'Screen-sharing request cancelled or rejected (code {status})')
            return values
        finally:
            match.remove()
            if not completed:
                try:
                    d.Interface(self.bus.get_object(PORTAL, actual), REQUEST).Close(timeout=2)
                except Exception:
                    pass

    def start(self):
        self._check_stop()
        d, Gst = self.dbus, self.Gst
        for element in ('pipewiresrc', 'queue', 'videorate', 'videoconvert', 'appsink'):
            if Gst.ElementFactory.find(element) is None:
                raise RuntimeError(f'Missing GStreamer element: {element}')
        values = self._request(self.portal.CreateSession, (), {
            'session_handle_token': d.String('dm_' + uuid.uuid4().hex)})
        self.session = str(values['session_handle'])
        self.session_match = self.bus.add_signal_receiver(
            self._session_closed, signal_name='Closed', dbus_interface=SESSION,
            bus_name=PORTAL, path=self.session)
        self._request(self.portal.SelectSources, (d.ObjectPath(self.session),), {
            'types': d.UInt32(1), 'multiple': d.Boolean(False),
            'cursor_mode': d.UInt32(1)})
        print('Choose one monitor in the KDE screen-sharing dialog.', flush=True)
        values = self._request(self.portal.Start, (d.ObjectPath(self.session), ''), {})
        streams = values.get('streams', [])
        if len(streams) != 1:
            raise RuntimeError('Expected exactly one selected screen')
        node, properties = streams[0]
        try:
            ox,oy=map(int,properties['position']); lw,lh=map(int,properties['size'])
            if lw>0 and lh>0 and all(-2147483648<=i<=2147483647 for i in (ox,oy,lw,lh)):
                self.monitor_bounds=(ox,oy,lw,lh)
        except (KeyError,TypeError,ValueError,OverflowError):
            pass  # Detection still works; coordinate reactions fail safely if unavailable.
        print('Portal stream:', int(node), '| logical size:', properties.get('size', 'unknown'),
              '| logical origin:', properties.get('position', 'unknown'), flush=True)
        self._check_stop()
        self.fd = self.portal.OpenPipeWireRemote(d.ObjectPath(self.session),
                    d.Dictionary({}, signature='sv'), timeout=10).take()
        # Keep only the newest queued frame. Drop frames before RGB conversion.
        self.pipeline = Gst.parse_launch(
            f'pipewiresrc fd={self.fd} path={int(node)} do-timestamp=true ! '
            'queue max-size-buffers=1 max-size-bytes=0 max-size-time=0 leaky=downstream ! '
            f'videorate name=capture_rate drop-only=true max-rate={self.fps} ! '
            f'video/x-raw,framerate={self.fps}/1 ! '
            'videoconvert ! video/x-raw,format=RGBx ! '
            'appsink name=frames max-buffers=1 drop=true sync=false enable-last-sample=false')
        self.sink = self.pipeline.get_by_name('frames')
        self.fd_given_to_pipeline = True
        if self.pipeline.set_state(Gst.State.PLAYING) == Gst.StateChangeReturn.FAILURE:
            raise RuntimeError('GStreamer could not start the capture pipeline')

    def _session_closed(self, *_args):
        self.closed = True

    def pull(self, timeout=.2):
        # Independently limit Python frame copies by monotonic wall time.
        # The one-slot leaky queue and appsink retain only the newest sample.
        self._check_stop()
        deadline = time.monotonic() + max(0.0, timeout)
        Gst = self.Gst
        context = self.GLib.MainContext.default()
        while context.pending():
            context.iteration(False)
        if self.closed:
            raise RuntimeError('Screen-sharing session closed')
        msg = self.pipeline.get_bus().pop_filtered(Gst.MessageType.ERROR | Gst.MessageType.EOS)
        if msg:
            if msg.type == Gst.MessageType.ERROR:
                error, debug = msg.parse_error()
                raise RuntimeError(f'GStreamer: {error.message} ({debug})')
            raise RuntimeError('Screen capture ended')
        remaining_wait = self._next_frame_at - time.monotonic()
        if remaining_wait > 0:
            time.sleep(min(remaining_wait, max(0.0, deadline - time.monotonic())))
            if time.monotonic() < self._next_frame_at:
                return None
        sample = self.sink.emit('try-pull-sample',
                                int(max(0.0, deadline - time.monotonic()) * Gst.SECOND))
        self._check_stop()
        if sample is None:
            return None
        self._next_frame_at = time.monotonic() + 1.0 / self.fps
        caps = sample.get_caps()
        info = self.GstVideo.VideoInfo.new_from_caps(caps)
        if info is None:
            raise RuntimeError('Cannot read video frame format')
        buffer = sample.get_buffer()
        meta = self.GstVideo.buffer_get_video_meta(buffer)
        stride = int(meta.stride[0] if meta else info.stride[0])
        offset = int(meta.offset[0] if meta else info.offset[0])
        # One full copy into RAM, no PNG compression or disk writes.
        raw = buffer.extract_dup(0, buffer.get_size())
        return Frame(int(info.width), int(info.height), stride, offset, raw)

    def close(self):
        if self._disposed:
            return
        self._disposed = True
        try:
            if self.pipeline is not None:
                self.pipeline.set_state(self.Gst.State.NULL)
                self.pipeline = None
                self.sink = None
        finally:
            if self.session_match is not None:
                self.session_match.remove()
            if self.session is not None:
                try:
                    self.dbus.Interface(self.bus.get_object(PORTAL, self.session), SESSION).Close(timeout=3)
                except Exception as exc:
                    print('Portal cleanup:', exc, file=sys.stderr)
                self.session = None
            if self.fd is not None and not self.fd_given_to_pipeline:
                os.close(self.fd)
            # Once passed to the source, leave FD ownership to GStreamer/PipeWire.
            # This standalone benchmark exits immediately after close.
            self.bus.close()


def benchmark(fps, seconds):
    capture = None
    try:
        capture = PortalCapture(fps)
        capture.start()
        print('Waiting for first frame...', flush=True)
        start = time.monotonic()
        first = None
        while first is None and time.monotonic() - start < 15:
            first = capture.pull()
        if first is None:
            raise TimeoutError('No frames arrived in 15 seconds')
        print(f'First frame: {first.width} x {first.height} in {time.monotonic()-start:.2f}s')
        negotiated = capture.sink.get_static_pad('sink').get_current_caps()
        print('Negotiated sink format:', negotiated.to_string() if negotiated else 'unknown')
        print(f'Benchmark: {seconds}s, maximum {fps} FPS. Move a window or play a video.', flush=True)
        start = time.monotonic()
        cpu_start = time.process_time()
        count = 0
        latest = first
        del first
        while time.monotonic() - start < seconds:
            frame = capture.pull()
            if frame is not None:
                latest = frame
                count += 1
        elapsed = time.monotonic() - start
        cpu = time.process_time() - cpu_start
        print('\n=== DeckMacro Capture results ===')
        print(f'Frame size: {latest.width} x {latest.height}')
        print(f'Frames processed: {count}')
        rate = capture.pipeline.get_by_name('capture_rate')
        if rate is not None:
            print(f'GStreamer rate stage: in={rate.get_property("in")}, out={rate.get_property("out")}, dropped={rate.get_property("drop")}')
        print(f'Observed processing FPS: {count/elapsed:.2f}')
        print(f'Capture process CPU: {100*cpu/elapsed:.1f}% (100% = one CPU core)')
        print(f'Capture process peak RSS: {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024:.1f} MiB')
        print(f'Latest frame buffer: {len(latest.data)/1048576:.2f} MiB')
        print('Centre pixel: #%02X%02X%02X' % latest.pixel(latest.width//2, latest.height//2))
        if count == 0:
            print('No additional frames received; retry with changing screen content.')
        print('No screenshots saved. No input sent.')
    finally:
        if capture is not None:
            capture.close()
        print('Capture ended.', flush=True)

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fps', type=int, choices=range(1, 31), default=10, metavar='1-30')
    parser.add_argument('--seconds', type=int, choices=range(3, 61), default=10, metavar='3-60')
    args = parser.parse_args()
    try:
        benchmark(args.fps, args.seconds)
    except KeyboardInterrupt:
        print('Cancelled.')
        sys.exit(130)
    except Exception as exc:
        print(f'Capture failed: {type(exc).__name__}: {exc}', file=sys.stderr)
        sys.exit(1)
