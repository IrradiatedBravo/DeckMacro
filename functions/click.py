from deckmacro_core import E, BG, MOUSE_BUTTONS, AXES, BUTTON_NAMES, KEY_NAMES, MAX_EVENTS, key_name, number, integer, parse_keys
from deckmacro_api import ActionSpec
import tkinter as tk
from tkinter import ttk, simpledialog, messagebox
import math
import time
import copy


def validate(a):
    if a['button'] not in BUTTON_NAMES:
        raise ValueError('Invalid mouse button.')


def describe(a):
    return 'Mouse click', a['button'].title() + ' click'


def prompt(root, old=None):
    p=root
    s = simpledialog.askstring('Mouse click','LEFT, RIGHT or MIDDLE:',initialvalue=old['button'] if old else 'LEFT',parent=p)
    if s is None: return None
    s=s.strip().upper()
    if s not in BUTTON_NAMES: raise ValueError('Enter LEFT, RIGHT or MIDDLE.')
    return {'type':'click','button':s}


def execute(ctx, a):
    ctx.hold([BUTTON_NAMES[a['button']]], .1)


ACTIONS = (ActionSpec(('click',), '+ Click', 30, prompt, validate, describe, execute),)
