"""Vision detectors produce a result; ordinary action modules consume it."""
from dataclasses import dataclass
import time
import tkinter as tk
from tkinter import ttk, messagebox
from deckmacro_api import ActionSpec, SIGNAL_START_MODES
from . import reactions, image_detection

SIGNALS = ('vision.pixel_signal', 'vision.image_signal')
MODES = {'New circuit / BUFFER': 'new', 'NOT (invert this detector)': 'not',
         'AND previous signal': 'and', 'OR previous signal': 'or',
         'XOR previous signal': 'xor', 'NAND previous signal': 'nand',
         'NOR previous signal': 'nor', 'XNOR previous signal': 'xnor'}


def gate_result(op, left, right):
    if op == 'and': return left and right
    if op == 'or': return left or right
    if op == 'xor': return left != right
    if op == 'nand': return not (left and right)
    if op == 'nor': return not (left or right)
    if op == 'xnor': return left == right
    raise ValueError('Invalid binary gate.')

@dataclass(frozen=True)
class Signal:
    match: object
    bounds: object
    truth: bool | None = None

    @property
    def found(self):
        return self.match is not None if self.truth is None else self.truth

    def position(self):
        if not self.found or self.match is None:
            raise ValueError('Circuit is true without a detected target position. Use fixed coordinates or a positive detection before moving to a match.')
        hit, size = self.match
        return reactions.logical_point(hit, size, self.bounds)


def validate(a):
    reactions.validate_detector(a.get('detector'))
    if a.get('type') not in SIGNALS or a['type'] != a['detector']['type'].replace('_wait','_signal'):
        raise ValueError('Signal detector type mismatch.')
    if a.get('combine','new') not in MODES.values():
        raise ValueError('Invalid signal logic.')
    if 'repeat' in a and type(a['repeat']) is not bool: raise ValueError('Invalid legacy signal mode.')


def prompt(root, old=None, kind='pixel'):
    dlg = tk.Toplevel(root)
    dlg.title(kind.title()+' signal'); dlg.transient(root); dlg.resizable(False,False)
    panel=ttk.Frame(dlg,padding=16); panel.pack(fill='both',expand=True)
    ttk.Label(panel,text=kind.title()+' signal',font=('DejaVu Sans',15,'bold')).pack(anchor='w')
    ttk.Label(panel,text='Detect a target and pass the result to the following linked actions. This function sends no mouse or keyboard inputs.',wraplength=430,justify='left').pack(anchor='w',pady=(6,12))
    target=(old or {}).get('detector')
    info=tk.StringVar(dlg,value=reactions.detector_summary(target) if target else 'No target selected')
    ttk.Label(panel,textvariable=info,wraplength=430).pack(anchor='w',pady=4)
    def choose():
        nonlocal target
        try:
            found=(image_detection.prompt if kind=='image' else reactions.pixel_prompt)(dlg,target,signal=True)
            if found is not None:
                target=found; info.set(reactions.detector_summary(target))
        except Exception as exc: messagebox.showerror('Detection target',str(exc),parent=dlg)
        finally:
            if dlg.winfo_exists(): dlg.grab_set()
    ttk.Button(panel,text='Configure target…',command=choose).pack(anchor='w',pady=4)
    modes=MODES
    combine=tk.StringVar(dlg,value=next(k for k,v in modes.items() if v==(old or {}).get('combine','new')))
    ttk.Label(panel,text='Signal logic').pack(anchor='w',pady=(8,2))
    ttk.Combobox(panel,textvariable=combine,values=tuple(modes),state='readonly').pack(fill='x')
    ttk.Label(panel,text='Checks one frame only. NOT starts a circuit and inverts this detector. Binary gates must immediately follow a signal; evaluation is left to right. IF uses the final true result, ELSE uses false. Capture errors stop playback.',wraplength=430,justify='left').pack(anchor='w',pady=8)
    result=None
    def save():
        nonlocal result
        try:
            a={'type':'vision.'+kind+'_signal','detector':target,'repeat':False,'combine':modes[combine.get()]}
            validate(a); result=a; dlg.destroy()
        except Exception as exc: messagebox.showerror('Invalid detector',str(exc),parent=dlg)
    row=ttk.Frame(panel); row.pack(fill='x',pady=(12,0))
    ttk.Button(row,text='Save',command=save,style='Accent.TButton').pack(side='right')
    ttk.Button(row,text='Cancel',command=dlg.destroy).pack(side='right',padx=5)
    dlg.bind('<Escape>',lambda e:dlg.destroy()); dlg.grab_set(); dlg.wait_window(); return result


def describe(a):
    label='Image signal' if a['type']=='vision.image_signal' else 'Pixel signal'
    op=a.get('combine','new')
    return ((op.upper()+' · ' if op!='new' else '')+label,
            reactions.detector_summary(a['detector'])+' • Check once → linked actions')


def execute(ctx,a):
    op=a.get('combine','new'); prev=getattr(ctx,'vision_signal',None)
    session=ctx.vision_session
    if op in SIGNAL_START_MODES:
        ctx.vision_logic_frame=session.capture(ctx.stop,8)
    elif prev is None or getattr(ctx,'vision_logic_frame',None) is None:
        raise ValueError('A binary logic gate needs an immediately preceding signal.')
    frame=ctx.vision_logic_frame
    matcher=reactions.prepare_detector(a['detector'],ctx.stop)
    hit=matcher(frame,time.monotonic()+8)
    if ctx.cancelled: return
    match=None if hit is None else (hit,(frame.width,frame.height))
    bounds=session.backend.monitor_bounds
    result=Signal(match,tuple(bounds) if bounds is not None else None)
    if op == 'not':
        result = Signal(None, result.bounds, not result.found)
    elif op != 'new':
        truth = gate_result(op, prev.found, result.found)
        # A true gate does not necessarily mean a physical target exists.
        # Keep the latest positive operand's location, only if the gate is true.
        if not truth:
            result = Signal(None, result.bounds, False)
        elif result.match is not None:
            result = Signal(result.match, result.bounds, True)
        elif prev.found and prev.match is not None:
            result = Signal(prev.match, prev.bounds, True)
        else:
            result = Signal(None, result.bounds, True)
    ctx.vision_signal=result

ACTIONS=tuple(ActionSpec(('vision.'+kind+'_signal',), '+ '+kind.title()+' signal',order,
    lambda root,old=None,k=kind:prompt(root,old,k),validate,describe,execute)
    for kind,order in [('pixel',90),('image',100)])
