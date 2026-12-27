"""Scrollable action palette and visual circuit rows for the DeckMacro editor.

Display only: branch scope mirrors Registry.validate and Registry.execute.
The editor does not change saved action dictionaries or playback semantics.
"""
import tkinter as tk
from tkinter import ttk
from deckmacro_core import BG, PANEL, FG, MUTED
from deckmacro_api import SIGNAL_TYPES, SIGNAL_START_MODES

CORE_TYPES = {'key', 'combo', 'move', 'position', 'click', 'hold', 'scroll', 'delay', 'recorded', 'message', 'example.wait_ms', 'macro.call'}
LINE = '#718096'
SIGNAL = '#7eb5ff'
FOUND = '#8de4aa'
MISSING = '#f4c478'
ORPHAN = '#ff9a9a'
ROW_HEIGHT = 32


def circuit_rows(actions):
    """Return display roles for flat rows; contiguous gated rows use the last signal."""
    active = False
    for i, action in enumerate(actions):
        following = actions[i+1] if i+1 < len(actions) else {}
        more = (following.get('signal_gate') in ('found', 'missing') and following.get('type') not in SIGNAL_TYPES) or (following.get('type') in SIGNAL_TYPES and following.get('combine','new') not in SIGNAL_START_MODES)
        gate = action.get('signal_gate')
        if action.get('type') in SIGNAL_TYPES:
            combined=action.get('combine','new') not in SIGNAL_START_MODES
            valid=i>0 and actions[i-1].get('type') in SIGNAL_TYPES and active
            active=not combined or valid
            yield ('logic_more' if more else 'logic_last') if combined and valid else ('orphan_more' if more else 'orphan_last') if combined else ('signal_start' if more else 'signal')
        elif gate in ('found', 'missing'):
            if not active:
                yield 'orphan_more' if more else 'orphan_last'
            else:
                yield gate + ('_more' if more else '_last')
        else:
            active = False
            yield 'ordinary'


def _flow_icons(master):
    """Pixel-aligned 32px-high icons join adjacent rows without a separate overlay."""
    icons = {}
    for role in ('signal', 'signal_start', 'found_more', 'found_last', 'missing_more', 'missing_last', 'orphan_more', 'orphan_last', 'logic_more', 'logic_last'):
        img = tk.PhotoImage(master=master, width=28, height=ROW_HEIGHT)
        mid = ROW_HEIGHT // 2
        if role.startswith('signal'):
            if role == 'signal_start': img.put(LINE, to=(7, mid, 9, ROW_HEIGHT))
            img.put(SIGNAL, to=(4, mid-4, 12, mid+4))
        else:
            colour = FOUND if role.startswith('found') else MISSING if role.startswith('missing') else SIGNAL if role.startswith('logic') else ORPHAN
            trunk = ORPHAN if role.startswith('orphan') else LINE
            img.put(trunk, to=(7, 0, 9, ROW_HEIGHT if role.endswith('more') else mid+1))
            img.put(trunk, to=(7, mid-1, 24, mid+1))
            img.put(colour, to=(21, mid-4, 27, mid+4))
        icons[role] = img
    return icons


