from deckmacro_core import E, BG, MOUSE_BUTTONS, AXES, BUTTON_NAMES, KEY_NAMES, MAX_EVENTS, key_name, number, integer, parse_keys
from deckmacro_api import ActionSpec
import tkinter as tk
from tkinter import ttk, simpledialog, messagebox
import math
import time
import copy


def validate(a):
    if a['type']=='key':
        integer(a['code'], 1, E.KEY_MAX)
        if a['code'] in MOUSE_BUTTONS or a['code'] not in KEY_NAMES:
            raise ValueError('Invalid keyboard code.')
    elif a['type']=='combo':
        if not isinstance(a['codes'], list) or not 1 <= len(a['codes']) <= 8:
            raise ValueError('Invalid key combination.')
        for code in a['codes']:
            integer(code, 1, E.KEY_MAX)
            if code not in KEY_NAMES or code in MOUSE_BUTTONS:
                raise ValueError('Invalid keyboard code.')


def describe(a):
    if a['type'] == 'key': return 'Keyboard', f"Press {key_name(a['code'])}"
    if a['type'] == 'combo': return 'Keyboard', ' + '.join(map(key_name, a['codes']))


def prompt(root, old=None):
    p = root
    previous = '' if not old else '+'.join(key_name(c) for c in old.get('codes',[old.get('code')]))
    s = simpledialog.askstring('Keyboard', 'Key or combination (A, ENTER, LEFTCTRL+C):', initialvalue=previous, parent=p)
    if not s: return None
    codes = parse_keys(s)
    return {'type':'key','code':codes[0],'name':'KEY_'+key_name(codes[0])} if len(codes)==1 else {'type':'combo','codes':codes}


def execute(ctx, a):
    codes = [a['code']] if a['type']=='key' else a['codes']
    ctx.hold(codes, .08)


ACTIONS = (ActionSpec(('key','combo'), '+ Key / combo', 10, prompt, validate, describe, execute, key_codes=lambda a: [a['code']] if a['type']=='key' else a['codes']),)
