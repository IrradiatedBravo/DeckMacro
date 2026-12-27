"""Vision reactions and optional per-action conditions. No capture on import."""
import copy
import time
import tkinter as tk
from tkinter import ttk, messagebox
from pathlib import Path
from deckmacro_api import ActionSpec
from deckmacro_core import BUTTON_NAMES, parse_keys, key_name, integer, number, E, KEY_NAMES, MOUSE_BUTTONS
from . import pixel_detection, image_detection
from .detection import parse_colour, pixel_matches, find_image, load_png, check_stop
from .tools import pick_screen, crop_frame
from ._ui import prompt_fields

API_VERSION=1
MODES=('None','Keys','Click','Move to match','Move + click','Move + keys')
MOVES=MODES[3:]
KEYS=('Keys','Move + keys')
CLICKS=('Click','Move + click')


def validate_detector(d):
    if not isinstance(d,dict): raise ValueError('Configure a detection target.')
    if d.get('type')=='vision.pixel_wait':
        pixel_detection.validate(d)
        region=d.get('region')
        if region is not None:
            if not isinstance(region,list) or len(region)!=4: raise ValueError('Invalid colour search region.')
            for i,v in enumerate(region): integer(v,0 if i<2 else 1,32767)
    elif d.get('type')=='vision.image_wait': image_detection.validate(d)
    else: raise ValueError('Invalid detection target.')


def validate_branch(b, allow_move=True):
    if not isinstance(b,dict) or type(b.get('original')) is not bool or b.get('mode') not in MODES:
        raise ValueError('Invalid reaction branch.')
    mode=b['mode']
    if mode in MOVES and not allow_move: raise ValueError('Cannot move to a match in the Else branch.')
    if mode in KEYS:
        codes=b.get('codes')
        if not isinstance(codes,list) or not 1<=len(codes)<=8 or len(set(codes))!=len(codes): raise ValueError('Choose a key combination.')
        for c in codes:
            integer(c,1,E.KEY_MAX)
            if c not in KEY_NAMES or c in MOUSE_BUTTONS: raise ValueError('Invalid keyboard code.')
        number(b.get('duration'),.05,3600)
    if mode in CLICKS:
        if b.get('button') not in BUTTON_NAMES: raise ValueError('Invalid mouse button.')
        number(b.get('duration'),.05,3600)


def validate_condition(c):
    if not isinstance(c,dict): raise ValueError('Invalid Vision condition.')
    validate_detector(c.get('detector'))
    validate_branch(c.get('then')); validate_branch(c.get('else'),False)


def condition_keys(c):
    return [code for b in (c['then'],c['else']) if b['mode'] in KEYS for code in b['codes']]


def condition_absolute(c): return c['then']['mode'] in MOVES


def detector_summary(d):
    if d['type']=='vision.pixel_wait':
        return f"{d['colour']} ±{d['tolerance']} in region {d['region']}" if d.get('region') else f"{d['colour']} at ({d['x']}, {d['y']}) ±{d['tolerance']}"
    return Path(d['path']).name + (' (region)' if d.get('region') else '')


def branch_summary(b):
    text='Run original' if b['original'] else 'Skip original'
    mode=b['mode']
    if mode in KEYS: mode+=' '+ '+'.join(map(key_name,b['codes']))
    elif mode in CLICKS: mode+=' '+b['button']
    return text if b['mode']=='None' else text+' + '+mode


def condition_summary(c):
    return f"IF {detector_summary(c['detector'])}: {branch_summary(c['then'])}; ELSE: {branch_summary(c['else'])}"


def find_colour(frame, colour, tolerance, region, stop, deadline):
    # Restrict conversion/search to the configured area. Exact RGB uses native bytes.find;
    # tolerance uses channel slices, checking cancellation on every row.
    x,y,w,h=region
    sub=crop_frame(frame,x,y,w,h); data=sub.rgb; stride=w*3
    target=bytes(colour)
    if tolerance==0:
        for j in range(h):
            check_stop(stop)
            if time.monotonic()>=deadline: raise TimeoutError('Colour search timed out.')
            row=data[j*stride:(j+1)*stride]; i=row.find(target)
            while i>=0:
                if i%3==0: return x+i//3,y+j
                i=row.find(target,i+1)
    else:
        # Translate channel values to 0/1 using lookup tables, then intersect.
        tables=[bytes(int(abs(i-v)<=tolerance) for i in range(256)) for v in colour]
        for j in range(h):
            check_stop(stop)
            if time.monotonic()>=deadline: raise TimeoutError('Colour search timed out.')
            row=data[j*stride:(j+1)*stride]
            r,g,b=(row[i::3].translate(tables[i]) for i in range(3))
            for i,(rv,gv,bv) in enumerate(zip(r,g,b)):
                if rv and gv and bv: return x+i,y+j
    return None


