from deckmacro_core import E, BG, MOUSE_BUTTONS, AXES, BUTTON_NAMES, KEY_NAMES, MAX_EVENTS, key_name, number, integer, parse_keys
from deckmacro_api import ActionSpec
import tkinter as tk
from tkinter import ttk, simpledialog, messagebox
import math
import time
import copy


def validate(a):
    number(a['seconds'], 0, 86400)


def describe(a):
    return 'Wait', f"{a['seconds']:g} s"


def prompt(root, old=None):
    p=root
    n=simpledialog.askfloat('Wait','Seconds:',initialvalue=old['seconds'] if old else 1,minvalue=0,maxvalue=86400,parent=p)
    return None if n is None else {'type':'delay','seconds':n}


def execute(ctx, a):
    ctx.wait(a['seconds'])


ACTIONS = (ActionSpec(('delay',), '+ Wait', 60, prompt, validate, describe, execute),)
