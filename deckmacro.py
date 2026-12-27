#!/usr/bin/env python3
import copy
import json
import os
import queue
import select
import threading
import time
import uuid
import tkinter as tk
from tkinter import ttk, messagebox, filedialog, simpledialog
from evdev import InputDevice, ecodes as E
from deckmacro_core import CONFIG, BG, PANEL, FG, MUTED, BLUE, MOUSE_BUTTONS, AXES, MAX_EVENTS, Cancelled, scan_devices, device_preference, resolve_device, discover, load_settings, save_settings
from deckmacro_api import SIGNAL_TYPES, Registry
from deckmacro_library import MacroLibrary, read_macro
from deckmacro_runtime import play_plan
from deckmacro_editor import build_workspace, render_sequence
from functions.recorded import add_frame
from deckmacro_cursor_recording import open_stream, build_dual_recording
from deckmacro_hotkeys import Listener, Feedback, KEYS, load as load_hotkeys, save as save_hotkeys, reserved_codes

PLAYBACK_SETTINGS = os.path.join(os.path.dirname(CONFIG), 'playback.json')


def load_loop_setting():
    try:
        with open(PLAYBACK_SETTINGS, encoding='utf-8') as f:
            data = json.load(f)
        return isinstance(data, dict) and data.get('loop') is True
    except (OSError, ValueError):
        return False


def save_loop_setting(enabled):
    os.makedirs(os.path.dirname(PLAYBACK_SETTINGS), exist_ok=True)
    temporary = PLAYBACK_SETTINGS + '.tmp'
    with open(temporary, 'w', encoding='utf-8') as f:
        json.dump({'loop': bool(enabled)}, f, indent=2)
    os.replace(temporary, PLAYBACK_SETTINGS)


def apply_dark_theme(root):
    """Keep normal, focused, hover, selected and disabled widgets readable."""
    field = '#303a48'
    disabled = '#202630'
    border = '#465466'
    hover = '#354354'
    selected = '#355477'
    style = ttk.Style(root)
    style.theme_use('clam')
    style.configure('.', background=BG, foreground=FG, font=('DejaVu Sans', 10),
                    bordercolor=border, lightcolor=border, darkcolor=border,
                    troughcolor=BG, selectbackground=selected, selectforeground=FG)
    style.configure('TFrame', background=BG)
    style.configure('TButton', background=PANEL, foreground=FG, padding=(10, 7), borderwidth=0)
    style.map('TButton', background=[('disabled', disabled), ('pressed', selected), ('active', hover)],
              foreground=[('disabled', MUTED), ('!disabled', FG)],
              lightcolor=[('pressed', border)], darkcolor=[('pressed', border)])
    style.configure('Palette.TButton', anchor='w', padding=(10, 8))
    style.configure('Accent.TButton', background=BLUE, foreground='white')
    style.map('Accent.TButton', background=[('disabled', disabled), ('pressed', '#285da4'), ('active', '#4b8be1')])
    for widget_style in ('TEntry', 'TCombobox'):
        style.configure(widget_style, fieldbackground=field, background=field,
                        foreground=FG, insertcolor=FG, bordercolor=border,
                        lightcolor=border, darkcolor=border, padding=6,
                        selectbackground=selected, selectforeground=FG)
        style.map(widget_style,
                  fieldbackground=[('disabled', disabled), ('readonly', field), ('!disabled', field)],
                  background=[('disabled', disabled), ('pressed', selected), ('active', hover), ('!disabled', field)],
                  foreground=[('disabled', MUTED), ('!disabled', FG)],
                  bordercolor=[('focus', BLUE), ('!focus', border)],
                  lightcolor=[('focus', BLUE), ('!focus', border)],
                  darkcolor=[('focus', BLUE), ('!focus', border)])
    style.configure('TCombobox', arrowcolor=FG)
    style.map('TCombobox', arrowcolor=[('disabled', MUTED), ('!disabled', FG)])
    style.configure('Treeview', background=PANEL, fieldbackground=PANEL, foreground=FG, rowheight=32, borderwidth=0)
    style.map('Treeview', background=[('selected', selected)], foreground=[('selected', 'white')])
    style.configure('Treeview.Heading', background=field, foreground=FG, padding=8,
                    bordercolor=border, lightcolor=field, darkcolor=field)
    style.map('Treeview.Heading', background=[('pressed', selected), ('active', hover), ('!disabled', field)],
              foreground=[('disabled', MUTED), ('!disabled', FG)],
              lightcolor=[('pressed', selected), ('active', hover), ('!disabled', field)],
              darkcolor=[('pressed', selected), ('active', hover), ('!disabled', field)])
    for scrollbar in ('Vertical.TScrollbar', 'Horizontal.TScrollbar'):
        style.configure(scrollbar, background=field, arrowcolor=FG, troughcolor=BG)
        style.map(scrollbar, background=[('pressed', selected), ('active', hover)],
                  arrowcolor=[('!disabled', FG)])
    # Tk's combobox pop-up and classic simpledialog inputs are not ttk widgets.
    # Set their options as well so their native light defaults cannot clash.
    for klass in ('Toplevel', 'Frame', 'Label', 'Labelframe'):
        root.option_add('*'+klass+'.background', BG)
    for klass in ('Label', 'Labelframe', 'Button', 'Entry', 'Listbox', 'Menu', 'Message'):
        root.option_add('*'+klass+'.foreground', FG)
    for klass in ('Entry', 'Listbox', 'Menu'):
        root.option_add('*'+klass+'.background', field)
    for klass in ('Entry', 'Listbox'):
        root.option_add('*'+klass+'.selectBackground', selected)
        root.option_add('*'+klass+'.selectForeground', FG)
    root.option_add('*Entry.insertBackground', FG)
    root.option_add('*Entry.disabledBackground', disabled)
    root.option_add('*Entry.disabledForeground', MUTED)
    root.option_add('*Entry.readonlyBackground', field)
    root.option_add('*Button.background', PANEL)
    root.option_add('*Button.activeBackground', hover)
    root.option_add('*Button.activeForeground', FG)
    root.option_add('*Menu.activeBackground', selected)
    root.option_add('*Menu.activeForeground', FG)
    for option, value in (('background', field), ('foreground', FG),
                          ('selectBackground', selected), ('selectForeground', FG)):
        root.option_add('*TCombobox*Listbox.'+option, value)


