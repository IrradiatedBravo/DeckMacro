#!/usr/bin/env python3
"""Read-only DeckMacro environment report; never opens a capture or emits input."""
import argparse
import ctypes.util
import glob
import importlib
import os
import shutil
import sys
from dataclasses import dataclass

MIN_PYTHON=(3,12)


@dataclass(frozen=True)
class Check:
    group: str
    name: str
    ok: bool
    detail: str


def module_check(group,name,module):
    try:
        importlib.import_module(module)
    except Exception as exc:
        return Check(group,name,False,f'{module}: {exc}')
    return Check(group,name,True,f'{module} import works')


def base_checks(*,require_display=True):
    results=[Check('Core','Linux',sys.platform.startswith('linux'),sys.platform),
             Check('Core','Python 3.12+',sys.version_info[:2]>=MIN_PYTHON,sys.version.split()[0]),
             module_check('Core','Tkinter / Tcl-Tk','tkinter')]
    if require_display:
        display=bool(os.environ.get('DISPLAY') or os.environ.get('WAYLAND_DISPLAY'))
        results.append(Check('Core','Desktop session',display,
                             'Display environment detected (not a GUI test)' if display else 'Open a terminal in Desktop Mode'))
    return results


def live_checks():
    ev=module_check('Live','Python evdev','evdev')
    results=[ev]
    can_use_uinput=os.path.exists('/dev/uinput') and os.access('/dev/uinput',os.R_OK|os.W_OK)
    results.append(Check('Live','/dev/uinput',can_use_uinput,
                         'Readable and writable by this user' if can_use_uinput else 'Missing or not readable/writable; ask your system administrator about scoped access'))
    paths=glob.glob('/dev/input/event*')
    readable=[path for path in paths if os.access(path,os.R_OK)]
    results.append(Check('Live','Physical input access',bool(readable),f'{len(readable)} of {len(paths)} event interfaces readable; global Stop requires a compatible keyboard'))
    if ev.ok:
        try:
            from deckmacro_core import scan_devices
            devices=scan_devices()  # capabilities only; no event recording
            keyboards=sum(bool(d['keyboard']) for d in devices)
            mice=sum(bool(d['mouse']) for d in devices)
            results.append(Check('Live','Physical F12-capable keyboard',bool(keyboards),f'{keyboards} compatible keyboard interfaces'))
            results.append(Check('Recording','Physical mouse',bool(mice),f'{mice} compatible mouse interfaces; required for mouse recording'))
        except Exception as exc:
            results.append(Check('Live','Physical input discovery',False,str(exc)))
    return results


def optional_checks():
    wayland=os.environ.get('XDG_SESSION_TYPE','').lower()=='wayland' or bool(os.environ.get('WAYLAND_DISPLAY'))
    absolute=[]
    if wayland:
        kde=shutil.which('kscreen-doctor')
        dbus_lib=ctypes.util.find_library('dbus-1')
        absolute.extend([Check('Absolute pointer','KDE kscreen-doctor',bool(kde),'Found' if kde else 'Required by this Wayland pointer backend'),
                         Check('Absolute pointer','libdbus-1',bool(dbus_lib),'Found' if dbus_lib else 'Needed to query the KDE cursor for smooth moves')])
    elif os.environ.get('DISPLAY'):
        x11=ctypes.util.find_library('X11')
        absolute.append(Check('Absolute pointer','libX11',bool(x11),'Found' if x11 else 'Required by the X11 pointer backend'))
    else:
        absolute.append(Check('Absolute pointer','Desktop backend',False,'No desktop session detected'))
    vision=[module_check('Vision','D-Bus Python bindings','dbus'),
            module_check('Vision','D-Bus GLib integration','dbus.mainloop.glib'),
            module_check('Vision','PyGObject','gi')]
    if vision[-1].ok:
        try:
            import gi
            gi.require_version('Gst','1.0')
            gi.require_version('GstVideo','1.0')
            from gi.repository import Gst, GstVideo, GLib
            Gst.init(None)
            vision.append(Check('Vision','GStreamer 1.0 typelibs',True,'Gst, GstVideo and GLib import'))
            for element in ('pipewiresrc','queue','videorate','videoconvert','appsink'):
                present=Gst.ElementFactory.find(element) is not None
                vision.append(Check('Vision',f'GStreamer {element}',present,'Found' if present else 'Missing GStreamer plugin'))
        except Exception as exc:
            vision.append(Check('Vision','GStreamer 1.0 typelibs',False,str(exc)))
    session=os.environ.get('DBUS_SESSION_BUS_ADDRESS')
    vision.append(Check('Vision','Desktop D-Bus session',bool(session),'Address configured (portal not contacted)' if session else 'No session bus address in environment'))
    notify=bool(shutil.which('notify-send'))
    return absolute+vision+[Check('Optional','Desktop notifications',notify,'notify-send found' if notify else 'notify-send not found; notifications may be unavailable')]


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mode',choices=('preview','live','vision'),default='live',
                        help='Required checks for exit status. All groups are always reported; default: live.')
    args=parser.parse_args(argv)
    checks=base_checks()+live_checks()+optional_checks()
    required={'Core'}
    if args.mode in ('live','vision'):required.add('Live')
    if args.mode=='vision':required.add('Vision')
    print('DeckMacro dependency / permissions report')
    for check in checks:
        status='OK' if check.ok else ('MISSING' if check.group in required else 'OPTIONAL / MISSING')
        print(f'[{status:18}] {check.group}: {check.name} — {check.detail}')
    failed=[c for c in checks if not c.ok and c.group in required]
    print('\nThis report never creates virtual devices, records events or requests screen sharing.')
    print('Vision still needs a working PipeWire service and ScreenCast portal; a live test is required.')
    print('See REQUIREMENTS.md for packages, permissions and troubleshooting. Preview is NOT a sandbox.')
    print(f'\n{args.mode.upper()}: '+(f'{len(failed)} required checks failed.' if failed else 'Required preflight checks passed (not a live hardware test).'))
    return 1 if failed else 0


if __name__=='__main__':
    sys.exit(main())
