"""Runtime messages: change a validated parameter on another action by stable ID."""
import copy
import tkinter as tk
from tkinter import ttk, messagebox
from deckmacro_api import ActionSpec

# Only values that do not change the required virtual devices or capture lifecycle.
FIELDS = {'hold':{'duration':('Hold duration (s)',float)},
          'delay':{'seconds':('Wait duration (s)',float)},
          'example.wait_ms':{'milliseconds':('Wait duration (ms)',int)},
          'move':{'x':('X offset',int),'y':('Y offset',int),'duration':('Movement duration (s)',float)},
          'position':{'x':('X coordinate / offset',int),'y':('Y coordinate / offset',int),'duration':('Movement duration (s)',float)},
          'scroll':{'amount':('Wheel steps',int)},
          'click':{'button':('Mouse button',str)}}

def validate(a):
    if not isinstance(a.get('target_id'),str) or not a['target_id'] or len(a['target_id'])>128: raise ValueError('Choose a message target.')
    if not isinstance(a.get('field'),str) or 'value' not in a: raise ValueError('Choose a message parameter and value.')

def candidate(reg,target,a):
    field=a['field']; fields=FIELDS.get(target['type'],{})
    if field not in fields: raise ValueError('Message target no longer supports this parameter.')
    typ=fields[field][1]; value=a['value']
    if type(value) not in ((int,float) if typ is float else (typ,)): raise ValueError('Invalid message value type.')
    updated=copy.deepcopy(target); updated[field]=value
    reg.get(updated['type']).validate(updated)
    return updated

def describe(a): return 'Message',f"Set {a['field']} = {a['value']}"

def execute(ctx,a):
    target=ctx.message_targets.get(a['target_id'])
    if target is None: raise ValueError('Message target missing.')
    # The sequence was validated in advance; change only the private playback copy.
    target[a['field']]=a['value']

def prompt(root,old=None,*,actions=None,registry=None):
    if actions is None: raise ValueError('Add Message from the macro editor.')
    targets={f"{i+1} · {registry.describe(a)[0]} — {registry.describe(a)[1]}":a for i,a in enumerate(actions) if a['type'] in FIELDS}
    if not targets: raise ValueError('Add a Hold, Wait, Mouse move, Click or Scroll action first.')
    dlg=tk.Toplevel(root); dlg.title('Message'); dlg.transient(root); dlg.resizable(False,False)
    panel=ttk.Frame(dlg,padding=16); panel.pack(fill='both',expand=True)
    ttk.Label(panel,text='Message',font=('DejaVu Sans',15,'bold')).pack(anchor='w')
    ttk.Label(panel,text='Change a parameter on another action. Changes apply during this run, including later loops; they do not edit the saved macro.',wraplength=440,justify='left').pack(anchor='w',pady=8)
    target=tk.StringVar(dlg,value=next((k for k,v in targets.items() if old and v.get('action_id')==old.get('target_id')),next(iter(targets))))
    field=tk.StringVar(dlg); value=tk.StringVar(dlg)
    ttk.Label(panel,text='Target action').pack(anchor='w'); ttk.Combobox(panel,textvariable=target,values=tuple(targets),state='readonly',width=60).pack(fill='x',pady=(2,8))
    ttk.Label(panel,text='Parameter').pack(anchor='w'); fields=ttk.Combobox(panel,textvariable=field,state='readonly'); fields.pack(fill='x',pady=(2,8))
    ttk.Label(panel,text='New value').pack(anchor='w'); ttk.Entry(panel,textvariable=value).pack(fill='x',pady=(2,8))
    def field_map(): return {label:k for k,(label,_) in FIELDS[targets[target.get()]['type']].items()}
    def update_value(*_):
        k=field_map().get(field.get()); a=targets[target.get()]
        if k: value.set(str(a.get(k,0)))
    def update_target(*_):
        options=field_map(); fields.configure(values=tuple(options)); field.set(next(iter(options)))
    field.trace_add('write',update_value); target.trace_add('write',update_target); update_target()
    if old and old.get('target_id')==targets[target.get()].get('action_id'):
        for label,k in field_map().items():
            if k==old.get('field'): field.set(label); value.set(str(old['value'])); break
    result=None
    def save():
        nonlocal result
        try:
            a=targets[target.get()]; k=field_map()[field.get()]; typ=FIELDS[a['type']][k][1]
            v=typ(value.get()); v=v.strip().upper() if typ is str else v
            out={'type':'message','target_id':a['action_id'],'field':k,'value':v}
            validate(out); candidate(registry,a,out); result=out; dlg.destroy()
        except Exception as exc: messagebox.showerror('Invalid message',str(exc),parent=dlg)
    row=ttk.Frame(panel); row.pack(fill='x',pady=(8,0)); ttk.Button(row,text='Save',command=save,style='Accent.TButton').pack(side='right'); ttk.Button(row,text='Cancel',command=dlg.destroy).pack(side='right',padx=5)
    dlg.bind('<Escape>',lambda e:dlg.destroy()); dlg.grab_set(); dlg.wait_window(); return result

ACTIONS=(ActionSpec(('message',),'+ Message',65,prompt,validate,describe,execute),)
