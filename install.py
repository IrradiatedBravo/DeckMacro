#!/usr/bin/env python3
"""Install per-user DeckMacro and DeckMacro Studio shortcuts; no sudo or package changes."""
import argparse
from datetime import datetime
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parent
ENTRIES=(('deckmacro.desktop','DeckMacro','deckmacro','input-keyboard'),
         ('deckmacro-studio.desktop','DeckMacro Studio','studio','text-x-python'))


def exec_arg(value):
    value=str(value)
    if any(c in value for c in '\n\r\x00'):
        raise ValueError('Paths with line breaks or NUL are not supported.')
    # Desktop-entry value decoding consumes one layer of backslash escaping;
    # Exec's quoted arguments consume another. Double the field-code percent.
    escaped=value.replace('\\','\\\\').replace('"','\\"').replace('$','\\$').replace('`','\\`')
    escaped=escaped.replace('\\','\\\\').replace('%','%%')
    return '"'+escaped+'"'


def desktop_entry(name,build,icon,root,python):
    return ('[Desktop Entry]\nType=Application\nName='+name+'\n'
            +'Comment=Linux desktop automation and scripting\n'
            +'Exec='+exec_arg(python)+' '+exec_arg(root/'launch.py')+' '+build+'\n'
            +'Icon='+icon+'\nTerminal=false\nCategories=Utility;Development;\n')


def desktop_dir(home):
    try:
        raw=subprocess.check_output(['xdg-user-dir','DESKTOP'],text=True,timeout=3).strip()
        path=Path(raw)
    except (OSError,subprocess.SubprocessError):path=home/'Desktop'
    if not path.is_absolute() or path.resolve()==home.resolve() or not path.is_dir():return None
    return path


def atomic_text(path,text,mode):
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix='.deckmacro-',dir=path.parent)
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as f:f.write(text)
        os.chmod(tmp,mode)
        os.replace(tmp,path)
    finally:Path(tmp).unlink(missing_ok=True)


def install_shortcuts(root,python,app_dir,desktop=None,backup_root=None):
    root=Path(root).resolve();app_dir=Path(app_dir)
    if not all((root/name).is_file() for name in ('launch.py','deckmacro.py','deckmacro_studio.py','check_dependencies.py','functions/hold.py','plugins/vision/actions.py')):
        raise RuntimeError('Incomplete DeckMacro source tree. Extract the entire release first.')
    backup_root=Path(backup_root) if backup_root is not None else app_dir.parent/'deckmacro'/'launcher-backups'
    changes=[]
    for filename,name,build,icon in ENTRIES:
        text=desktop_entry(name,build,icon,root,python)
        destinations=[(app_dir/filename,Path('applications')/filename,0o644)]
        if desktop is not None:destinations.append((Path(desktop)/(name+'.desktop'),Path('desktop')/(name+'.desktop'),0o755))
        for path,rel,mode in destinations:
            if path.is_symlink() or (path.exists() and not path.is_file()):
                raise RuntimeError(f'Refusing to replace a symlink or non-file: {path}')
            if path.exists() and path.read_text(encoding='utf-8')==text and (path.stat().st_mode&0o777)==mode:continue
            changes.append((path,rel,mode,text))
    backup=None
    if any(path.exists() for path,_,_,_ in changes):
        backup_root.mkdir(parents=True,exist_ok=True)
        backup=Path(tempfile.mkdtemp(prefix=datetime.now().strftime('%Y%m%d-%H%M%S-'),dir=backup_root))
        for path,rel,_,_ in changes:
            if path.exists():
                dest=backup/rel;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(path,dest)
    written=[]
    try:
        for path,rel,mode,text in changes:
            atomic_text(path,text,mode);written.append((path,rel))
    except Exception:
        for path,rel in reversed(written):
            prior=backup/rel if backup else None
            if prior and prior.is_file():atomic_text(path,prior.read_text(encoding='utf-8'),prior.stat().st_mode&0o777)
            else:path.unlink(missing_ok=True)
        raise
    return len(changes),backup


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--no-desktop',action='store_true',help='Create application menu entries only.')
    args=parser.parse_args(argv)
    if sys.platform!='linux' or sys.version_info[:2]<(3,12):parser.error('Use Linux and Python 3.12 or later.')
    if os.geteuid()==0:parser.error('Do not run this installation with sudo or as root.')
    home=Path.home();data=Path(os.environ.get('XDG_DATA_HOME',str(home/'.local/share')))
    if not data.is_absolute():parser.error('XDG_DATA_HOME must be absolute.')
    desktop=None if args.no_desktop else desktop_dir(home)
    try:
        count,backup=install_shortcuts(ROOT,sys.executable,data/'applications',desktop,data/'deckmacro'/'launcher-backups')
    except Exception as exc:
        print(f'Installation failed: {exc}',file=sys.stderr);return 1
    print(f'Updated {count} shortcut files. Both DeckMacro and DeckMacro Studio are in the application menu.')
    if desktop:print('Desktop shortcuts:',desktop)
    elif not args.no_desktop:print('No safe Desktop folder found; application menu entries were created instead.')
    if backup:print('Previous shortcut backup:',backup)
    print('Keep the source folder at:',ROOT)
    print('Check requirements with: python3 check_dependencies.py')
    print('No packages or permissions were changed. Existing macro saves and preferences were not modified.')
    return 0


if __name__=='__main__':
    sys.exit(main())
