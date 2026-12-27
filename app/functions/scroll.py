from deckmacro_core import E, BG, MOUSE_BUTTONS, AXES, BUTTON_NAMES, KEY_NAMES, MAX_EVENTS, key_name, number, integer, parse_keys
from deckmacro_api import ActionSpec
import tkinter as tk
from tkinter import ttk, simpledialog, messagebox
import math
import time
import copy


def validate(a):
    integer(a['amount'], -1000, 1000)


def describe(a):
    return 'Scroll', f"{a['amount']:+d} wheel steps"


def prompt(root, old=None):
    p=root
    n=simpledialog.askinteger('Scroll','Wheel steps (positive up, negative down):',initialvalue=old['amount'] if old else 3,minvalue=-1000,maxvalue=1000,parent=p)
    return None if n is None else {'type':'scroll','amount':n}


def execute(ctx, a):
    ctx.emit([[E.EV_REL,E.REL_WHEEL,a['amount']]])


ACTIONS = (ActionSpec(('scroll',), '+ Scroll', 50, prompt, validate, describe, execute),)