class DeckMacro:
    def __init__(self, root):
        self.root = root
        self.actions = []
        self.stop = threading.Event()
        self.messages = queue.Queue()
        self.mode = None
        self.worker = None
        self.closing = False
        self.shutdown = threading.Event()
        self.emergency = threading.Event()
        self.hotkey_available = False
        self.controls = []
        self.device_settings = load_settings()
        self.loop_enabled = load_loop_setting()
        self.device_revision = 0
        self.hotkey_settings = load_hotkeys()
        self.listener = Listener(self)
        self.feedback = Feedback()
        self.modal_depth = 0
        self.background_operation = False
        self.pending_hotkey_epoch = None
        self._activity_times = {}
        self._last_feedback = None
        root.title('DeckMacro')
        root.geometry('1000x620')
        root.minsize(760, 440)
        root.configure(bg=BG)
        apply_dark_theme(root)
        header = tk.Frame(root, bg=BG)
        header.pack(fill='x', padx=20, pady=(18, 8))
        tk.Label(header, text='DeckMacro', font=('DejaVu Sans', 23, 'bold'), bg=BG, fg=FG).pack(side='left')
        tk.Label(header, text='DESKTOP MODE  /  MACRO STUDIO', font=('DejaVu Sans', 9), bg=BG, fg=MUTED).pack(side='left', padx=16)
        self.registry = Registry.load()
        self.library = MacroLibrary()
        self.module_name = None
        tools = ttk.Frame(root); tools.pack(fill='x', padx=16, pady=(0, 10))
        for label, command in [('Edit', self.edit), ('Remove', self.remove), ('Move up', lambda: self.reorder(-1)), ('Move down', lambda: self.reorder(1)), ('Clear', self.clear)]:
            self.button(tools, label, command).configure(width=max(5, len(label)+1))
        self.settings_button = self.button(tools, 'Settings', self.choose_settings, side='right')
        self.update_loop_indicator()
        footer = ttk.Frame(root)
        self.button(footer, 'Open', self.load)
        self.button(footer, 'Save', self.save)
        self.button(footer, 'Open module', self.open_module)
        self.button(footer, 'Save module', self.save_module)
        self.button(footer, 'Record', self.record, side='right', style='Accent.TButton')
        self.stop_button = self.button(footer, 'Stop', self.stop_now, side='right', managed=False)
        self.stop_button.state(['disabled'])
        self.button(footer, 'Run macro', self.run, side='right', style='Accent.TButton')
        self.status = tk.StringVar(value=f'Ready • {len(self.registry.modules)} modules loaded • '+self.shortcut_summary())
        self.activity = tk.StringVar(value='Connecting to physical shortcut devices…')
        # Reserve bottom controls before the expanding editor so they remain
        # accessible even when the window is shorter than the action list.
        status_area = ttk.Frame(root)
        status_area.pack(side='bottom', fill='x', padx=16, pady=(0, 10))
        activity_label = tk.Label(status_area, textvariable=self.activity, bg=BG, fg=MUTED, anchor='w', justify='left')
        status_label = tk.Label(status_area, textvariable=self.status, bg=BG, fg=MUTED, anchor='w', justify='left')
        activity_label.pack(fill='x'); status_label.pack(fill='x')
        def wrap_status(event):
            width = max(100, event.width-4)
            activity_label.configure(wraplength=width); status_label.configure(wraplength=width)
        status_area.bind('<Configure>', wrap_status)
        footer.pack(side='bottom', fill='x', padx=16, pady=10)
        build_workspace(self)
        root.protocol('WM_DELETE_WINDOW', self.close)
        if self.registry.errors:
            details = "\n".join(self.registry.errors)
            root.after(100, lambda: messagebox.showwarning("Action modules skipped", details, parent=root))
        root.after(60, self.poll)
        threading.Thread(target=self.listener.watch, daemon=True).start()

    def button(self, parent, label, command, side='left', style='TButton', managed=True):
        b = ttk.Button(parent, text=label, command=lambda: self.ui_call(command), style=style)
        b.pack(side=side, padx=(0,5))
        if managed: self.controls.append(b)
        return b

    def ui_call(self, command):
        self.modal_depth+=1
        try: return command()
        finally: self.modal_depth-=1

    def shortcut_summary(self):
        p=self.hotkey_settings
        return f"{p['run']} runs • {p['stop']} stops • {p['record']} records • Ctrl+Shift+F11 exits."

    def announce(self,text,urgent=False):
        self.feedback.notify(text,self.hotkey_settings['notifications'],urgent)

    def update_loop_indicator(self):
        self.settings_button.configure(text='Settings  •  Loop ON' if self.loop_enabled else 'Settings')

    def choose_settings(self):
        if self.mode or self.closing: return
        dialog = tk.Toplevel(self.root)
        dialog.title('DeckMacro settings'); dialog.transient(self.root)
        dialog.configure(bg=BG); dialog.resizable(False, False)
        frame = ttk.Frame(dialog, padding=20); frame.pack(fill='both', expand=True)
        ttk.Label(frame, text='Settings', font=('DejaVu Sans', 16, 'bold')).pack(anchor='w')
        ttk.Label(frame, text='Manage playback and physical input preferences.', foreground=MUTED).pack(anchor='w', pady=(4, 14))
        ttk.Label(frame, text='PLAYBACK', font=('DejaVu Sans', 9, 'bold'), foreground=MUTED).pack(anchor='w')
        loop = tk.BooleanVar(master=dialog, value=self.loop_enabled)
        ttk.Checkbutton(frame, text='Loop macro from the beginning', variable=loop).pack(anchor='w', pady=(6, 2))
        ttk.Label(frame, text='Repeat the entire sequence until Stop is pressed.\nThe countdown happens only once. This applies to all macros.', foreground=MUTED, justify='left').pack(anchor='w', pady=(0, 12))
        ttk.Separator(frame).pack(fill='x', pady=8)
        ttk.Label(frame, text='INPUT & SHORTCUTS', font=('DejaVu Sans', 9, 'bold'), foreground=MUTED).pack(anchor='w', pady=(2, 6))
        def open_subsettings(command):
            try:
                dialog.grab_release()
                command()
            finally:
                if not self.shutdown.is_set() and dialog.winfo_exists():
                    dialog.grab_set()
                    dialog.lift()
        ttk.Button(frame, text='Input devices', command=lambda: open_subsettings(self.choose_devices), style='Palette.TButton').pack(fill='x', pady=3)
        ttk.Button(frame, text='Global hotkeys', command=lambda: open_subsettings(self.choose_hotkeys), style='Palette.TButton').pack(fill='x', pady=3)
        ttk.Label(frame, text='F12 always stops • Ctrl+Shift+F11 exits safely', foreground=MUTED).pack(anchor='w', pady=(12, 8))
        def apply():
            try:
                save_loop_setting(loop.get())
            except OSError as exc:
                messagebox.showerror('Settings error', str(exc), parent=dialog); return
            self.loop_enabled = loop.get()
            self.update_loop_indicator()
            self.status.set('Settings saved • Loop '+('ON' if self.loop_enabled else 'OFF'))
            dialog.destroy()
        buttons = ttk.Frame(frame); buttons.pack(fill='x', pady=(8, 0))
        ttk.Button(buttons, text='Save', command=apply, style='Accent.TButton').pack(side='right')
        ttk.Button(buttons, text='Cancel', command=dialog.destroy).pack(side='right', padx=6)
        dialog.bind('<Escape>', lambda event: dialog.destroy())
        dialog.grab_set(); dialog.wait_window()

    def choose_hotkeys(self):
        if self.mode: return
        dialog=tk.Toplevel(self.root); dialog.title('Global hotkeys'); dialog.transient(self.root)
        dialog.configure(bg=BG); dialog.resizable(False,False)
        f=ttk.Frame(dialog,padding=20); f.pack(fill='both',expand=True)
        ttk.Label(f,text='Global hotkeys',font=('DejaVu Sans',15,'bold')).grid(row=0,column=0,columnspan=2,sticky='w')
        ttk.Label(f,text='Use readable physical keyboards and mice, even outside DeckMacro.\nThe emergency shortcut always remains Ctrl+Shift+F11.',justify='left').grid(row=1,column=0,columnspan=2,sticky='w',pady=(5,12))
        draft=self.hotkey_settings.copy(); boxes={}
        for i,(key,label) in enumerate([('run','Run macro'),('stop','Stop'),('record','Record')],2):
            ttk.Label(f,text=label).grid(row=i,column=0,sticky='w',pady=4,padx=(0,18))
            b=ttk.Combobox(f,state='readonly',values=tuple(KEYS),width=25); b.set(draft[key]); b.grid(row=i,column=1,sticky='ew'); boxes[key]=b
        modes={'record_mode':{'Relative only':'relative','Absolute + relative':'dual'},'play_mode':{'Relative':'relative','Absolute':'absolute'}}
        for i,(key,label) in enumerate([('record_mode','Hotkey recording mode'),('play_mode','Hotkey playback mode')],5):
            ttk.Label(f,text=label).grid(row=i,column=0,sticky='w',pady=4)
            b=ttk.Combobox(f,state='readonly',values=tuple(modes[key]),width=25)
            b.set(next(k for k,v in modes[key].items() if v==draft[key])); b.grid(row=i,column=1,sticky='ew'); boxes[key]=b
        notify=tk.BooleanVar(value=draft['notifications'])
        ttk.Checkbutton(f,text='Desktop status notifications',variable=notify).grid(row=7,column=0,columnspan=2,sticky='w',pady=8)
        if not self.feedback.program:
            ttk.Label(f,text='notify-send not found. Only in-app status will be shown.',wraplength=430).grid(row=8,column=0,columnspan=2,sticky='w')
        ttk.Label(f,text='Shortcuts are not intercepted: the focused app also receives them.\nAssigned shortcut keys/buttons and F11/F12 are reserved during recording.\nUse shortcuts supported by your connected physical devices.\nF12 always stops; Ctrl+Shift+F11 exits.',justify='left',wraplength=450).grid(row=9,column=0,columnspan=2,sticky='w',pady=8)
        def apply():
            new={k:(modes[k][b.get()] if k in modes else b.get()) for k,b in boxes.items()}; new['notifications']=notify.get()
            try:
                self.hotkey_settings=save_hotkeys(new)
            except (ValueError,OSError) as e:
                messagebox.showerror('Hotkey settings',str(e),parent=dialog); return
            self.listener.epoch+=1
            self.status.set('Hotkeys saved • '+self.shortcut_summary())
            dialog.destroy()
        row=ttk.Frame(f); row.grid(row=10,column=0,columnspan=2,sticky='ew',pady=(8,0))
        ttk.Button(row,text='Save',command=apply,style='Accent.TButton').pack(side='right')
        ttk.Button(row,text='Cancel',command=dialog.destroy).pack(side='right',padx=5)
        dialog.grab_set(); dialog.wait_window()

    def update_activity(self):
        now=time.monotonic()
        def label(role,available):
            if not available: return role.title()+': unavailable'
            return role.title()+(': active' if now-self._activity_times.get(role,-1e9)<1 else ': ready')
        safe='Global stop ready' if self.listener.ready(self.hotkey_settings) else 'Global stop unavailable'
        value=label('keyboard',self.listener.keyboard)+'  •  '+label('mouse',self.listener.mouse)+'  •  '+safe
        value+=f'  •  {self.listener.device_count} interfaces'
        if self.listener.last_trigger: value+='  •  Last shortcut: '+self.listener.last_trigger
        if self.listener.error: value+='  •  '+self.listener.error
        if self.activity.get()!=value: self.activity.set(value)

    def choose_devices(self):
        if self.mode: return
        dialog=tk.Toplevel(self.root); dialog.title('Input devices'); dialog.transient(self.root)
        dialog.configure(bg=BG); dialog.resizable(False,False)
        frame=ttk.Frame(dialog,padding=18); frame.pack(fill='both',expand=True)
        ttk.Label(frame,text='Choose recording sources',font=('DejaVu Sans',14,'bold')).pack(anchor='w')
        ttk.Label(frame,text='Recording uses the selected keyboard and mouse. Global hotkeys use physical inputs.\nOnly readable keyboard and relative-mouse interfaces are listed.',justify='left').pack(anchor='w',pady=(4,12))
        combos={}; choices={}; draft=copy.deepcopy(self.device_settings)
        for role in ('keyboard','mouse'):
            ttk.Label(frame,text=role.title()).pack(anchor='w',pady=(8,3))
            combos[role]=ttk.Combobox(frame,state='readonly',width=65)
            combos[role].pack(fill='x')
        def refresh_devices():
            devices=scan_devices()
            for role in ('keyboard','mouse'):
                if role in choices and combos[role].get() in choices[role]:
                    draft[role]=choices[role][combos[role].get()]
                mapping={'Automatic (compatible device)':None}
                for d in devices:
                    if d[role]: mapping[f"{d['name']} — {os.path.basename(d['path'])}"]=device_preference(d)
                preferred=draft.get(role)
                path=resolve_device(devices,role,preferred) if preferred else None
                selected='Automatic (compatible device)'
                if preferred:
                    selected=next((label for label in mapping if path and label.endswith('— '+os.path.basename(path))),None)
                    if not selected:
                        selected='Unavailable — '+preferred.get('identity',{}).get('name','saved device')
                        mapping[selected]=preferred
                choices[role]=mapping; combos[role]['values']=list(mapping); combos[role].set(selected)
        refresh_devices()
        ttk.Label(frame,text='Unplugged devices stay selected until reconnected or changed.\nPlayback uses DeckMacro virtual devices, not the selected hardware.',justify='left').pack(anchor='w',pady=12)
        buttons=ttk.Frame(frame); buttons.pack(fill='x')
        ttk.Button(buttons,text='Refresh devices',command=refresh_devices).pack(side='left')
        def apply():
            settings={role:choices[role][combos[role].get()] for role in combos}
            try: save_settings(settings)
            except OSError as e: messagebox.showerror('Settings error',str(e),parent=dialog); return
            self.device_settings=settings; self.device_revision+=1
            self.status.set('Input devices saved • Global hotkeys are independent of recording devices.')
            dialog.destroy()
        ttk.Button(buttons,text='Save',command=apply,style='Accent.TButton').pack(side='right')
        ttk.Button(buttons,text='Cancel',command=dialog.destroy).pack(side='right',padx=5)
        dialog.grab_set(); dialog.wait_window()

    def refresh(self, selected=None):
        render_sequence(self, selected)

    def selection(self): return sorted(int(i) for i in self.tree.selection())

    def prompt(self, kind, old=None):
        if kind=='message':
            from functions.message import FIELDS, prompt
            for a in self.actions:
                if a['type'] in FIELDS: a.setdefault('action_id',uuid.uuid4().hex)
            action=prompt(self.root,old,actions=self.actions,registry=self.registry)
        else:
            action=self.registry.get(kind).prompt(self.root, old)
        if action is not None: self.registry.validate([action],sequence=False)
        return action

    def add(self, kind):
        if self.mode: return
        try:
            a=self.prompt(kind)
            if a is not None:
                selected=self.selection(); i=selected[-1]+1 if selected else len(self.actions)
                if i and a['type'] not in SIGNAL_TYPES and a['type'] not in ('vision.pixel_react','vision.image_react') and 'vision_condition' not in a and 'signal_gate' not in a:
                    prev=self.actions[i-1]
                    if prev['type'] in SIGNAL_TYPES or prev.get('signal_gate'):
                        a['signal_gate']=prev.get('signal_gate','found')
                self.registry.validate([a],sequence=False)
                self.actions.insert(i,a); self.refresh(i)
        except Exception as e: messagebox.showerror('Action error',str(e),parent=self.root)

    def edit(self):
        if self.mode: return
        selected=self.selection()
        if len(selected)!=1: return
        i=selected[0]
        try:
            old=self.actions[i]
            if 'vision.pixel_signal' in self.registry.actions and old['type'] not in SIGNAL_TYPES:
                choice=self.edit_choice(old)
                if choice is None: return
                if choice in ('found','missing','unlink'):
                    a=copy.deepcopy(old)
                    if choice=='unlink': a.pop('signal_gate',None)
                    else: a['signal_gate']=choice
                elif choice=='remove':
                    a=copy.deepcopy(old); a.pop('vision_condition',None)
                else:
                    a=self.prompt(old['type'],old)
                    if a is not None:
                        if 'vision_condition' in old: a['vision_condition']=copy.deepcopy(old['vision_condition'])
                        if 'signal_gate' in old and 'signal_gate' not in a: a['signal_gate']=old['signal_gate']
            else: a=self.prompt(old['type'],old)
            if a is not None:
                if "action_id" in old: a["action_id"]=old["action_id"]
                self.registry.validate([a],sequence=False); self.actions[i]=a; self.refresh(i)
        except Exception as e: messagebox.showerror('Action error',str(e),parent=self.root)

    def edit_choice(self, action):
        dlg=tk.Toplevel(self.root); dlg.title('Edit action'); dlg.transient(self.root); dlg.resizable(False,False)
        frame=ttk.Frame(dlg,padding=16); frame.pack(fill='both',expand=True)
        ttk.Label(frame,text=self.registry.get(action['type']).describe(action)[0],font=('DejaVu Sans',14,'bold')).pack(anchor='w',pady=(0,8))
        result=None
        def choose(value):
            nonlocal result
            result=value; dlg.destroy()
        ttk.Button(frame,text='Edit action settings',command=lambda:choose('edit')).pack(fill='x',pady=3)
        if 'vision_condition' not in action and action['type'] not in ('vision.pixel_react','vision.image_react'):
            ttk.Label(frame,text='Circuit: '+{'found':'IF true','missing':'ELSE false'}.get(action.get('signal_gate'),'Unlinked / always run')).pack(anchor='w',pady=4)
            ttk.Button(frame,text='Link to signal: IF true',command=lambda:choose('found')).pack(fill='x',pady=3)
            if action.get('source')!='match':
                ttk.Button(frame,text='Link to signal: ELSE false',command=lambda:choose('missing')).pack(fill='x',pady=3)
                ttk.Button(frame,text='Unlink (always run)',command=lambda:choose('unlink')).pack(fill='x',pady=3)
        if 'vision_condition' in action:
            ttk.Button(frame,text='Remove If / Else condition',command=lambda:choose('remove')).pack(fill='x',pady=3)
        ttk.Button(frame,text='Cancel',command=dlg.destroy).pack(fill='x',pady=3)
        dlg.bind('<Escape>',lambda e:dlg.destroy()); dlg.grab_set(); dlg.wait_window(); return result

    def remove(self):
        if self.mode: return
        selected=self.selection()
        for i in reversed(selected): self.actions.pop(i)
        if selected: self.refresh(min(selected[0],len(self.actions)-1))

    def reorder(self,direction):
        if self.mode: return
        selected=self.selection()
        if len(selected)!=1: return
        i=selected[0]; j=i+direction
        if 0<=j<len(self.actions): self.actions[i],self.actions[j]=self.actions[j],self.actions[i]; self.refresh(j)

    def clear(self):
        if not self.mode and self.actions and messagebox.askyesno('Clear macro','Remove all actions?',parent=self.root):
            self.actions.clear(); self.refresh()

    def save(self):
        path=filedialog.asksaveasfilename(defaultextension='.json',filetypes=[('DeckMacro files','*.json')],parent=self.root)
        if not path: return
        try:
            self.library.compile(self.actions, self.registry)
            with open(path,'w',encoding='utf-8') as f: json.dump(self.actions,f,indent=2)
            self.status.set('Macro saved.')
        except Exception as e: messagebox.showerror('Save error',str(e),parent=self.root)

    def load(self):
        path=filedialog.askopenfilename(filetypes=[('DeckMacro files','*.json')],parent=self.root)
        if not path: return
        try:
            actions=self.registry.validate(read_macro(path))
            self.actions=actions; self.module_name=None; self.refresh(); self.status.set(f'Macro loaded • {len(actions)} actions.')
        except Exception as e: messagebox.showerror('Load error',str(e),parent=self.root)

    def save_module(self):
        if self.mode: return
        name = simpledialog.askstring('Save module', 'Reusable macro name:', initialvalue=self.module_name or '', parent=self.root)
        if not name: return
        try:
            exists = self.library.path(name).exists()
            if exists and not messagebox.askyesno('Replace module', f'Replace {name}? Every linked macro will use the new version on its next run.', parent=self.root): return
            self.library.save(name, self.actions, self.registry, overwrite=exists)
            self.module_name = name
            self.status.set(f'Module saved • {name}')
        except Exception as e: messagebox.showerror('Module save error', str(e), parent=self.root)

    def open_module(self):
        if self.mode: return
        try:
            from functions.macro_call import choose
            name = choose(self.root, 'Open module')
            if name is None: return
            if self.actions and not messagebox.askyesno('Open module', 'Replace the current editor contents? Save any work you want to keep first.', parent=self.root): return
            self.actions = self.registry.validate(self.library.load(name))
            self.module_name = name
            self.refresh()
            self.status.set(f'Module loaded • {name}')
        except Exception as e: messagebox.showerror('Module load error', str(e), parent=self.root)

    def start(self, mode, target, *args):
        if self.mode or self.closing or self.emergency.is_set(): return
        token=self.pending_hotkey_epoch
        if token is not None and token!=self.listener.epoch: return
        if not self.listener.ready(self.hotkey_settings):
            text='Cannot start: global emergency keyboard or configured Stop shortcut unavailable. Check the device status and Hotkeys.'
            self.status.set(text); self.announce(text,True); return
        self.stop.clear()
        self.mode=mode
        if self.emergency.is_set() or not self.listener.ready(self.hotkey_settings) or (token is not None and token!=self.listener.epoch): self.stop.set()
        self._last_feedback=None
        self.announce(('Recording' if mode=='record' else 'Playback')+' preparing • '+self.hotkey_settings['stop']+' stops. Ctrl+Shift+F11 exits.')
        for b in self.controls: b.state(['disabled'])
        self.stop_button.state(['!disabled'])
        def task():
            result=[] if mode=='record' else False
            error=None
            try:
                result,error=target(*args)
            except BaseException as exc:
                error=str(exc) or type(exc).__name__
            finally:
                # Exactly one completion notification, even if cleanup fails.
                self.messages.put(('done',(mode,result,error)))
        self.worker=threading.Thread(target=task,daemon=True)
        try:
            self.worker.start()
        except Exception as exc:
            self.messages.put(('done',(mode,[] if mode=='record' else False,str(exc))))

    def stop_now(self):
        if self.mode:
            self.stop.set()
            self.stop_button.state(['disabled'])
            if self.status.get()!='Stopping…': self.announce('Stopping…')
            self.status.set('Stopping…')

    def emergency_exit(self):
        if self.emergency.is_set(): return
        self.emergency.set()
        self.stop.set()
        self.messages.put(('emergency',None))
        # Never force-kill the process or the desktop session. Allow playback
        # and cursor-recording cleanup to finish before closing the Tk window.
        # No external command or notification subprocess is launched here.

    def countdown(self, label):
        for n in (3,2,1):
            self.messages.put(('status',f'{label} in {n}… Switch to your target window.'))
            if self.stop.wait(1): return False
        return not self.stop.is_set()

    def record(self, background=False):
        if self.mode: return
        self.background_operation=background
        if background:
            self.start('record',self.capture,self.hotkey_settings['record_mode']=='dual'); return
        dialog=tk.Toplevel(self.root); dialog.title('Record macro'); dialog.transient(self.root)
        dialog.configure(bg=BG); dialog.resizable(False,False)
        frame=ttk.Frame(dialog,padding=20); frame.pack(fill='both',expand=True)
        ttk.Label(frame,text='Record macro',font=('DejaVu Sans',15,'bold')).pack(anchor='w')
        ttk.Label(frame,text='Mouse recording mode').pack(anchor='w',pady=(12,4))
        mode=tk.StringVar(value='Absolute + relative' if self.hotkey_settings['record_mode']=='dual' else 'Relative only')
        combo=ttk.Combobox(frame,state='readonly',textvariable=mode,width=38,
                           values=('Relative only','Absolute + relative'))
        combo.pack(fill='x')
        ttk.Label(frame,text='Absolute + relative saves desktop cursor coordinates as well as raw mouse movement. Choose either mode at playback. It requires KDE cursor reporting (Wayland) or X11. Record again if your display layout changes.',wraplength=420,justify='left').pack(anchor='w',pady=10)
        ttk.Label(frame,text='Recording captures your selected keyboard and mouse outside this window. Absolute mode also tracks the desktop cursor. Avoid passwords and private input. '+self.hotkey_settings['stop']+' stops; Ctrl+Shift+F11 exits. Actions are appended.',wraplength=420,justify='left').pack(anchor='w',pady=(0,10))
        def begin():
            dual=mode.get()=='Absolute + relative'
            dialog.destroy(); self.start('record',self.capture,dual)
        buttons=ttk.Frame(frame); buttons.pack(fill='x')
        ttk.Button(buttons,text='Start recording',style='Accent.TButton',command=begin).pack(side='right')
        ttk.Button(buttons,text='Cancel',command=dialog.destroy).pack(side='right',padx=6)
        dialog.bind('<Escape>',lambda e:dialog.destroy()); dialog.grab_set(); combo.focus_set(); dialog.wait_window()

    def capture(self, dual=False):
        devices=[]; result=[]; error=None; event_count=0; stream=None; timeline=[]
        reserved=reserved_codes(self.hotkey_settings)
        try:
            keyboard,mouse=discover(self.device_settings)
            if not keyboard or not mouse: raise RuntimeError('Selected keyboard or mouse is unavailable. Open Input devices, refresh, and select readable devices.')
            for path in dict.fromkeys((keyboard,mouse)): devices.append(InputDevice(path))
            if dual:
                self.messages.put(('status','Preparing desktop cursor recording…'))
                stream=open_stream(self.stop)
            if stream:
                # Pump cursor messages during the countdown, discarding them except the latest.
                for n in (3,2,1):
                    self.messages.put(('status',f'Recording in {n}… Switch to your target window.'))
                    until=time.monotonic()+1
                    while time.monotonic()<until:
                        if self.stop.is_set(): raise Cancelled()
                        samples=stream.read()
                        if samples: stream.initial=samples[-1]
                        if self.stop.wait(.008): raise Cancelled()
            elif not self.countdown('Recording'): raise Cancelled()
            # Discard countdown input; bound draining even during continuous motion.
            for dev in devices:
                until=time.monotonic()+.10
                while not self.stop.is_set() and time.monotonic()<until:
                    if not select.select([dev],[],[],0)[0]: break
                    try: list(dev.read())
                    except BlockingIOError: break
            if self.stop.is_set(): raise Cancelled()
            initial=None
            if stream:
                samples=stream.read()
                initial=(samples[-1] if samples else stream.initial)[1:]
            start=last=time.monotonic(); wall_start=time.time(); motion_start=None
            pending={d.fd:[] for d in devices}; held=set()
            if dual: timeline.append((start,[],initial)); event_count+=1
            def append_frame(frame,stamp):
                nonlocal last,motion_start
                if dual: timeline.append((max(start,stamp),frame,None))
                else: last,motion_start=add_frame(result,frame,max(last,stamp),last,motion_start)
            def read_positions():
                nonlocal event_count
                if not stream: return
                for wall,x,y in stream.read():
                    if event_count>=MAX_EVENTS-512: self.stop.set(); break
                    stamp=start+wall-wall_start
                    now=time.monotonic()
                    if stamp<start: continue
                    if stamp>now+1: raise RuntimeError('Cursor timestamps changed during recording. Please record again.')
                    timeline.append((min(stamp,now),[],(x,y))); event_count+=1
            self.messages.put(('status','RECORDING '+('ABSOLUTE + RELATIVE' if dual else 'RELATIVE')+' • '+self.hotkey_settings['stop']+' stops. Avoid sensitive input.'))
            while not self.stop.is_set():
                if dual and time.monotonic()-start>=3300:
                    self.stop.set(); break
                ready,_,_=select.select(devices,[],[],.008 if dual else .05)
                if dual and not self.stop.is_set(): read_positions()
                for dev in ready:
                    if self.stop.is_set(): break
                    try: batch=list(dev.read())
                    except BlockingIOError: continue
                    for ev in batch:
                        if self.stop.is_set(): break
                        # The independent physical listener handles all shortcuts.
                        # Keep their reserved trigger keys/buttons out of saved macros.
                        if ev.type==E.EV_KEY and ev.code in reserved: continue
                        if ev.type==E.EV_SYN and ev.code==E.SYN_DROPPED:
                            raise RuntimeError('Input events were lost. Record again for accurate playback.')
                        if ev.type==E.EV_SYN and ev.code==E.SYN_REPORT:
                            frame=pending[dev.fd]
                            if frame:
                                stamp=start+ev.timestamp()-wall_start
                                now=time.monotonic()
                                if stamp<start-1 or stamp>now+1: stamp=now
                                append_frame(frame,min(stamp,now)); pending[dev.fd]=[]
                            continue
                        if ev.type==E.EV_KEY and ev.value in (0,1):
                            if ev.code in MOUSE_BUTTONS and dev.path!=mouse: continue
                            if ev.code not in MOUSE_BUTTONS and dev.path!=keyboard: continue
                            if ev.value==1:
                                if ev.code in held: continue
                                held.add(ev.code)
                            else:
                                if ev.code not in held: continue
                                held.remove(ev.code)
                        elif not (dev.path==mouse and ev.type==E.EV_REL and ev.code in AXES): continue
                        pending[dev.fd].append([ev.type,ev.code,ev.value]); event_count+=1
                        if event_count>=MAX_EVENTS-512: self.stop.set(); break
            for frame in pending.values():
                if frame: append_frame(frame,time.monotonic())
            if held: append_frame([[E.EV_KEY,c,0] for c in sorted(held)],time.monotonic())
            if dual: result=build_dual_recording(timeline,start)
        except Cancelled: pass
        except Exception as e: error=str(e); result=[]
        finally:
            for d in devices:
                try: d.close()
                except Exception as exc:
                    if error is None: error=f'Input cleanup: {exc}'
            if stream:
                try: stream.close()
                except Exception as exc:
                    if error is None: error=f'Cursor recording cleanup: {exc}'
        return result,error

    def run(self, background=False):
        if self.mode: return
        self.background_operation=background
        if not self.actions:
            if background: self.announce('No macro loaded. Add or record actions first.'); self.status.set('No macro loaded.')
            else: messagebox.showinfo('Empty macro','Add or record some actions first.',parent=self.root)
            return
        try: plan=self.library.compile(self.actions, self.registry)
        except Exception as e:
            if background: self.status.set('Invalid macro • '+str(e)); self.announce('Invalid macro. See DeckMacro.',True)
            else: messagebox.showerror('Macro error',str(e),parent=self.root)
            return
        dual=[a for a in plan.all_actions() if a['type']=='recorded' and a.get('dual_mouse')]
        if dual:
            has_positions=any('position' in f for a in dual for f in a['frames'])
            use_absolute=False
            if has_positions and background:
                use_absolute=self.hotkey_settings['play_mode']=='absolute'
            elif has_positions:
                choice=messagebox.askyesnocancel('Recorded mouse playback',
                    'Play dual-mode recordings using saved absolute screen coordinates?\n\nYes: Absolute positions\nNo: Relative movements\nCancel: Do not run\n\nOlder relative-only recordings and manually added actions are unchanged.',parent=self.root)
                if choice is None: return
                use_absolute=choice
            for a in dual: a['_play_absolute']=use_absolute and any('position' in f for f in a['frames'])
        self.start('play',self.play,plan,self.loop_enabled)

    def play(self,plan,loop=False):
        return play_plan(self.registry, plan, self.stop, loop,
                         status=lambda s: self.messages.put(('status', s)),
                         countdown=lambda: self.countdown('Playback'),
                         stop_label=self.hotkey_settings['stop'])

    def finish(self, mode, result, error):
        self.mode=None
        self.worker=None
        for b in self.controls: b.state(['!disabled'])
        self.stop_button.state(['disabled'])
        if self.closing or self.emergency.is_set():
            self.destroy()
            return
        if error:
            self.status.set('Operation failed • '+error)
            self.announce('Operation failed. See DeckMacro for details.',True)
        elif mode=='record':
            first=len(self.actions); self.actions.extend(result); self.refresh(first if result else None)
            self.status.set(f'Recording finished • {len(result)} blocks added.' if result else 'No actions recorded.')
        else: self.status.set('Playback stopped.' if result else 'Macro completed.')
        if not error: self.announce(self.status.get())

    def poll(self):
        try:
            while not self.shutdown.is_set():
                kind,data=self.messages.get_nowait()
                if kind=='status':
                    if self.mode and not self.stop.is_set():
                        self.status.set(data)
                        tag=next((t for t in ('RECORDING','PLAYING') if data.startswith(t)),None)
                        if tag and tag!=self._last_feedback:
                            self._last_feedback=tag; self.announce(data)
                elif kind=='activity':
                    for role in data: self._activity_times[role]=time.monotonic()
                elif kind=='devices':
                    self.update_activity()
                    if self.mode and not self.listener.ready(self.hotkey_settings):
                        self.announce('Input device disconnected. Stopping macro for safety.',True)
                elif kind=='hotkey':
                    cmd,epoch,stamp=data
                    if epoch==self.listener.epoch and time.monotonic()-stamp<1 and not self.mode and not self.closing and not self.emergency.is_set() and not self.modal_depth and not self.root.grab_current():
                        self.pending_hotkey_epoch=epoch
                        try:
                            if cmd=='run': self.run(background=True)
                            elif cmd=='record': self.record(background=True)
                        finally: self.pending_hotkey_epoch=None
                elif kind=='stopping':
                    if self.mode and not self.emergency.is_set(): self.stop_now()
                elif kind=='emergency':
                    self.close()
                elif kind=='done':
                    self.finish(*data)
        except queue.Empty:
            pass
        except Exception as exc:
            # A display/update exception must not permanently kill queue polling.
            if not self.shutdown.is_set():
                self.status.set(f'Interface error: {exc}')
        finally:
            if not self.shutdown.is_set():
                self.update_activity()
                self.root.after(60,self.poll)

    def destroy(self):
        if self.shutdown.is_set(): return
        self.shutdown.set()
        self.root.destroy()

    def close(self):
        self.closing=True
        self.stop.set()
        if self.mode:
            if self.emergency.is_set():
                self.stop_button.state(['disabled'])
                self.status.set('Emergency exit • releasing inputs and closing safely…')
            else: self.stop_now()
        else: self.destroy()


if __name__=='__main__':
    root=tk.Tk()
    try:
        DeckMacro(root)
    except Exception as exc:
        messagebox.showerror("DeckMacro startup error", str(exc), parent=root)
        root.destroy()
    else:
        root.mainloop()
