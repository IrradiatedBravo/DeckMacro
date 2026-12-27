"""DeckMacro Vision v1: local screen capture, RGB sampling, exact image search.
No background capture on import. No input injection. Screenshot-pixel coordinates.
"""
import argparse
import math
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import tempfile
import time
import threading
import zlib
from dataclasses import dataclass

MAX_PIXELS = 16_000_000
MAX_PNG = 100_000_000


def check_stop(stop):
    if stop is not None and stop.is_set():
        raise InterruptedError('Vision cancelled.')


@dataclass(frozen=True)
class Frame:
    width: int
    height: int
    rgb: bytes

    def pixel(self, x, y):
        if not (0 <= x < self.width and 0 <= y < self.height):
            raise ValueError(f'Pixel ({x}, {y}) is outside the {self.width} x {self.height} screenshot.')
        i = (y*self.width+x)*3
        return tuple(self.rgb[i:i+3])

    def crop(self, x, y, w, h):
        if not (w>0 and h>0 and x>=0 and y>=0 and x+w<=self.width and y+h<=self.height):
            raise ValueError('Crop lies outside screenshot.')
        return Frame(w,h,b''.join(self.rgb[(j*self.width+x)*3:(j*self.width+x+w)*3] for j in range(y,y+h)))


def _size(w,h):
    if w<1 or h<1 or w*h>MAX_PIXELS:
        raise ValueError('Image dimensions exceed Vision v1 limits (16 million pixels).')


def _paeth(a,b,c):
    p=a+b-c; pa=abs(p-a); pb=abs(p-b); pc=abs(p-c)
    return a if pa<=pb and pa<=pc else b if pb<=pc else c


