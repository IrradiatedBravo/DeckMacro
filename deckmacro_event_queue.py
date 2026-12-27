"""Device-independent cooperative event scheduler shared by Live and Preview."""
import math
import queue
import threading
import time
from dataclasses import dataclass

@dataclass
class Timer:
    callback: object
    interval: float
    repeat: bool
    due: float

class EventDispatcher:
    def __init__(self):
        self.timers={}
        self.lock=threading.Lock()
        self.pending=queue.Queue(maxsize=32)
        self._next_timer=1
        self._dispatching=False
        self._paused_at=None
        self._prefer_input=False

    def enqueue(self, callback):
        with self.lock:
            if self._paused_at is not None:return False
            try:self.pending.put_nowait(callback);return True
            except queue.Full:return False

    def set_timer(self, interval, callback, repeat=True):
        if isinstance(interval,bool) or not isinstance(interval,(int,float)) or not math.isfinite(interval) or not .01<=interval<=86400:
            raise ValueError('Timer interval must be .01 to 86400 seconds.')
        if not callable(callback) or type(repeat) is not bool:raise ValueError('Supply a callable and boolean repeat.')
        with self.lock:
            if len(self.timers)>=64:raise ValueError('At most 64 timers per script.')
            ident=self._next_timer;self._next_timer+=1
            self.timers[ident]=Timer(callback,interval,repeat,time.monotonic()+interval)
            return ident

    def cancel_timer(self, ident):
        with self.lock:return self.timers.pop(ident,None) is not None

    def list_timers(self):
        with self.lock:return [{'id':ident,'interval':t.interval,'repeat':t.repeat} for ident,t in self.timers.items()]

    def _take_timer(self, served):
        with self.lock:
            if self._paused_at is not None:return None
            now=time.monotonic()
            candidates=[(t.due,ident,t) for ident,t in self.timers.items() if ident not in served and t.due<=now]
            if not candidates:return None
            _,ident,t=min(candidates,key=lambda x:(x[0],x[1]))
            if not t.repeat:del self.timers[ident]
            # Repeating timers use fixed-delay scheduling after callback completion.
            else:t.due=float('inf')
            return ident,t

    def begin_pause(self):
        with self.lock:
            if self._paused_at is not None:raise RuntimeError('Already paused.')
            self._paused_at=time.monotonic()
            while True:
                try:self.pending.get_nowait()
                except queue.Empty:break

    def end_pause(self):
        with self.lock:
            if self._paused_at is None:return
            delta=time.monotonic()-self._paused_at
            for t in self.timers.values():t.due+=delta
            self._paused_at=None

    def poll(self, stop, timeout=0, max_callbacks=32):
        """Pump callbacks only at cooperative checkpoints on the script thread."""
        if self._dispatching:
            # A callback may use dm.wait(), but must never recursively dispatch.
            stop.wait(timeout)
            return 0
        deadline=time.monotonic()+timeout
        count=0;served=set()
        self._dispatching=True
        try:
            while count<max_callbacks and not stop.is_set():
                with self.lock:
                    if self._paused_at is not None:break
                if self._prefer_input:
                    try:callback=self.pending.get_nowait()
                    except queue.Empty:pass
                    else:
                        if stop.is_set():break
                        self._prefer_input=False
                        callback();count+=1;continue
                item=self._take_timer(served)
                if item:
                    self._prefer_input=True
                    ident,t=item;served.add(ident)
                    if stop.is_set():break
                    try:t.callback()
                    finally:
                        with self.lock:
                            if self.timers.get(ident) is t:t.due=time.monotonic()+t.interval
                    count+=1;continue
                try:callback=self.pending.get_nowait()
                except queue.Empty:
                    remaining=deadline-time.monotonic()
                    if count or remaining<=0:break
                    # Wake often enough for due timers even if no key arrives.
                    try:callback=self.pending.get(timeout=min(.01,remaining))
                    except queue.Empty:continue
                if stop.is_set():break
                self._prefer_input=False
                callback();count+=1
            return count
        finally:self._dispatching=False

    def listen(self, stop):
        while not stop.is_set():self.poll(stop,.1)