def build_workspace(app):
    """Create one action button per registered spec; keep existing managed controls."""
    workspace = ttk.Frame(app.root)
    workspace.pack(fill='both', expand=True, padx=16)
    sidebar = ttk.Frame(workspace, width=198)
    sidebar.pack(side='left', fill='y', padx=(0, 12))
    sidebar.pack_propagate(False)
    ttk.Label(sidebar, text='FUNCTIONS', font=('DejaVu Sans', 10, 'bold')).pack(anchor='w', pady=(0, 6))
    ttk.Label(sidebar, text='Add a macro action', foreground=MUTED).pack(anchor='w', pady=(0, 8))
    holder = ttk.Frame(sidebar)
    holder.pack(fill='both', expand=True)
    canvas = tk.Canvas(holder, bg=BG, highlightthickness=0, borderwidth=0, width=176)
    sb = ttk.Scrollbar(holder, orient='vertical', command=canvas.yview)
    canvas.configure(yscrollcommand=sb.set)
    sb.pack(side='right', fill='y')
    canvas.pack(side='left', fill='both', expand=True)
    palette = ttk.Frame(canvas)
    win = canvas.create_window(0, 0, window=palette, anchor='nw')
    def update_region(_=None):
        canvas.configure(scrollregion=canvas.bbox('all'))
    palette.bind('<Configure>', update_region)
    canvas.bind('<Configure>', lambda event: canvas.itemconfigure(win, width=event.width))
    def wheel(event):
        delta = -1 if getattr(event, 'num', 0) == 4 else 1 if getattr(event, 'num', 0) == 5 else -1 if event.delta > 0 else 1 if event.delta < 0 else 0
        if delta: canvas.yview_scroll(delta * 2, 'units')
        return 'break'
    def bind_wheel(widget):
        for event in ('<MouseWheel>', '<Button-4>', '<Button-5>'):
            widget.bind(event, wheel, add='+')
    for w in (canvas, palette, holder, sb): bind_wheel(w)
    app.palette_buttons = []
    groups = [('STANDARD', []), ('PLUGINS & EXTENSIONS', [])]
    for spec in app.registry.buttons:
        groups[0 if set(spec.types).issubset(CORE_TYPES) else 1][1].append(spec)
    for title, specs in groups:
        if not specs: continue
        label = ttk.Label(palette, text=title, foreground=MUTED, font=('DejaVu Sans', 9, 'bold'))
        label.pack(anchor='w', pady=(6, 4))
        bind_wheel(label)
        for spec in specs:
            button = ttk.Button(palette, text=spec.label, style='Palette.TButton',
                                command=lambda k=spec.types[0]: app.ui_call(lambda: app.add(k)))
            button.pack(fill='x', pady=(0, 5))
            app.controls.append(button)
            app.palette_buttons.append(button)
            bind_wheel(button)
            def reveal(event, b=button):
                canvas.update_idletasks()
                total = max(1, palette.winfo_height())
                top, bottom = canvas.yview()
                y = b.winfo_y()
                if y < top*total: canvas.yview_moveto(y/total)
                elif y+b.winfo_height() > bottom*total:
                    canvas.yview_moveto(max(0, (y+b.winfo_height()-canvas.winfo_height())/total))
            button.bind('<FocusIn>', reveal, add='+')
    app.palette_canvas = canvas
    ttk.Separator(workspace, orient='vertical').pack(side='left', fill='y', padx=(0, 12))
    editor = ttk.Frame(workspace)
    editor.pack(side='left', fill='both', expand=True)
    ttk.Label(editor, text='MACRO SEQUENCE', font=('DejaVu Sans', 10, 'bold')).pack(anchor='w', pady=(0, 6))
    app.sequence_count = tk.StringVar(master=app.root, value='0 actions')
    ttk.Label(editor, textvariable=app.sequence_count, foreground=MUTED).pack(anchor='w', pady=(0, 8))
    legend = ttk.Frame(editor)
    legend.pack(side='bottom', fill='x', pady=(5, 0))
    for text, colour in [('◆ Signal', SIGNAL), ('■ IF true', FOUND), ('■ ELSE false', MISSING), ('Unlinked = end', MUTED)]:
        ttk.Label(legend, text=text, foreground=colour, font=('DejaVu Sans', 9)).pack(side='left', padx=(0, 8))

    table = ttk.Frame(editor)
    table.pack(fill='both', expand=True)
    tree = ttk.Treeview(table, columns=('number','type','detail'), show='tree headings', selectmode='extended')
    tree.heading('#0', text='FLOW', anchor='center')
    tree.column('#0', width=58, minwidth=58, stretch=False, anchor='w')
    for col, label, width, minimum, stretch in [('number','#',40,40,False), ('type','ACTION',170,150,False), ('detail','DETAILS',310,180,True)]:
        tree.heading(col, text=label)
        tree.column(col, width=width, minwidth=minimum, stretch=stretch, anchor='center' if col=='number' else 'w')
    vs = ttk.Scrollbar(table, orient='vertical', command=tree.yview)
    hs = ttk.Scrollbar(table, orient='horizontal', command=tree.xview)
    tree.configure(yscrollcommand=vs.set, xscrollcommand=hs.set)
    table.columnconfigure(0, weight=1); table.rowconfigure(0, weight=1)
    tree.grid(row=0, column=0, sticky='nsew'); vs.grid(row=0, column=1, sticky='ns'); hs.grid(row=1, column=0, sticky='ew')
    tree.bind('<Double-1>', lambda e: app.ui_call(app.edit) if tree.identify_row(e.y) else None)
    tree.tag_configure('logic', foreground=SIGNAL, background='#28394d')
    tree.tag_configure('signal', foreground=SIGNAL, background='#28394d')
    tree.tag_configure('found', foreground=FOUND)
    tree.tag_configure('missing', foreground=MISSING)
    tree.tag_configure('orphan', foreground=ORPHAN)
    app.tree = tree
    app.flow_icons = _flow_icons(tree)  # keep PhotoImages alive for the lifetime of the table


def render_sequence(app, selected=None):
    """Render in original flat execution order, including invalid/orphaned links."""
    tree = app.tree
    children = tree.get_children()
    if children: tree.delete(*children)
    n = len(app.actions)
    app.sequence_count.set(f'{n} action' + ('' if n==1 else 's') + ' • Select a row to edit or insert after it')
    targets={a.get('action_id'):(i+1,app.registry.get(a['type']).describe(a)[0]) for i,a in enumerate(app.actions) if a.get('action_id')}
    for i, (action, role) in enumerate(zip(app.actions, circuit_rows(app.actions))):
        label, detail = app.registry.describe(action)
        if action['type']=='message':
            target=targets.get(action['target_id'])
            detail=(f'Row {target[0]} · {target[1]} • ' if target else 'Missing target • ')+detail
        gate = action.get('signal_gate')
        tag = role.split('_', 1)[0]
        if gate in ('found', 'missing'):
            prefix = 'IF' if gate=='found' else 'ELSE'
            suffix = ' [IF]' if gate=='found' else ' [ELSE]'
            if label.endswith(suffix): label = label[:-len(suffix)]
            label = prefix + ' · ' + label
        if tag == 'orphan': detail = 'Missing preceding signal • ' + detail
        kw = {'image': app.flow_icons[role]} if role in app.flow_icons else {}
        tree.insert('', 'end', iid=str(i), values=(i+1, label, detail), tags=(tag,), **kw)
    if selected is not None and 0 <= selected < n:
        tree.selection_set(str(selected)); tree.focus(str(selected)); tree.see(str(selected))
