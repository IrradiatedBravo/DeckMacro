"""Shared constants, validation helpers and input-device settings."""
import glob
import json
import math
import os
from evdev import InputDevice, ecodes as E

BG, PANEL, FG, MUTED, BLUE = "#171b22", "#242b35", "#edf2f7", "#a6b4c5", "#3878ce"
MOUSE_BUTTONS = {E.BTN_LEFT, E.BTN_RIGHT, E.BTN_MIDDLE, E.BTN_SIDE, E.BTN_EXTRA, E.BTN_FORWARD, E.BTN_BACK, E.BTN_TASK}
AXES = {E.REL_X, E.REL_Y, E.REL_WHEEL, E.REL_HWHEEL}
BUTTON_NAMES = {'LEFT': E.BTN_LEFT, 'RIGHT': E.BTN_RIGHT, 'MIDDLE': E.BTN_MIDDLE}
MAX_EVENTS = 100000


class Cancelled(Exception):
    pass
KEY_NAMES = E.bytype[E.EV_KEY]


def key_name(code):
    name = KEY_NAMES.get(code, str(code))
    return (name[0] if isinstance(name, (list, tuple)) else name).replace('KEY_', '').replace('BTN_', '')


CONFIG = os.path.join(os.environ.get('XDG_CONFIG_HOME', os.path.expanduser('~/.config')), 'deckmacro', 'devices.json')


def scan_devices():
    """Only readable, compatible input interfaces; never record our own output."""
    aliases = {}
    for directory in ('/dev/input/by-id', '/dev/input/by-path'):
        for link in sorted(glob.glob(directory + '/*')):
            aliases.setdefault(os.path.realpath(link), []).append(link)
    result = []
    for path in sorted(glob.glob('/dev/input/event*')):
        try:
            dev = InputDevice(path)
            try:
                if dev.name.lower().startswith('deckmacro virtual'): continue
                caps = dev.capabilities()
                keys = set(caps.get(E.EV_KEY, [])); rel = set(caps.get(E.EV_REL, []))
                keyboard = {E.KEY_A,E.KEY_B,E.KEY_C,E.KEY_SPACE,E.KEY_F12}.issubset(keys)
                mouse = {E.REL_X,E.REL_Y}.issubset(rel) and E.BTN_LEFT in keys
                if not (keyboard or mouse): continue
                links = aliases.get(path, [])
                identity = {'name':dev.name, 'phys':dev.phys or '', 'uniq':dev.uniq or '',
                            'ids':[dev.info.bustype,dev.info.vendor,dev.info.product,dev.info.version]}
                result.append({'path':path,'name':dev.name,'identity':identity,'links':links,
                               'keyboard':keyboard,'mouse':mouse,'keys':len(keys)})
            finally: dev.close()
        except (OSError, ValueError): continue
    return result


def device_preference(d):
    return {'identity':d['identity'], 'links':d['links']}


def resolve_device(devices, role, preference):
    candidates = [d for d in devices if d[role]]
    if not preference:
        # Prefer regular physical USB/Bluetooth interfaces over virtual ones.
        if not candidates: return None
        return max(candidates, key=lambda d:(bool(d['links']),
            d['identity']['ids'][0] in (3,5),
            not d['name'].lower().endswith(' keyboard'), d['keys'],d['path']))['path']
    matching = [d for d in candidates if d['identity'] == preference.get('identity')]
    linked = [d for d in candidates if set(d['links']) & set(preference.get('links', []))
              and d['identity']['name'] == preference.get('identity',{}).get('name')
              and d['identity']['ids'] == preference.get('identity',{}).get('ids')]
    if len(linked)==1: return linked[0]['path']
    if len(matching)==1: return matching[0]['path']
    # A moved USB device may have a new physical path; allow only a unique match.
    identity=preference.get('identity',{})
    equivalent=[d for d in candidates if d['identity']['name']==identity.get('name')
                and d['identity']['ids']==identity.get('ids')
                and d['identity']['uniq']==identity.get('uniq')]
    return equivalent[0]['path'] if len(equivalent)==1 else None


def discover(settings=None):
    devices=scan_devices(); settings=settings or {}
    return tuple(resolve_device(devices, role, settings.get(role)) for role in ('keyboard','mouse'))


def load_settings():
    try:
        with open(CONFIG,encoding='utf-8') as f: settings=json.load(f)
        if not isinstance(settings,dict): return {}
        for role in ('keyboard','mouse'):
            item=settings.get(role)
            if item is not None and (not isinstance(item,dict) or not isinstance(item.get('identity'),dict)
                                     or not isinstance(item.get('links'),list)): return {}
        return settings
    except (OSError,ValueError): return {}


def save_settings(settings):
    os.makedirs(os.path.dirname(CONFIG),exist_ok=True)
    with open(CONFIG+'.tmp','w',encoding='utf-8') as f: json.dump(settings,f,indent=2)
    os.replace(CONFIG+'.tmp',CONFIG)


def number(value, lo=0, hi=86400):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not lo <= value <= hi:
        raise ValueError('Invalid numeric value in macro.')
    return value


def integer(value, lo, hi):
    if type(value) is not int or not lo <= value <= hi:
        raise ValueError('Invalid integer in macro.')
    return value


def parse_keys(s):
    aliases = {'CTRL':'LEFTCTRL','CONTROL':'LEFTCTRL','SHIFT':'LEFTSHIFT','ALT':'LEFTALT','SUPER':'LEFTMETA','ESCAPE':'ESC'}
    codes = []
    for part in s.upper().split('+'):
        part = part.strip().removeprefix('KEY_'); part = aliases.get(part,part)
        code = E.ecodes.get('KEY_'+part)
        if not isinstance(code,int) or code <= 0 or code in codes:
            raise ValueError(f'Invalid or repeated key: {part}')
        codes.append(code)
    if len(codes)>8: raise ValueError('Use up to eight keys.')
    return codes


