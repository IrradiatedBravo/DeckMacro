"""On-demand screen preview, pixel/region picking and PNG creation.
No capture on import. Preview capture runs off the Tk thread; no input injection.
"""
import math
import subprocess
import sys
import queue
import struct
import signal
import threading
import time
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from pathlib import Path
import zlib
from .detection import Frame, MAX_PIXELS, check_stop


def crop_frame(frame, x, y, w, h):
    if not (w > 0 and h > 0 and x >= 0 and y >= 0 and x+w <= frame.width and y+h <= frame.height):
        raise ValueError('Region outside the selected monitor screenshot.')
    raw = getattr(frame, 'raw', None)
    if raw is None:
        return frame.crop(x,y,w,h)
    out = bytearray(w*h*3)
    for row in range(h):
        check_stop(getattr(frame, 'stop', None))
        i = raw.offset + (y+row)*raw.stride+x*4
        data = raw.data[i:i+w*4]
        for channel in range(3):
            out[row*w*3+channel:(row+1)*w*3:3] = data[channel::4]
    return Frame(w,h,bytes(out))


def encode_png(frame):
    def chunk(kind, data):
        return struct.pack('>I',len(data))+kind+data+struct.pack('>I',zlib.crc32(kind+data))
    stride = frame.width*3
    scan = b''.join(b'\0'+frame.rgb[y*stride:(y+1)*stride] for y in range(frame.height))
    return (b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',frame.width,frame.height,8,2,0,0,0))
            +chunk(b'IDAT',zlib.compress(scan,3))+chunk(b'IEND',b''))


def preview_ppm(frame, step):
    """Nearest-neighbour preview; coordinates map to original screenshot pixels."""
    w = (frame.width+step-1)//step; h = (frame.height+step-1)//step
    src = frame.rgb; stride = frame.width*3
    out = bytearray(w*h*3)
    for j,y in enumerate(range(0,frame.height,step)):
        row = src[y*stride:(y+1)*stride]
        for c in range(3):
            out[j*w*3+c:(j+1)*w*3:3] = row[c::step*3]
    return f'P6\n{w} {h}\n255\n'.encode()+bytes(out),w,h


def region_between(a,b):
    x,y = min(a[0],b[0]),min(a[1],b[1])
    return x,y,abs(a[0]-b[0])+1,abs(a[1]-b[1])+1


def decode_snapshot(data):
    if len(data) < 12:
        raise ValueError('Capture helper returned an incomplete frame.')
    magic,w,h = struct.unpack_from('>4sII', data)
    if magic != b'DMV1' or not (w > 0 and h > 0 and w*h <= MAX_PIXELS):
        raise ValueError('Invalid capture helper frame header.')
    if len(data) != 12 + w*h*3:
        raise ValueError('Invalid capture helper frame length.')
    return Frame(w,h,data[12:])


def _stop_child(child):
    # Signal ONLY the helper we spawned, never a process group or KDE.
    if child.poll() is None:
        child.terminate()
    try:
        child.communicate(timeout=2)
    except subprocess.TimeoutExpired:
        child.kill()
        child.communicate()


def snapshot_worker(out, stop):
    child = None; frame = None; error = None
    try:
        check_stop(stop)
        root = Path(__file__).resolve().parents[2]
        child = subprocess.Popen(
            [sys.executable, '-X', 'faulthandler', '-u', '-m', 'plugins.vision._snapshot_worker'],
            cwd=root, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            stdin=subprocess.DEVNULL, start_new_session=True)
        deadline = time.monotonic()+165
        while True:
            check_stop(stop)
            if time.monotonic() >= deadline:
                raise TimeoutError('Screen capture helper timed out.')
            try:
                data, logs = child.communicate(timeout=.15)
                break
            except subprocess.TimeoutExpired:
                continue
        check_stop(stop)
        if child.returncode != 0:
            detail = logs.decode(errors='replace')[-12000:].strip()
            # Full trace goes to Konsole; only the tail is shown in the picker.
            print(f'Vision capture helper exited ({child.returncode}):\n{detail}', file=sys.stderr, flush=True)
            if child.returncode < 0:
                try: reason = signal.Signals(-child.returncode).name
                except ValueError: reason = str(-child.returncode)
                raise RuntimeError(f'Capture helper crashed ({reason}). See Konsole for the trace.')
            raise RuntimeError(f'Capture helper exited ({child.returncode}). {detail[-450:]}')
        frame = decode_snapshot(data)
    except Exception as exc:
        error = str(exc) or type(exc).__name__
    finally:
        if child is not None and child.poll() is None:
            try: _stop_child(child)
            except Exception as exc:
                error = error or f'Capture helper cleanup failed: {exc}'
        out.put((frame,error))


