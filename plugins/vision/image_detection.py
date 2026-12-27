"""Wait for an exact PNG template, optionally within a selected search region."""
from pathlib import Path
from deckmacro_api import ActionSpec
from deckmacro_core import number, integer
from .detection import load_png, find_image, wait_for
from ._ui import prompt_fields
from .tools import pick_screen, crop_frame, save_reference
API_VERSION=1


def validate(a):
    path=a['path']
    if not isinstance(path,str) or not path or '\x00' in path or not Path(path).is_absolute() or Path(path).suffix.lower()!='.png': raise ValueError('Choose an absolute path to a PNG image.')
    number(a['timeout'],1,300); number(a['interval'],0.1,30)
    region=a.get('region')
    if region is not None:
        if not isinstance(region,list) or len(region)!=4: raise ValueError('Region must contain X, Y, width and height.')
        for i,v in enumerate(region): integer(v,0 if i<2 else 1,32767)


def describe(a):
    region=a.get('region'); area=f' • region {region[0]},{region[1]} {region[2]}×{region[3]}' if region else ''
    return 'Wait for image',f"{Path(a['path']).name} • exact RGB{area} • timeout {a['timeout']:g}s"


def prompt(root,old=None,*,signal=False):
    keys=('rx','ry','rw','rh')
    old=dict(old or {})
    if old.get('region'): old.update(zip(keys,old['region']))
    fields=[('path','Reference PNG','', 'file'),('timeout','Timeout (seconds)',30,''),('interval','Delay between checks (s)',0.5,'')]+[(k,l,'','') for k,l in zip(keys,('Region X','Region Y','Region width','Region height'))]
    if signal: fields=[f for f in fields if f[0] not in ('timeout','interval')]
    def build(v):
        path=Path(v['path']).expanduser()
        if not path.is_file(): raise ValueError('Choose an existing PNG image.')
        a={'type':'vision.image_wait','path':str(path.resolve()),'timeout':float(v.get('timeout',30)),'interval':float(v.get('interval',.2))}
        values=[v[k].strip() for k in keys]
        if any(values):
            if not all(values): raise ValueError('Complete all four region fields or leave all blank.')
            a['region']=[int(value) for value in values]
        return a
    def select_region(parent,v):
        region=pick_screen(parent,'region')
        if region is not None:
            for key,value in zip(keys,region): v[key].set(str(value))
    def clear_region(parent,v):
        for key in keys: v[key].set('')
    def reference(parent,v):
        frame=pick_screen(parent,'image')
        if frame is not None:
            path=save_reference(parent,frame)
            if path: v['path'].set(path)
    return prompt_fields(root,'Image signal target' if signal else 'Wait for image',old or None,fields,build,validate,'Exact RGB match. Use a small opaque crop at the same display scale. Leave all region fields blank to search the full selected monitor.',tools=(('Capture image',reference),('Select region',select_region),('Clear region',clear_region)))


def execute(ctx,a):
    try: template=load_png(a['path'],ctx.stop)
    except InterruptedError:
        if ctx.cancelled: return
        raise
    def match(frame,deadline):
        region=a.get('region')
        if region is None: return find_image(frame,template,ctx.stop,deadline)
        x,y,w,h=region
        if w<template.width or h<template.height: raise ValueError('Search region smaller than reference image.')
        hit=find_image(crop_frame(frame,x,y,w,h),template,ctx.stop,deadline)
        return None if hit is None else (x+hit[0],y+hit[1])
    wait_for(ctx,a['timeout'],a['interval'],match)

ACTIONS=(ActionSpec(('vision.image_wait',),'+ Image wait',80,prompt,validate,describe,execute),)
