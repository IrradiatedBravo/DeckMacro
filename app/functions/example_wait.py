"""Built-in millisecond wait. Retains the original example.wait_ms saved action ID."""
from tkinter import simpledialog
from deckmacro_api import ActionSpec
from deckmacro_core import number

API_VERSION = 1
ACTION_ID = 'example.wait_ms'


def prompt(root, old=None):
    milliseconds = simpledialog.askinteger(
        'Wait (milliseconds)', 'Milliseconds:',
        initialvalue=old['milliseconds'] if old else 500,
        minvalue=0, maxvalue=60000, parent=root)
    if milliseconds is None:
        return None
    return {'type': ACTION_ID, 'milliseconds': milliseconds}


def validate(action):
    number(action['milliseconds'], 0, 60000)


def describe(action):
    return 'Wait (ms)', f"{action['milliseconds']:g} ms"


def execute(ctx, action):
    ctx.wait(action['milliseconds'] / 1000)


ACTIONS = (ActionSpec((ACTION_ID,), '+ Wait (ms)', 61,
                      prompt, validate, describe, execute),)