def prepare_detector(d,stop):
    if d['type']=='vision.pixel_wait':
        colour=parse_colour(d['colour'])
        def match(frame,deadline):
            if d.get('region'):
                return find_colour(frame,colour,d['tolerance'],d['region'],stop,deadline)
            return (d['x'],d['y']) if pixel_matches(frame,d['x'],d['y'],colour,d['tolerance']) else None
        return match
    template=load_png(d['path'],stop)
    def match(frame,deadline):
        region=d.get('region')
        if region:
            x,y,w,h=region
            if w<template.width or h<template.height: raise ValueError('Search region smaller than reference image.')
            hit=find_image(crop_frame(frame,x,y,w,h),template,stop,deadline)
        else:
            x=y=0; hit=find_image(frame,template,stop,deadline)
        return None if hit is None else (x+hit[0]+template.width//2,y+hit[1]+template.height//2)
    return match


def logical_point(hit, size, bounds):
    if bounds is None: raise RuntimeError('Monitor geometry unavailable; cannot safely move to a screenshot location.')
    ox,oy,lw,lh=bounds; w,h=size; x,y=hit
    if not (lw>0 and lh>0 and w>0 and h>0 and 0<=x<w and 0<=y<h): raise ValueError('Invalid monitor geometry or match location.')
    return ox+min(lw-1, int((x+.5)*lw/w)),oy+min(lh-1,int((y+.5)*lh/h))


def detect(ctx,d,repeat=False):
    session=getattr(ctx,'vision_session',None)
    if session is None: raise RuntimeError('Vision stream not started.')
    matcher=prepare_detector(d,ctx.stop)
    deadline=time.monotonic()+(d['timeout'] if repeat else 8)
    while not ctx.cancelled:
        remaining=deadline-time.monotonic()
        if remaining<=0: return None
        frame=session.capture(ctx.stop,min(8,remaining))
        hit=matcher(frame,deadline)
        if hit is not None:
            return hit,(frame.width,frame.height)
        if not repeat: return None
        if ctx.wait(min(d['interval'],max(0,deadline-time.monotonic()))): return None
    return None


def react(ctx,branch,match):
    if ctx.cancelled: return
    mode=branch['mode']
    if mode in MOVES:
        if match is None: raise RuntimeError('No detection location available.')
        hit,size=match
        point=logical_point(hit,size,ctx.vision_session.backend.monitor_bounds)
        ctx.absolute.move(*point)
        if ctx.wait(.12): return
    if mode in KEYS: ctx.hold(branch['codes'],branch['duration'])
    elif mode in CLICKS: ctx.hold([BUTTON_NAMES[branch['button']]],branch['duration'])


def execute_condition(ctx,c,original):
    match=detect(ctx,c['detector'])
    if ctx.cancelled: return
    branch=c['then'] if match is not None else c['else']
    # React first, while the matched location is current; original action follows.
    react(ctx,branch,match)
    if branch['original'] and not ctx.cancelled: original()


def pixel_prompt(root,old=None,*,signal=False):
    old=dict(old or {}); keys=('rx','ry','rw','rh')
    if old.get('region'): old.update(zip(keys,old['region']))
    fields=[('x','Fixed pixel X',100,''),('y','Fixed pixel Y',100,''),('colour','Target RGB hex','#33CC66','colour'),('tolerance','Tolerance (0–255)',10,''),('timeout','Repeat timeout (s)',30,''),('interval','Repeat check interval (s)',.2,'')]+[(k,l,'','') for k,l in zip(keys,('Region X','Region Y','Region width','Region height'))]
    if signal: fields=[f for f in fields if f[0] not in ('timeout','interval')]
    def build(v):
        region=[v[k].strip() for k in keys]
        if any(region) and not all(region): raise ValueError('Complete all four region fields or leave all blank.')
        d={'type':'vision.pixel_wait','x':int(v['x']),'y':int(v['y']),'colour':v['colour'].strip().upper(),'tolerance':int(v['tolerance']),'timeout':float(v.get('timeout',30)),'interval':float(v.get('interval',.2))}
        if all(region): d['region']=[int(i) for i in region]
        return d
    def pixel(parent,v):
        hit=pick_screen(parent,'pixel')
        if hit is not None:
            for k,item in zip(('x','y','colour'),hit): v[k].set(str(item))
    def region(parent,v):
        hit=pick_screen(parent,'region')
        if hit is not None:
            for k,item in zip(keys,hit): v[k].set(str(item))
    def clear(parent,v):
        for k in keys: v[k].set('')
    return prompt_fields(root,'Pixel signal target' if signal else 'Pixel reaction target',old,fields,build,validate_detector,'Use a fixed pixel, or select a region to find the first matching colour from top-left to bottom-right.',tools=(('Pick colour',pixel),('Select region',region),('Clear region',clear)))


def configure(root,old=None,conditional=False,detector_type=None):
    draft=copy.deepcopy(old or {})
    dlg=tk.Toplevel(root); dlg.title('If / Else condition' if conditional else 'Vision reaction'); dlg.transient(root)
    panel=ttk.Frame(dlg,padding=16); panel.pack(fill='both',expand=True)
    ttk.Label(panel,text=dlg.title(),font=('DejaVu Sans',15,'bold')).pack(anchor='w')
    ttk.Label(panel,text=('Check once when this action is reached. React first, then optionally run the original action.' if conditional else 'Check once or repeat until found. On no match, continue without reacting.'),wraplength=460,justify='left').pack(anchor='w',pady=(6,10))
    detector=draft.get('detector'); kind=tk.StringVar(dlg,value='Image' if (detector or {}).get('type')=='vision.image_wait' or detector_type=='image' else 'Pixel')
    info=tk.StringVar(dlg,value=detector_summary(detector) if detector else 'No target configured')
    row=ttk.Frame(panel); row.pack(fill='x')
    ttk.Combobox(row,textvariable=kind,values=('Pixel','Image'),state='readonly',width=12).pack(side='left')
    def choose():
        nonlocal detector
        image=kind.get()=='Image'; target='vision.image_wait' if image else 'vision.pixel_wait'
        prev=detector if detector and detector['type']==target else None
        try:
            result=(image_detection.prompt if image else pixel_prompt)(dlg,prev)
            if result is not None: detector=result; info.set(detector_summary(result))
        except Exception as exc: messagebox.showerror('Target error',str(exc),parent=dlg)
        finally:
            if dlg.winfo_exists(): dlg.grab_set()
    ttk.Button(row,text='Configure target…',command=choose).pack(side='left',padx=8)
    ttk.Label(panel,textvariable=info,wraplength=460).pack(anchor='w',pady=(5,10))
    repeat=tk.BooleanVar(dlg,value=draft.get('repeat',False))
    if not conditional: ttk.Checkbutton(panel,text='Repeat until found (up to target timeout)',variable=repeat).pack(anchor='w')
    def branch_fields(label,oldb,allow_move):
        box=ttk.LabelFrame(panel,text=label,padding=8); box.pack(fill='x',pady=5)
        oldb=oldb or {}; mode=tk.StringVar(dlg,value=oldb.get('mode','None' if conditional else 'Move + click'))
        orig=tk.BooleanVar(dlg,value=oldb.get('original',label.startswith('IF')) if conditional else False)
        if conditional: ttk.Checkbutton(box,text='Run original action after reaction',variable=orig).grid(row=0,column=0,columnspan=2,sticky='w')
        ttk.Label(box,text='Reaction').grid(row=1,column=0,sticky='w'); ttk.Combobox(box,textvariable=mode,values=MODES if allow_move else MODES[:3],state='readonly',width=22).grid(row=1,column=1,sticky='ew')
        keys=tk.StringVar(dlg,value='+'.join(map(key_name,oldb.get('codes',[]))) or 'A'); button=tk.StringVar(dlg,value=oldb.get('button','LEFT')); duration=tk.StringVar(dlg,value=str(oldb.get('duration',.1)))
        ttk.Label(box,text='Key / combo').grid(row=2,column=0,sticky='w'); ent=ttk.Entry(box,textvariable=keys,width=24); ent.grid(row=2,column=1,sticky='ew')
        ttk.Label(box,text='Mouse button').grid(row=3,column=0,sticky='w'); combo=ttk.Combobox(box,textvariable=button,values=tuple(BUTTON_NAMES),state='readonly',width=22); combo.grid(row=3,column=1,sticky='ew')
        ttk.Label(box,text='Hold duration (s)').grid(row=4,column=0,sticky='w'); dur=ttk.Entry(box,textvariable=duration); dur.grid(row=4,column=1,sticky='ew')
        def state(*_):
            ent.configure(state='normal' if mode.get() in KEYS else 'disabled'); combo.configure(state='readonly' if mode.get() in CLICKS else 'disabled'); dur.configure(state='normal' if mode.get() in KEYS+CLICKS else 'disabled')
        mode.trace_add('write',state); state(); box.columnconfigure(1,weight=1)
        def read():
            b={'original':orig.get(),'mode':mode.get()}
            if mode.get() in KEYS: b.update(codes=parse_keys(keys.get()),duration=float(duration.get()))
            if mode.get() in CLICKS: b.update(button=button.get(),duration=float(duration.get()))
            validate_branch(b,allow_move); return b
        return read
    then=branch_fields('IF target found' if conditional else 'When found',draft.get('then'),True)
    otherwise=branch_fields('ELSE target absent',draft.get('else'),False) if conditional else None
    result=None
    def save():
        nonlocal result
        try:
            if detector is None or (detector['type']=='vision.image_wait')!=(kind.get()=='Image'): raise ValueError('Configure the selected detection target first.')
            validate_detector(detector)
            c={'detector':detector,'then':then(),'else':otherwise() if conditional else {'original':False,'mode':'None'}}
            validate_condition(c)
            if not conditional:
                if c['then']['mode']=='None': raise ValueError('Choose a reaction.')
                c['repeat']=repeat.get()
            result=c; dlg.destroy()
        except (ValueError,TypeError) as exc: messagebox.showerror('Invalid reaction',str(exc),parent=dlg)
    row=ttk.Frame(panel); row.pack(fill='x',pady=(8,0))
    ttk.Button(row,text='Save',command=save,style='Accent.TButton').pack(side='right'); ttk.Button(row,text='Cancel',command=dlg.destroy).pack(side='right',padx=5)
    dlg.bind('<Escape>',lambda e:dlg.destroy()); dlg.grab_set(); dlg.wait_window(); return result


def prompt_reaction(root,old=None,kind='pixel'):
    c=configure(root,old,detector_type=kind)
    if c is not None: return {'type':'vision.image_react' if c['detector']['type']=='vision.image_wait' else 'vision.pixel_react',**c}


def validate_reaction(a):
    validate_condition(a)
    if type(a.get('repeat')) is not bool or a['then']['original'] or a['else']!={'original':False,'mode':'None'} or a['then']['mode']=='None': raise ValueError('Invalid standalone reaction.')
    if a['type']!=a['detector']['type'].replace('_wait','_react'): raise ValueError('Reaction target type mismatch.')


def describe_reaction(a):
    b=a['then']; desc=branch_summary(b).removeprefix('Skip original + ')
    return ('Image react' if a['type']=='vision.image_react' else 'Pixel react',f"{detector_summary(a['detector'])} → {desc} • {'repeat until found' if a['repeat'] else 'check once'}")


def execute_reaction(ctx,a):
    hit=detect(ctx,a['detector'],a['repeat'])
    if hit is not None and not ctx.cancelled: react(ctx,a['then'],hit)

ACTIONS=tuple(ActionSpec(('vision.'+kind+'_react',),'+ '+kind.title()+' react',order,
                         lambda root,old=None,k=kind:prompt_reaction(root,old,k),validate_reaction,describe_reaction,execute_reaction,
                         key_codes=condition_keys,needs_absolute=condition_absolute)
              for kind,order in [('pixel',90),('image',100)])