def _read_png(path, stop=None):
    """Dependency-free decoder for ordinary non-interlaced 8-bit PNGs."""
    check_stop(stop)
    with open(path,'rb') as f: data=f.read(MAX_PNG+1)
    if len(data)>MAX_PNG or data[:8]!=b'\x89PNG\r\n\x1a\n': raise ValueError('Expected a PNG under 100 MB.')
    pos=8; header=None; chunks=[]; palette=None; ended=False
    while pos+12<=len(data):
        check_stop(stop)
        n=struct.unpack_from('>I',data,pos)[0]; kind=data[pos+4:pos+8]; end=pos+12+n
        if end>len(data): raise ValueError('Truncated PNG.')
        block=data[pos+8:end-4]
        if zlib.crc32(kind+block)!=struct.unpack_from('>I',data,end-4)[0]: raise ValueError('Invalid PNG checksum.')
        if kind==b'IHDR':
            if len(block)!=13 or header is not None: raise ValueError('Invalid PNG header.')
            header=struct.unpack('>IIBBBBB',block)
        elif kind==b'PLTE': palette=block
        elif kind==b'IDAT': chunks.append(block)
        elif kind==b'IEND': ended=True; break
        pos=end
    if not header or not ended or not chunks: raise ValueError('Incomplete PNG.')
    w,h,depth,colour,compression,filter_method,interlace=header; _size(w,h)
    channels={0:1,2:3,3:1,4:2,6:4}.get(colour)
    if depth!=8 or not channels or compression or filter_method or interlace:
        raise ValueError('Without Pillow, use a non-interlaced 8-bit PNG (RGB, RGBA, grayscale or indexed).')
    stride=w*channels; expected=h*(stride+1); dec=zlib.decompressobj()
    raw=dec.decompress(b''.join(chunks),expected+1)
    if len(raw)!=expected or not dec.eof or dec.unconsumed_tail: raise ValueError('Invalid PNG data size.')
    prev=bytearray(stride); rgb=bytearray(w*h*3)
    for y in range(h):
        check_stop(stop)
        start=y*(stride+1); mode=raw[start]; row=bytearray(raw[start+1:start+1+stride])
        if mode>4: raise ValueError('Unsupported PNG filter.')
        if mode==1:
            for i in range(channels,stride): row[i]=(row[i]+row[i-channels])&255
        elif mode==2:
            for i in range(stride): row[i]=(row[i]+prev[i])&255
        elif mode in (3,4):
            for i in range(stride):
                a=row[i-channels] if i>=channels else 0; b=prev[i]; c=prev[i-channels] if i>=channels else 0
                row[i]=(row[i]+((a+b)//2 if mode==3 else _paeth(a,b,c)))&255
        out=y*w*3
        if colour==2: rgb[out:out+w*3]=row
        elif colour==6:
            for c in range(3): rgb[out+c:out+w*3:3]=row[c::4]
        elif colour in (0,4):
            for c in range(3): rgb[out+c:out+w*3:3]=row[::channels]
        elif colour==3:
            if not palette or len(palette)%3: raise ValueError('Invalid PNG palette.')
            for x,index in enumerate(row):
                if index*3+3>len(palette): raise ValueError('Invalid palette index.')
                rgb[out+x*3:out+x*3+3]=palette[index*3:index*3+3]
        prev=row
    return Frame(w,h,bytes(rgb))


def load_png(path, stop=None):
    """Use Pillow if already installed; otherwise use our PNG decoder."""
    check_stop(stop)
    try: from PIL import Image
    except ImportError: return _read_png(path,stop)
    if Path(path).stat().st_size>MAX_PNG: raise ValueError('Image exceeds 100 MB.')
    with Image.open(path,formats=['PNG']) as img:
        _size(*img.size); data=img.convert('RGB').tobytes(); w,h=img.size
    check_stop(stop)
    return Frame(w,h,data)


def capture(stop=None, timeout=8):
    """One full-desktop screenshot. Private temporary file; no continuous capture."""
    check_stop(stop)
    executable=shutil.which('spectacle')
    if not executable: raise RuntimeError('KDE Spectacle not found. Vision needs a supported capture backend.')
    deadline=time.monotonic()+timeout
    with tempfile.TemporaryDirectory(prefix='deckmacro-vision-') as tmp:
        path=Path(tmp)/'screen.png'
        # Never send a signal to a process group or a pre-existing Spectacle process.
        with subprocess.Popen([executable,'-b','-n','-f','-o',str(path)],stdout=subprocess.DEVNULL,stderr=subprocess.PIPE) as child:
            try:
                while True:
                    check_stop(stop)
                    remaining=deadline-time.monotonic()
                    if remaining<=0: raise TimeoutError('Screenshot capture timed out.')
                    try: _,err=child.communicate(timeout=min(.1,remaining)); break
                    except subprocess.TimeoutExpired: pass
                if child.returncode!=0: raise RuntimeError('Spectacle capture failed: '+err.decode(errors='replace')[-500:])
                # Some releases delegate to an already-running instance.
                while not path.exists():
                    check_stop(stop)
                    if time.monotonic()>=deadline: raise RuntimeError('Spectacle did not create a screenshot. Close Spectacle and try again.')
                    if stop is not None: stop.wait(.05)
                    else: time.sleep(.05)
                return load_png(path,stop)
            finally:
                if child.poll() is None:
                    child.terminate()
                    try: child.communicate(timeout=.5)
                    except subprocess.TimeoutExpired:
                        child.kill(); child.communicate()



class StreamFrame:
    """RGBx capture adapter. Pixel reads do not convert the full screen."""
    def __init__(self, raw, stop=None):
        self.raw = raw
        self.width, self.height = raw.width, raw.height
        self.stop = stop
        self._rgb = None
        _size(self.width, self.height)
        if raw.stride < self.width * 4 or raw.offset < 0 or raw.offset + (self.height-1)*raw.stride + self.width*4 > len(raw.data):
            raise ValueError('Invalid capture frame layout.')

    def pixel(self, x, y):
        return self.raw.pixel(x, y)

    @property
    def rgb(self):
        if self._rgb is None:
            out = bytearray(self.width*self.height*3)
            for y in range(self.height):
                check_stop(self.stop)
                start = self.raw.offset + y*self.raw.stride
                row = self.raw.data[start:start+self.width*4]
                pos = y*self.width*3
                for c in range(3):
                    out[pos+c:pos+self.width*3:3] = row[c::4]
            self._rgb = bytes(out)
        return self._rgb


class _NativeVisionSession:
    """Native capture, used only inside the one-shot snapshot helper."""
    def __init__(self, stop, fps=10):
        from .capture import PortalCapture
        self.stop = stop
        self.backend = PortalCapture(fps=fps, stop=stop)

    def start(self):
        self.backend.start()

    def capture(self, stop=None, timeout=8):
        deadline = time.monotonic() + timeout
        while True:
            check_stop(self.stop)
            check_stop(stop)
            remaining = deadline-time.monotonic()
            if remaining <= 0:
                raise TimeoutError('No fresh screen frame arrived before timeout.')
            raw = self.backend.pull(min(.1, remaining))
            if raw is not None:
                return StreamFrame(raw, self.stop)

    def close(self):
        self.backend.close()

class VisionSession:
    """One isolated, user-authorised PipeWire stream per macro."""
    def __init__(self, stop, fps=10):
        from .stream import IsolatedCapture
        self.stop = stop
        self.backend = IsolatedCapture(fps, stop)

    def start(self):
        self.backend.start()

    def capture(self, stop=None, timeout=8):
        return StreamFrame(self.backend.capture(stop, timeout), self.stop)

    def close(self):
        self.backend.close()


def parse_colour(value):
    if not isinstance(value,str) or not re.fullmatch(r'#[0-9a-fA-F]{6}',value): raise ValueError('Use a colour such as #33CC66.')
    return tuple(int(value[i:i+2],16) for i in (1,3,5))


def pixel_matches(frame,x,y,colour,tolerance=0):
    return max(abs(a-b) for a,b in zip(frame.pixel(x,y),colour))<=tolerance


def find_image(frame, template, stop=None, deadline=None):
    """Exact RGB search, top-left first. Returns (x,y) or None; no resize/alpha mask."""
    w,h=template.width,template.height; sw,sh=frame.width,frame.height
    if w>sw or h>sh: return None
    stride=sw*3; width=w*3; rows=[template.rgb[i*width:(i+1)*width] for i in range(h)]
    data=frame.rgb
    def check():
        check_stop(stop)
        if deadline is not None and time.monotonic()>=deadline: raise TimeoutError('Image search timed out.')
    for y in range(sh-h+1):
        check(); begin=y*stride; end=begin+stride; offset=begin
        while True:
            check()
            hit=data.find(rows[0],offset,end)
            if hit<0: break
            offset=hit+1
            if (hit-begin)%3: continue
            if all(data[hit+j*stride:hit+j*stride+width]==rows[j] for j in range(1,h)):
                return ((hit-begin)//3,y)
    return None


def wait_for(ctx, timeout, interval, predicate, capture_fn=None):
    """Capture only while running this action. Timeout aborts macro, not silently continues."""
    if capture_fn is None:
        session = getattr(ctx, "vision_session", None)
        capture_fn = session.capture if session is not None else capture
    deadline=time.monotonic()+timeout
    while not ctx.cancelled:
        remaining=deadline-time.monotonic()
        if remaining<=0: raise TimeoutError('Vision condition not met before timeout. Macro stopped.')
        try:
            frame=capture_fn(ctx.stop,min(8,remaining))
            if time.monotonic()>=deadline: raise TimeoutError('Vision condition timed out. Macro stopped.')
            result=predicate(frame,deadline)
            if result and time.monotonic()<deadline: return result
        except InterruptedError:
            if ctx.cancelled: return None
            raise
        if ctx.wait(min(interval,max(0,deadline-time.monotonic()))): return None
    return None


def main():
    parser=argparse.ArgumentParser(description='DeckMacro Vision capture probe; does not move or click the mouse.')
    parser.add_argument('--pixel',nargs=2,type=int,metavar=('X','Y'))
    parser.add_argument('--image',type=Path,help='Optional PNG template to locate.')
    args=parser.parse_args(); stop=threading.Event()
    try:
        print('Vision capture probe. Switch to a non-sensitive window. Capturing in 3 seconds...',flush=True)
        time.sleep(3); started=time.monotonic(); frame=capture(stop)
        print(f'Capture OK: {frame.width} x {frame.height} screenshot pixels in {time.monotonic()-started:.2f}s')
        x,y=args.pixel or (frame.width//2,frame.height//2)
        print(f'Pixel ({x}, {y}): #%02X%02X%02X'%frame.pixel(x,y))
        template=load_png(args.image,stop) if args.image else frame.crop(x,y,1,1)
        hit=find_image(frame,template,stop,deadline=time.monotonic()+8)
        print('Image search:', hit if hit is not None else 'not found')
        print('No screenshot retained. No input sent.')
        return 0
    except KeyboardInterrupt: print('Cancelled.'); return 130
    except Exception as exc: print(f'Vision probe failed: {exc}'); return 1


if __name__=='__main__': raise SystemExit(main())
