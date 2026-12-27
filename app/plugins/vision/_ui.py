"""Shared, dark-theme-friendly configuration dialog for Vision actions."""
import tkinter as tk
from tkinter import ttk, messagebox, filedialog, colorchooser


def prompt_fields(root,title,old,fields,build,validate,hint,tools=()):
    dlg=tk.Toplevel(root); dlg.title(title); dlg.transient(root); dlg.resizable(False,False)
    panel=ttk.Frame(dlg,padding=18); panel.pack(fill='both',expand=True)
    ttk.Label(panel,text=title,font=('DejaVu Sans',15,'bold')).grid(row=0,column=0,columnspan=3,sticky='w')
    ttk.Label(panel,text=hint,wraplength=440,justify='left').grid(row=1,column=0,columnspan=3,sticky='w',pady=(8,12))
    variables={}; first=None; result=None
    for row,(name,label,default,kind) in enumerate(fields,2):
        var=tk.StringVar(dlg,value=str(old.get(name,default) if old else default)); variables[name]=var
        ttk.Label(panel,text=label).grid(row=row,column=0,sticky='w',pady=5,padx=(0,10))
        entry=ttk.Entry(panel,textvariable=var,width=31); entry.grid(row=row,column=1,sticky='ew',pady=5)
        if first is None: first=entry
        if kind=='file':
            def browse(v=var):
                file=filedialog.askopenfilename(parent=dlg,filetypes=[('PNG image','*.png')]);
                if file: v.set(file)
            ttk.Button(panel,text='Browse',command=browse).grid(row=row,column=2,padx=(5,0))
        if kind=='colour':
            def colour(v=var):
                try: _,value=colorchooser.askcolor(color=v.get(),parent=dlg)
                except tk.TclError: _,value=colorchooser.askcolor(parent=dlg)
                if value: v.set(value)
            ttk.Button(panel,text='Choose',command=colour).grid(row=row,column=2,padx=(5,0))
    if tools:
        toolrow=ttk.Frame(panel); toolrow.grid(row=len(fields)+2,column=0,columnspan=3,sticky='ew',pady=(10,0))
        for title, callback in tools:
            def run_tool(fn=callback):
                try: fn(dlg,variables)
                except Exception as exc:
                    if dlg.winfo_exists(): messagebox.showerror('Vision tool error',str(exc),parent=dlg)
            ttk.Button(toolrow,text=title,command=run_tool).pack(side='left',padx=(0,5))
    def apply():
        nonlocal result
        try:
            action=build({key:v.get() for key,v in variables.items()}); validate(action)
        except (ValueError,TypeError,OSError) as exc:
            messagebox.showerror('Invalid vision action',str(exc),parent=dlg); return
        result=action; dlg.destroy()
    buttons=ttk.Frame(panel); buttons.grid(row=len(fields)+3,column=0,columnspan=3,sticky='ew',pady=(14,0))
    ttk.Button(buttons,text='Save action' if old else 'Add action',command=apply,style='Accent.TButton').pack(side='right')
    ttk.Button(buttons,text='Cancel',command=dlg.destroy).pack(side='right',padx=6)
    dlg.bind('<Escape>',lambda e:dlg.destroy()); dlg.bind('<Return>',lambda e:apply())
    dlg.grab_set(); first.focus_set(); dlg.wait_window(); return result