def pick_screen(parent, mode):
    """Return (x,y,hex) for pixel, (x,y,w,h) for region, or Frame for image.
    Frozen preview deliberately ends the capture stream before selection.
    """
    if mode not in ('pixel','region','image'): raise ValueError('Unknown picker mode.')
    dlg = tk.Toplevel(parent); dlg.title({'pixel':'Pick screen pixel','region':'Select search region','image':'Capture reference image'}[mode]); dlg.transient(parent)
    previous = parent.grab_current(); dlg.grab_set()
    panel=ttk.Frame(dlg,padding=12); panel.pack(fill='both',expand=True)
    status=tk.StringVar(dlg,value='Choose a monitor, then switch to the desired screen. Capture occurs 3 seconds after approval.')
    ttk.Label(panel,textvariable=status,wraplength=750).pack(fill='x',pady=(0,8))
    controls=ttk.Frame(panel); controls.pack(fill='x')
    box=ttk.Frame(panel); box.pack(fill='both',expand=True,pady=8)
    canvas=tk.Canvas(box,bg='#151922',highlightthickness=0,width=min(920,max(360,dlg.winfo_screenwidth()-150)),height=min(520,max(240,dlg.winfo_screenheight()-250)))
    sy=ttk.Scrollbar(box,orient='vertical',command=canvas.yview); sx=ttk.Scrollbar(box,orient='horizontal',command=canvas.xview)
    canvas.configure(xscrollcommand=sx.set,yscrollcommand=sy.set); canvas.grid(row=0,column=0,sticky='nsew'); sy.grid(row=0,column=1,sticky='ns'); sx.grid(row=1,column=0,sticky='ew'); box.columnconfigure(0,weight=1); box.rowconfigure(0,weight=1)
    info=tk.StringVar(dlg,value='No screenshot yet.'); ttk.Label(panel,textvariable=info).pack(fill='x')
    frame=None; photo=None; step=1; first=None; selection=None; result=None; worker=None; stop=None; messages=None
    def draw(full=False):
        nonlocal photo,step,first,selection
        if frame is None: return
        step=1 if full else max(1,math.ceil(frame.width/max(1,canvas.winfo_width()-4)),math.ceil(frame.height/max(1,canvas.winfo_height()-4)))
        ppm,w,h=preview_ppm(frame,step); photo=tk.PhotoImage(master=dlg,data=ppm,format='PPM')
        canvas.delete('all'); canvas.create_image(0,0,image=photo,anchor='nw'); canvas.configure(scrollregion=(0,0,w,h)); canvas.xview_moveto(0); canvas.yview_moveto(0)
        first=selection=None; use.state(['disabled']); info.set('Click a pixel.' if mode=='pixel' else 'Drag a rectangle. Use 1:1 for precise boundaries.')
    def coords(e):
        x=int(canvas.canvasx(e.x))*step; y=int(canvas.canvasy(e.y))*step
        return max(0,min(frame.width-1,x)),max(0,min(frame.height-1,y))
    def motion(e):
        if frame is None: return
        x,y=coords(e); info.set(f'X {x}   Y {y}   #%02X%02X%02X'%frame.pixel(x,y))
    def down(e):
        nonlocal first,selection
        if frame is None: return
        x,y=canvas.canvasx(e.x),canvas.canvasy(e.y)
        if not (0 <= x < math.ceil(frame.width/step) and 0 <= y < math.ceil(frame.height/step)): return
        first=coords(e); selection=None; use.state(['disabled']); canvas.delete('selection')
    def drag(e):
        if first is None or frame is None or mode=='pixel': return
        x,y,w,h=region_between(first,coords(e)); canvas.delete('selection'); canvas.create_rectangle(x/step,y/step,(x+w)/step,(y+h)/step,outline='#38bdf8',width=2,tags='selection'); info.set(f'Region: {x}, {y} — {w} × {h}')
    def up(e):
        nonlocal selection,first
        if first is None or frame is None: return
        if mode=='pixel':
            x,y=coords(e); selection=(x,y,'#%02X%02X%02X'%frame.pixel(x,y)); canvas.delete('selection'); canvas.create_oval(x/step-4,y/step-4,x/step+4,y/step+4,outline='#38bdf8',width=2,tags='selection'); info.set(f'Selected: {x}, {y}  {selection[2]}')
        else:
            drag(e); selection=region_between(first,coords(e))
        first=None; use.state(['!disabled'])
    def accept():
        nonlocal result
        if selection is None: return
        result=crop_frame(frame,*selection) if mode=='image' else selection
        dlg.destroy()
    def poll():
        nonlocal frame,worker
        try: new,error=messages.get_nowait()
        except queue.Empty:
            dlg.after(80,poll); return
        worker=None; refresh.state(['!disabled'])
        if error:
            status.set('Capture failed: '+error+' — try Capture again.'); return
        try:
            frame=new; status.set(f'Snapshot: {frame.width} × {frame.height}. Capture stream closed.'); draw(); fit.state(['!disabled']); zoom.state(['!disabled']); dlg.lift()
        except Exception as exc:
            frame=None; canvas.delete('all'); status.set('Preview failed: '+str(exc)+' — try Capture again.'); use.state(['disabled']); fit.state(['disabled']); zoom.state(['disabled'])
    def capture_again():
        nonlocal worker,stop,messages,frame,selection,photo
        if worker is not None: return
        frame=selection=photo=None; canvas.delete('all'); use.state(['disabled']); fit.state(['disabled']); zoom.state(['disabled']); refresh.state(['disabled'])
        status.set('Choose a monitor in KDE. Switch to the desired window within 3 seconds of approval.'); stop=threading.Event(); messages=queue.Queue()
        worker=threading.Thread(target=snapshot_worker,args=(messages,stop),name='vision-preview',daemon=False); worker.start(); dlg.after(80,poll)
    def destroyed(e):
        if e.widget is dlg and stop is not None: stop.set()
    refresh=ttk.Button(controls,text='Capture / refresh',command=capture_again); refresh.pack(side='left')
    fit=ttk.Button(controls,text='Fit',command=lambda:draw(False),state='disabled'); fit.pack(side='left',padx=4)
    zoom=ttk.Button(controls,text='1:1 pixels',command=lambda:draw(True),state='disabled'); zoom.pack(side='left')
    use=ttk.Button(controls,text='Use selection',command=accept,state='disabled'); use.pack(side='right')
    ttk.Button(controls,text='Cancel',command=dlg.destroy).pack(side='right',padx=6)
    canvas.bind('<Motion>',motion); canvas.bind('<ButtonPress-1>',down); canvas.bind('<B1-Motion>',drag); canvas.bind('<ButtonRelease-1>',up)
    dlg.bind('<Escape>',lambda e:dlg.destroy()); dlg.bind('<Destroy>',destroyed,add='+')
    dlg.after(150,capture_again)
    try: dlg.wait_window()
    finally:
        if stop is not None: stop.set()
        photo=None; frame=None
        try:
            if previous is not None and previous.winfo_exists(): previous.grab_set()
        except tk.TclError: pass
    return result


def save_reference(parent, frame):
    folder=Path(__file__).resolve().parent/'references'; folder.mkdir(exist_ok=True)
    path=filedialog.asksaveasfilename(parent=parent,initialdir=folder,defaultextension='.png',filetypes=[('PNG image','*.png')])
    if not path: return None
    target=Path(path).expanduser()
    if target.suffix.lower()!='.png': raise ValueError('Reference image must be a PNG.')
    target.write_bytes(encode_png(frame))
    return str(target.resolve())
