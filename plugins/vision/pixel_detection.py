"""Optional action: wait for a screen pixel to reach a target colour."""
from deckmacro_api import ActionSpec
from deckmacro_core import integer, number
from .detection import parse_colour, pixel_matches, wait_for
from ._ui import prompt_fields
from .tools import pick_screen
API_VERSION=1


def validate(a):
    integer(a['x'],0,32767); integer(a['y'],0,32767)
    parse_colour(a['colour']); integer(a['tolerance'],0,255)
    number(a['timeout'],1,300); number(a['interval'],0.1,30)


def describe(a):
    return 'Wait for pixel',f"({a['x']}, {a['y']}) {a['colour']} ±{a['tolerance']} • timeout {a['timeout']:g}s"


def prompt(root,old=None):
    fields=[('x','Screenshot X',100,''),('y','Screenshot Y',100,''),('colour','Target RGB hex','#33CC66','colour'),('tolerance','Tolerance (0–255)',10,''),('timeout','Timeout (seconds)',30,''),('interval','Delay between checks (s)',0.2,'')]
    def build(v):
        return {'type':'vision.pixel_wait','x':int(v['x']),'y':int(v['y']),'colour':v['colour'].strip().upper(),'tolerance':int(v['tolerance']),'timeout':float(v['timeout']),'interval':float(v['interval'])}
    def pick(parent,v):
        value=pick_screen(parent,'pixel')
        if value is not None:
            for key,item in zip(('x','y','colour'),value): v[key].set(str(item))
    return prompt_fields(root,'Wait for pixel',old,fields,build,validate,'Uses screenshot pixels, not necessarily logical cursor coordinates. Continue when the colour matches; otherwise stop on timeout.',tools=(('Pick from screen',pick),))


def execute(ctx,a):
    colour=parse_colour(a['colour'])
    wait_for(ctx,a['timeout'],a['interval'],lambda frame,deadline:pixel_matches(frame,a['x'],a['y'],colour,a['tolerance']))

ACTIONS=(ActionSpec(('vision.pixel_wait',),'+ Pixel wait',70,prompt,validate,describe,execute),)
