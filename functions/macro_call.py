"""Linked calls retain the name, not a copied sequence."""
from tkinter import ttk
import tkinter as tk
from deckmacro_api import ActionSpec
from deckmacro_library import MacroLibrary, CALL, validate_name

def validate(a):
    validate_name(a.get('name'))

def describe(a):
    return 'Run module', a['name']

def choose(root, title='Choose macro module', old=None):
    names = MacroLibrary().names()
    if not names:
        raise ValueError('No modules saved. Use Save module in the Studio first.')
    dialog = tk.Toplevel(root)
    dialog.title(title)
    dialog.transient(root)
    dialog.resizable(False, False)
    frame = ttk.Frame(dialog, padding=18)
    frame.pack(fill='both', expand=True)
    ttk.Label(frame, text='Saved macro module').pack(anchor='w')
    value = tk.StringVar(dialog, value=old if old in names else names[0])
    field = ttk.Combobox(frame, textvariable=value, values=names, state='readonly', width=38)
    field.pack(fill='x', pady=8)
    result = None
    def accept():
        nonlocal result
        result = value.get()
        dialog.destroy()
    ttk.Button(frame, text='Select', command=accept).pack(side='right')
    ttk.Button(frame, text='Cancel', command=dialog.destroy).pack(side='right', padx=6)
    dialog.bind('<Escape>', lambda e: dialog.destroy())
    dialog.bind('<Return>', lambda e: accept())
    dialog.grab_set()
    field.focus_set()
    dialog.wait_window()
    return result

def prompt(root, old=None):
    name = choose(root, old=(old or {}).get('name'))
    return {'type': CALL, 'name': name} if name is not None else None

def execute(ctx, a):
    ctx.run_module(a)

ACTIONS = (ActionSpec((CALL,), '+ Run module', 67, prompt, validate, describe, execute),)
