from deckmacro_core import E, BG, MOUSE_BUTTONS, AXES, BUTTON_NAMES, KEY_NAMES, MAX_EVENTS, key_name, number, integer, parse_keys
from deckmacro_api import ActionSpec
import tkinter as tk
from tkinter import ttk, simpledialog, messagebox
import math
import time
import copy


def validate(a):
    number(a['duration'], .05, 86400)
    if a['target'] == 'keyboard':
        codes = a['codes']
        if not isinstance(codes, list) or not 1 <= len(codes) <= 8:
            raise ValueError('Hold requires one to eight keys.')
        for code in codes:
            integer(code, 1, E.KEY_MAX)
            if code not in KEY_NAMES or code in MOUSE_BUTTONS or not any(name.startswith('KEY_') for name in (KEY_NAMES[code] if isinstance(KEY_NAMES[code], (list, tuple)) else [KEY_NAMES[code]])):
                raise ValueError('Invalid keyboard hold code.')
        if len(set(codes)) != len(codes): raise ValueError('Repeated hold key.')
    elif a['target'] == 'mouse':
        if a['button'] not in BUTTON_NAMES: raise ValueError('Invalid mouse button.')
    else: raise ValueError('Invalid hold target.')


def describe(a):
    target = ' + '.join(map(key_name,a['codes'])) if a['target']=='keyboard' else a['button'].title()+' mouse button'
    return 'Hold', f"{target}  •  {a['duration']:g} s"


def prompt(root, old=None):
    dialog=tk.Toplevel(root); dialog.title('Hold input'); dialog.transient(root)
    dialog.configure(bg=BG); dialog.resizable(False,False)
    frame=ttk.Frame(dialog,padding=20); frame.pack(fill='both',expand=True)
    ttk.Label(frame,text='Hold input',font=('DejaVu Sans',15,'bold')).pack(anchor='w',pady=(0,12))
    target=tk.StringVar(value='Mouse button' if old and old['target']=='mouse' else 'Keyboard')
    keys=tk.StringVar(value='+'.join(map(key_name,old['codes'])) if old and old['target']=='keyboard' else 'W')
    button=tk.StringVar(value=old['button'] if old and old['target']=='mouse' else 'LEFT')
    seconds=tk.StringVar(value=str(old['duration'] if old else 1))
    ttk.Label(frame,text='Input type').pack(anchor='w')
    mode=ttk.Combobox(frame,textvariable=target,values=('Keyboard','Mouse button'),state='readonly',width=36)
    mode.pack(fill='x',pady=(3,10))
    ttk.Label(frame,text='Key or combination (W, SPACE, CTRL+A)').pack(anchor='w')
    key_entry=ttk.Entry(frame,textvariable=keys); key_entry.pack(fill='x',pady=(3,10))
    ttk.Label(frame,text='Mouse button').pack(anchor='w')
    mouse_entry=ttk.Combobox(frame,textvariable=button,values=tuple(BUTTON_NAMES),state='readonly')
    mouse_entry.pack(fill='x',pady=(3,10))
    ttk.Label(frame,text='Hold duration (seconds)').pack(anchor='w')
    ttk.Entry(frame,textvariable=seconds).pack(fill='x',pady=(3,8))
    ttk.Label(frame,text='Automatically releases the input when the duration ends or playback is stopped.',wraplength=360,justify='left').pack(anchor='w')
    def update(*args):
        keyboard=target.get()=='Keyboard'
        key_entry.configure(state='normal' if keyboard else 'disabled')
        mouse_entry.configure(state='disabled' if keyboard else 'readonly')
    target.trace_add('write',update); update()
    result=None
    def apply():
        nonlocal result
        try:
            action={'type':'hold','target':'keyboard' if target.get()=='Keyboard' else 'mouse','duration':float(seconds.get())}
            if action['target']=='keyboard': action['codes']=parse_keys(keys.get())
            else: action['button']=button.get()
            validate(action)
        except (ValueError,TypeError) as exc:
            messagebox.showerror('Invalid hold',str(exc),parent=dialog); return
        result=action; dialog.destroy()
    buttons=ttk.Frame(frame); buttons.pack(fill='x',pady=(18,0))
    ttk.Button(buttons,text='Save action' if old else 'Add action',command=apply,style='Accent.TButton').pack(side='right')
    ttk.Button(buttons,text='Cancel',command=dialog.destroy).pack(side='right',padx=6)
    dialog.bind('<Escape>',lambda e: dialog.destroy()); dialog.bind('<Return>',lambda e: apply())
    dialog.grab_set(); mode.focus_set(); dialog.wait_window()
    return result



def execute(ctx, a):
    codes = a['codes'] if a['target']=='keyboard' else [BUTTON_NAMES[a['button']]]
    ctx.hold(codes, a['duration'])


ACTIONS = (ActionSpec(('hold',), '+ Hold', 40, prompt, validate, describe, execute, key_codes=lambda a: a['codes'] if a['target']=='keyboard' else ()),)
