from deckmacro_core import E, BG, MOUSE_BUTTONS, AXES, BUTTON_NAMES, KEY_NAMES, MAX_EVENTS, key_name, number, integer, parse_keys
from deckmacro_api import ActionSpec
import tkinter as tk
from tkinter import ttk, simpledialog, messagebox
import math
import time
import copy

def add_frame(actions, events, stamp, last_stamp, motion_start):
    delay = max(0.0, stamp - last_stamp)
    motion = all(t == E.EV_REL and c in (E.REL_X, E.REL_Y) for t,c,v in events)
    if motion and motion_start is not None and stamp - motion_start <= .25 and delay <= .08:
        actions[-1]['frames'].append({'dt': delay, 'events': events})
    else:
        actions.append({'type':'recorded', 'delay':delay, 'frames':[{'dt':0.0, 'events':events}]})
        motion_start = stamp if motion else None
    return stamp, motion_start


def validate(a):
    count=0
    dual=a.get('dual_mouse',False)
    if type(dual) is not bool: raise ValueError('Invalid recording mode.')
    number(a['delay'])
    if not isinstance(a['frames'], list) or not a['frames']:
        raise ValueError('Empty recording block.')
    for frame in a['frames']:
        number(frame['dt'])
        if 'position' in frame:
            if not dual: raise ValueError('Absolute coordinates require a dual-mode recording.')
            pos=frame['position']
            if not isinstance(pos,list) or len(pos)!=2: raise ValueError('Invalid cursor position.')
            for v in pos: integer(v,-100000,100000)
            count+=1
            if count>MAX_EVENTS: raise ValueError('Recording is too large.')
        if not isinstance(frame['events'], list) or not frame['events'] and 'position' not in frame:
            raise ValueError('Empty event frame.')
        for event in frame['events']:
            count += 1
            if count > MAX_EVENTS:
                raise ValueError('Recording is too large.')
            t, c, v = event
            if t == E.EV_KEY:
                integer(c, 1, E.KEY_MAX)
                integer(v, 0, 1)
                if c not in KEY_NAMES:
                    raise ValueError('Unknown key or button.')
            elif t == E.EV_REL and c in AXES:
                integer(v, -1000000, 1000000)
            else:
                raise ValueError('Unsupported recorded event.')

    return count


def describe(a):
    events = [ev for f in a['frames'] for ev in f['events']]
    details = []
    for t, c, v in events:
        if t == E.EV_KEY:
            details.append(f'{key_name(c)} {"down" if v else "up"}')
    for axis, label in [(E.REL_X, 'X'), (E.REL_Y, 'Y'), (E.REL_WHEEL, 'Wheel'), (E.REL_HWHEEL, 'H-wheel')]:
        vals = [v for t,c,v in events if t == E.EV_REL and c == axis]
        if vals: details.append(f'{label} {sum(vals):+d}')
    positions=[f['position'] for f in a['frames'] if 'position' in f]
    if positions:
        x,y=positions[-1]; details.append(f'Absolute ({x}, {y})')
    return ('Recorded (dual)' if a.get('dual_mouse') else 'Recorded'), f"Wait {a['delay']:.3f} s  •  " + ', '.join(details)


def prompt(root, old=None):
    p=root
    n=simpledialog.askfloat('Recorded action','Seconds to wait before this recorded block:',initialvalue=old['delay'],minvalue=0,maxvalue=86400,parent=p)
    if n is None: return None
    a=copy.deepcopy(old); a['delay']=n; return a


def execute(ctx, a):
    absolute=a.get('dual_mouse',False) and a.get('_play_absolute',True)
    deadline=time.monotonic()+a['delay']
    for f in a['frames']:
        deadline+=f['dt']
        if ctx.stop.wait(max(0,deadline-time.monotonic())): break
        events=f['events']
        if absolute:
            if 'position' in f:
                ctx.absolute.move(*f['position'])
                ctx._last_recorded_absolute=time.monotonic()
            events=[(t,c,v) for t,c,v in events if not (t==E.EV_REL and c in (E.REL_X,E.REL_Y))]
            # Let the compositor process absolute motion before a separate virtual mouse clicks/scrolls.
            if any((t==E.EV_KEY and c in MOUSE_BUTTONS) or t==E.EV_REL for t,c,v in events):
                if ctx.stop.wait(max(0,.015-(time.monotonic()-getattr(ctx,'_last_recorded_absolute',0)))): break
        if events: ctx.emit(events)


ACTIONS = (ActionSpec(('recorded',), None, 70, prompt, validate, describe, execute, key_codes=lambda a: (c for f in a['frames'] for t,c,v in f['events'] if t==E.EV_KEY and c not in MOUSE_BUTTONS), needs_absolute=lambda a: a.get('dual_mouse',False) and a.get('_play_absolute',True) and any('position' in f for f in a['frames'])),)
