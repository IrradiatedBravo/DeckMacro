from deckmacro_core import E, BG, MOUSE_BUTTONS, AXES, BUTTON_NAMES, KEY_NAMES, MAX_EVENTS, key_name, number, integer, parse_keys
from deckmacro_api import ActionSpec
import tkinter as tk
from tkinter import ttk, simpledialog, messagebox
import math
import time
import copy


def validate(a):
    kind=a['type']
    if 'source' in a and (a['source']!='match' or kind!='position'): raise ValueError('Invalid movement coordinate source.')
    integer(a['x'], -100000, 100000)
    integer(a['y'], -100000, 100000)
    duration=number(a.get('duration',0 if kind=='position' else None),0,3600)
    if 0 < duration < .05: raise ValueError('Smooth movement requires at least 0.05 seconds.')


def describe(a):
    kind=a['type']
    duration=a.get('duration',0)
    timing=f'Smooth ({duration:g} s)' if duration else 'Instant'
    if a.get('source')=='match': return 'Mouse move', f'Detected target • offset X {a["x"]:+d}, Y {a["y"]:+d} • {timing}'
    coords=f"X {a['x']:+d}   Y {a['y']:+d}" if kind=='move' else f"X {a['x']}   Y {a['y']}"
    return 'Mouse move', f"{'Relative' if kind=='move' else 'Absolute'}  •  {coords}  •  {timing}"


def prompt(root, old=None):
    dialog=tk.Toplevel(root); dialog.title('Mouse movement'); dialog.transient(root)
    dialog.configure(bg=BG); dialog.resizable(False,False)
    frame=ttk.Frame(dialog,padding=20); frame.pack(fill='both',expand=True)
    ttk.Label(frame,text='Mouse movement',font=('DejaVu Sans',15,'bold')).pack(anchor='w',pady=(0,12))
    coordinate=tk.StringVar(value='Detected target' if old and old.get('source')=='match' else 'Absolute position' if old and old['type']=='position' else 'Relative movement')
    duration=old.get('duration',0) if old else 1
    motion=tk.StringVar(value='Smooth' if duration else 'Instant (displace)')
    ttk.Label(frame,text='Coordinate mode').pack(anchor='w')
    mode=ttk.Combobox(frame,textvariable=coordinate,values=('Relative movement','Absolute position','Detected target'),state='readonly',width=36)
    mode.pack(fill='x',pady=(3,6))
    hint=tk.StringVar()
    ttk.Label(frame,textvariable=hint,wraplength=390,justify='left').pack(anchor='w',pady=(0,10))
    fields=ttk.Frame(frame); fields.pack(fill='x')
    x=tk.StringVar(value=str(old['x'] if old else 200)); y=tk.StringVar(value=str(old['y'] if old else 100))
    xl=ttk.Label(fields); xl.grid(row=0,column=0,sticky='w'); yl=ttk.Label(fields); yl.grid(row=0,column=1,sticky='w',padx=(12,0))
    ttk.Entry(fields,textvariable=x,width=18).grid(row=1,column=0,sticky='ew',pady=(3,0))
    ttk.Entry(fields,textvariable=y,width=18).grid(row=1,column=1,sticky='ew',padx=(12,0),pady=(3,0))
    ttk.Label(frame,text='Movement style').pack(anchor='w',pady=(15,3))
    style=ttk.Combobox(frame,textvariable=motion,values=('Instant (displace)','Smooth'),state='readonly',width=36)
    style.pack(fill='x')
    ttk.Label(frame,text='Duration (seconds)').pack(anchor='w',pady=(12,3))
    seconds=tk.StringVar(value=str(duration or 1))
    entry=ttk.Entry(frame,textvariable=seconds); entry.pack(fill='x')
    def update(*args):
        target=coordinate.get()=='Detected target'
        absolute=coordinate.get()=='Absolute position'
        xl.configure(text='Desktop X' if absolute else 'Horizontal offset (X)')
        yl.configure(text='Desktop Y' if absolute else 'Vertical offset (Y)')
        hint.set('Move to the preceding detection match, plus X/Y offsets (use 0, 0 for exact target). Automatically linked to IF found.' if target else 'Go to a fixed desktop coordinate (logical pixels).' if absolute else 'Move from the current cursor location by these offsets.')
        entry.configure(state='normal' if motion.get()=='Smooth' else 'disabled')
    def coordinate_changed(*args):
        if coordinate.get()=='Detected target': x.set('0'); y.set('0')
        update()
    coordinate.trace_add('write',coordinate_changed); motion.trace_add('write',update); update()
    result=None
    def apply():
        nonlocal result
        try:
            action={'type':'position' if coordinate.get()!='Relative movement' else 'move',
                    'x':int(x.get()),'y':int(y.get()),
                    'duration':float(seconds.get()) if motion.get()=='Smooth' else 0}
            if coordinate.get()=='Detected target': action.update(source='match',signal_gate='found')
            validate(action)
            if motion.get()=='Smooth' and action['duration']<.05: raise ValueError('Enter a duration between 0.05 and 3600 seconds.')
        except (ValueError,TypeError) as exc:
            messagebox.showerror('Invalid movement',str(exc),parent=dialog); return
        result=action; dialog.destroy()
    buttons=ttk.Frame(frame); buttons.pack(fill='x',pady=(18,0))
    ttk.Button(buttons,text='Save action' if old else 'Add action',command=apply,style='Accent.TButton').pack(side='right')
    ttk.Button(buttons,text='Cancel',command=dialog.destroy).pack(side='right',padx=6)
    dialog.bind('<Escape>',lambda e: dialog.destroy()); dialog.bind('<Return>',lambda e: apply())
    dialog.grab_set(); mode.focus_set(); dialog.wait_window()
    return result



def execute(ctx, a):
    if a.get('source')=='match':
        if ctx.cancelled: return
        signal=getattr(ctx,'vision_signal',None)
        if signal is None: raise RuntimeError('No detection signal for target movement.')
        x,y=signal.position()
        a={**a,'x':x+a['x'],'y':y+a['y']}
    kind=a['type']
    duration=a.get('duration',0)
    if kind=='position':
        if not duration:
            ctx.absolute.move(a['x'],a['y'])
        else:
            ox,oy=ctx.absolute.position()
            steps=max(1,math.ceil(duration*50)); start=time.monotonic()
            for i in range(1,steps+1):
                if ctx.stop.wait(max(0,start+i*duration/steps-time.monotonic())): break
                ctx.absolute.move(round(ox+(a['x']-ox)*i/steps),round(oy+(a['y']-oy)*i/steps))
        if not ctx.stop.is_set(): ctx.stop.wait(.08)
    elif not duration:
        ctx.emit([[E.EV_REL,E.REL_X,a['x']],[E.EV_REL,E.REL_Y,a['y']]])
    else:
        steps=max(1,math.ceil(duration*50)); px=py=0; start=time.monotonic()
        for i in range(1,steps+1):
            if ctx.stop.wait(max(0,start+i*duration/steps-time.monotonic())): break
            x=round(a['x']*i/steps); y=round(a['y']*i/steps)
            ctx.emit([[E.EV_REL,E.REL_X,x-px],[E.EV_REL,E.REL_Y,y-py]]); px,py=x,y


ACTIONS = (ActionSpec(('move','position'), '+ Mouse move', 20, prompt, validate, describe, execute, needs_absolute=lambda a: a['type']=='position'),)
