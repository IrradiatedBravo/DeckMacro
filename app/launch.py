#!/usr/bin/env python3
"""Launch either DeckMacro frontend using the same Python interpreter and source tree."""
import argparse
import os
from pathlib import Path
import sys
from check_dependencies import base_checks, module_check

ROOT=Path(__file__).resolve().parent
BUILDS={'deckmacro':'deckmacro.py','studio':'deckmacro_studio.py'}


def launch_errors(build):
    checks=base_checks()
    if build=='deckmacro':checks.append(module_check('Live','Python evdev','evdev'))
    errors=[f'{item.name}: {item.detail}' for item in checks if not item.ok]
    if not (ROOT/BUILDS[build]).is_file():errors.append(f'Missing {BUILDS[build]}; extract the complete source tree.')
    if hasattr(os,'geteuid') and os.geteuid()==0:errors.append('Do not run DeckMacro as root. Use your regular desktop account.')
    return errors


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build',choices=tuple(BUILDS))
    args=parser.parse_args(argv)
    errors=launch_errors(args.build)
    if errors:
        message='DeckMacro cannot start:\n'+'\n'.join(errors)+'\n\nRun python3 check_dependencies.py and see REQUIREMENTS.md.'
        print(message,file=sys.stderr)
        try:
            import tkinter as tk
            from tkinter import messagebox
            root=tk.Tk();root.withdraw()
            try:messagebox.showerror('DeckMacro startup check',message,parent=root)
            finally:root.destroy()
        except Exception:pass
        return 1
    os.chdir(ROOT)
    # The IDE may run Preview without evdev. Live mode still enforces its normal
    # physical safety and device checks. No actual automation is started here.
    os.execv(sys.executable,[sys.executable,str(ROOT/BUILDS[args.build])])


if __name__=='__main__':
    sys.exit(main())
