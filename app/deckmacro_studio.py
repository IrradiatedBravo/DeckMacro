#!/usr/bin/env python3
"""DeckMacro Studio: Linux automation development environment (Tk/Python)."""
import codecs
import colorsys
import io
import json
import keyword
import os
from pathlib import Path
import queue
import random
import re
import select
import socket
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk, font as tkfont
import tokenize

from deckmacro_studio_catalog import BY_NAME, NATIVE_HELP, api_folders, BASICS_FOLDER, API_FOLDER_HELP, completions, completion_prefix, clean_paste, next_indent
from deckmacro_studio_debug import Channel

# Bravo's toolbar quotes. Add/remove lines here to make the ticker your own.
# Defaults: enabled, 50 pixels/second, four seconds per short quote.
SHOW_BRAVO_QUOTES = True
BRAVO_SHUFFLE_QUOTES = True  # shuffle all regular quotes at launch and every cycle
BRAVO_QUOTE_SPEED = 50.0  # pixels per second for quotes wider than their slot
BRAVO_QUOTE_HOLD = 4.0   # seconds for a short quote before moving to the next
# Legendary Easter egg: roll once after a regular quote, never every frame.
# 256 = a 1-in-256 chance; 1 = force it for testing; 0 = disable it.
VIBECODED_EASTER_EGG_ODDS = 256
VIBECODED_EASTER_EGG_TEXT = "100% Vibecoded - The big B in Scotland."
VIBECODED_EASTER_EGG_HOLD = 6.0  # extra reading time when the message fits

# Bravo's own words (with the requested removal of "sauce").
BRAVO_QUOTES = (
    "WE WANT CUSTOMIZABILITY!",
    "To be able to create scripts without limits? awesome",
    "Alright, lets get to work",
    "And it worked, awesome",
    "WAIT, nevermind, I see the differences",
    "I'm not gonna lie, its waaaay too bright",
    "awesome",
    "Alrighty lets do it",
    "Lets do it.",
    "find the bottlenecks and improve those as much as i can and repeat",
    "The only issue being finding the task",
)

# Original Bravo-inspired jokes and prog-metal-flavoured lines, not verbatim
# quotes or song lyrics. The ticker mixes these with Bravo's real quotes.
BRAVO_LORE = (
    "It works. Now make it faster.",
    "Natural Sciences on repeat. Syntax errors on repeat.",
    "Why do a task twice when you can automate it once?",
    "My brain runs on prog metal and unfinished projects.",
    "One more optimisation. Then one more optimisation.",
    "7/8 time signatures and infinite loops. Beautiful.",
    "I came here for a macro and somehow ended up with an IDE.",
    "Mark Holcomb riffs and Linux scripts. Perfect combination.",
    "Somewhere between a breakdown and a breakthrough.",
    "The task took five minutes. Automating it took five hours. Worth it.",
    "Through fractured rhythms, we rewrite the machine.",
    "If it's repetitive, it deserves a macro.",
)


# The unfiltered energy of Bravo's gaming and development conversations.
# These are selected real replies; no private or sensitive details are included.
BRAVO_CHAOS = (
    "HE SACRIFICES... THE ROOOOOOK!",
    "HE SACRIFICES... THE HYPERION, FARMING SETUP, ALL THE SETUPS TO REINVEST IN MINING!",
    "IVE GOT IT, THE QUEST IS DONNNEEEE!",
    "THE BELT HAS BEEN ACQUIRED!",
    "I DONT HAVE TO GET ANY MORE SPIRIT BEAR QUESTS, WE ALL GOOD!",
    "I just want my petal belt bro :sob:",
    "Bro I need to make 10k snowflakes FAST",
    "The spirit petal is the bottleneck",
    "Broseph im not phoning anyone, i need some guarantees here",
    "I lied I have all my farming stuff, you forgot its all bound to my soul",
    "is there ANY way to reduce my ping from poopoo peepee shitbum no ethernet 2m ping to like 50?",
    "I spent a billy on a hype and it doesn't even make 40m/h...",
    "How does the game expect me to do 10m damage with daggers that do like 10 damage.",
    "Combat is stupid.",
    "ah screw fisch, bss is the best",
    "To be honest i was thinking about making the game like a payday 2, REPO, Deep rock galactic, Killing floor 2 abomination mashup",
    "guess i forgot to mention I already completed it",
    "Sooo. I clicked sign and it made signing noises then did nothing",
    "Oh poop.",
    "It launched but now it looks a little goofy, less streamlined",
)

# A little encouragement for the people learning, experimenting and debugging.
# These are original Studio messages, not quotations attributed to Bravo.
SCRIPTING_MOTIVATION = (
    "A syntax error is not a verdict. Fix one line and try again.",
    "Build the smallest thing that works, then make it bigger.",
    "You don't need to know every command. Start with the one you need.",
    "If your script fails, you just found the next thing to learn.",
    "Every working macro started as an empty file.",
    "First make it work. Then make it reliable. Then make it fast.",
    "The first version is allowed to be ugly.",
    "Save your progress. Take a breath. Start where you left off.",
    "Automate one small annoyance today. Tomorrow, automate another.",
    "You don't have to be an expert to build something useful.",
)


def toolbar_quote_entries():
    """Interleave real quotes, original lore and encouragement."""
    if not SHOW_BRAVO_QUOTES:
        return ()
    groups=((BRAVO_QUOTES,'Bravo'),(BRAVO_LORE,'Bravo lore'),
            (BRAVO_CHAOS,'Bravo'),(SCRIPTING_MOTIVATION,'Studio'))
    entries=[]
    for i in range(max(len(lines) for lines,_ in groups)):
        for lines,author in groups:
            if i<len(lines) and str(lines[i]).strip():
                entries.append((str(lines[i]).strip(),author))
    return tuple(entries)



def shuffled_quote_cycle(entries,previous=None,shuffle=random.shuffle):
    """Shuffle without replacement; avoid a repeated quote at cycle boundaries."""
    pool=list(entries)
    if BRAVO_SHUFFLE_QUOTES:
        shuffle(pool)
        if pool and pool[0]==previous:
            for i in range(1,len(pool)):
                if pool[i]!=previous:
                    pool[0],pool[i]=pool[i],pool[0]
                    break
    return tuple(pool)


BRAVO_HEADING = "Bravo's Dummy dum dum explanation"
BRAVO_EXPLANATIONS = {
    "press": "Bro, this just boops a key for you. Put the key name in the brackets and boom, it gets pressed. You can do combos like CTRL+A too. The duration thingy is how long the boop lasts, in seconds.",
    "hold": "Basically, glue your finger to a key for however many seconds you put in. dm.hold('W', 2) makes you walk forward for two seconds, then lets go. No need to manually unpress the thingy.",
    "click": "The mouse goes clicky clicky. Tell it LEFT, RIGHT or MIDDLE, and optionally how long to hold the button before releasing it. That's literally it.",
    "move": "Move the mouse FROM WHERE IT IS NOW. X is sideways, Y is up or down: positive X goes right, positive Y goes down. These are mouse movement units, not guaranteed screen pixels. Set a duration to move smoothly instead of instantly.",
    "move_to": "Instead of moving the mouse a bit to the side, send the little bastard to a specific spot on the desktop. X and Y are the actual desktop coordinates. Duration 0 teleports it; a positive duration makes it glide over.",
    "scroll": "Spin the scroll wheel without actually spinning it. Positive number = up, negative number = down. The bigger the number, the more wheel steps you get.",
    "wait": "Tell the script to chill for however many seconds you give it. dm.wait(0.5) is half a second. Use this instead of time.sleep so F12 can actually stop the thing while it's waiting.",
    "running": "Ask DeckMacro if the script is still meant to be running. True means keep doing your thing; False means someone hit Stop. Slap it in a while loop so the loop knows when to shut up.",
    "run_macro": "Remember those little macros you saved in regular DeckMacro? Give this the saved name and it does the entire macro for you, including its linked modules. Reuse your hard work instead of coding the same nonsense twice.",
    "run_file": "Same idea as running a saved macro, except you give it the actual JSON file path rather than the library name. It opens that file and does what's inside, including linked modules.",
    "run_actions": "Give DeckMacro a whole list of its old-school action dictionaries and it does them one by one. Handy if you want to build a sequence in code, with signals and messages, rather than clicking everything together manually.",
    "action": "This is basically the do-any-registered-action button. Give it the action type and whatever parameters that action expects. If you need a whole sequence with working logic circuits, use run_actions instead.",
    "on_hotkey": "Tell the script: when I physically press this key combo, run this function. It's our AHK thingy! The real keypress still goes through to the game/app. Add dm.listen() afterwards or your script may finish before you can use the hotkey. Don't use the reserved Stop keys.",
    "listen": "Keep the script alive so the hotkeys you registered can actually do something. It waits around, does their functions one at a time when you press the keys, and shuts down when you hit Stop.",
    "pixel": "Point at one tiny pixel on the monitor you shared and ask what colour the little guy is. You get three numbers back: red, green, blue (each 0 to 255). Absolute screen-capture pixel coordinates, not necessarily the same as mouse coordinates.",
    "pixel_matches": "Ask: is this little pixel the colour I want? You get True or False. The tolerance thingy lets the colour be a bit off: 0 means an exact match, bigger numbers mean it's allowed to be more wrong.",
    "wait_for_pixel": "Sit there checking a pixel until it becomes the colour you want. Timeout is how long you're willing to wait, interval is how often it checks, and tolerance is how picky it is. True means it found the colour; False means it got fed up waiting.",
    "ocr": "Tell Studio where the text is and it tries to read the letters using its little neural network. It returns None if a character is uncertain. Add detailed=True to inspect the letters and confidence. No extra OCR packages!",
    "ocr_find": "Find the words you asked for in a small rectangle on the monitor. If the letters are verified, it gives you their centre. It never clicks for you.",
    "ocr_wait": "Sit there reading that rectangle until the same text shows up in two frames at a stable position. Change the confirmations or timeout if you need to. Stop still works.",
    "ocr_number": "Read a number in a little rectangle. You get an integer or decimal, or None if the number is unclear. Don't treat None as zero!",
    "ocr_train": "Show Studio the actual text, tell it exactly what it says, and give it a JSON file to save examples in. Then pass that profile into ocr to recognise that specific font. Crop the text tightly and do not guess the label.",
    "find_image": "Give it a PNG of the thingy you're looking for, and it searches the shared monitor for that exact picture. If it finds it, you get the centre coordinates; if not, you get None. Use desktop_coordinates=True if you want to send the mouse there with move_to. A resized or recoloured image won't necessarily match.",
    "wait_for_image": "Same as find_image, but it keeps looking for the PNG until you find the thingy or the timer runs out. Interval controls how often it checks; timeout stops it waiting forever. You get the centre coordinates or None. Use desktop_coordinates=True if those coordinates are for moving the mouse.",
}

BRAVO_EXPLANATIONS.update({
    'key_down': 'Glue your finger to a key and KEEP IT THERE while you do other stuff. The key stays down until key_up, release_inputs or script cleanup. Perfect for holding W while moving the mouse.',
    'key_up': 'Unglue your finger from the key you told key_down to hold. If it is not being held by DeckMacro, there is nothing to let go of.',
    'key_held': 'Ask if DeckMacro itself is currently holding these keys. This is not reading the actual physical keyboard.',
    'key_code': 'Turn the name of a key into the number Linux uses for it. Useful for the original native actions; let the app figure out the number so you do not have to.',
    'type_text': 'Instead of booping every single letter manually, just give it a string and it types the whole thing. Choose uk or us to match your keyboard layout; Caps Lock must be off. Not a magical Unicode keyboard.',
    'mouse_down': 'Glue the mouse button down, even while the script does other things. Useful for dragging or holding a game action.',
    'mouse_up': 'Let go of the mouse button you glued down with mouse_down.',
    'mouse_held': 'Ask if DeckMacro is currently holding that mouse button on its virtual mouse.',
    'double_click': 'Click click, with a tiny gap. The operating system decides whether those two clicks count as a double click.',
    'drag_to': 'Grab the thingy with your mouse, move it to X/Y, then let go. Duration controls how fast you drag.',
    'mouse_position': 'Where the hell is the mouse right now? Gets the desktop X and Y when the compositor supports the query.',
    'scroll_horizontal': 'Scroll sideways instead of up and down. The sign changes the direction.',
    'release_inputs': 'LET GO OF EVERYTHING. All virtual keys and mouse buttons get released.',
    'wait_ms': 'Chill, but in milliseconds. 1000 equals one second, so 250 is a quarter of a second.',
    'stop': 'Tell the whole script to shut up and stop. Releases held virtual buttons and ends the run.',
    'off_hotkey': 'Delete a hotkey binding so pressing that key stops calling the function.',
    'poll_hotkeys': 'Check whether any registered hotkeys are waiting to do their thing, without having to park the entire script in listen(). Handy inside your own game loop.',
    'list_macros': 'Show me the names of all the little macros we have saved. It does not run any of them.',
    'available_actions': 'Show me every native action type the original macro engine knows about, including its loaded plugins.',
    'screen_size': 'How big is this screenshot, in pixels? Gets width and height of the monitor you shared.',
    'screen_bounds': 'Where on the desktop is the shared monitor? Gets its logical X, Y, width and height. Useful when you have multiple monitors.',
    'sample_pixels': 'Instead of taking a new screenshot for every little pixel thingy, get several colours from the same picture at once.',
    'find_pixel': 'Search a whole screenshot or a rectangle for the colour you want. Gives you coordinates of the first matching pixel, or None if the little bastard is nowhere to be seen.',
    'wait_for_colour': 'Like find_pixel, except keep looking until the colour shows up somewhere or the timer runs out. Great for UI states that could move around.',
    'screenshot': 'Take a picture of the shared monitor or just one little rectangle and save it as a PNG. It will not replace an existing file unless you explicitly tell it to.',
})

BRAVO_EXPLANATIONS.update({
    'enable_hotkey': 'Turn a hotkey on or off without deleting the little guy. Flip it back on whenever you want.',
    'list_hotkeys': 'Show me all the keyboard shortcuts we have registered and which ones are actually turned on.',
    'set_timer': 'Tell DeckMacro to do a thing every however-many seconds. Set repeat=False if it should only do it once. It does the thing while your script is waiting, listening or polling, not in the middle of some other action.',
    'cancel_timer': 'Kill the timer thingy using the ID set_timer gave you. If it is already doing its thing it finishes first.',
    'list_timers': 'Show me which timer thingies are currently alive and how often they do stuff.',
    'poll_events': 'Check whether a hotkey, thingy you pressed, or timer is waiting to run. Handy inside a loop.',
    'input_devices': 'Show all the actual readable keyboards, mice and controllers the Deck can see. Copy the path of the one you want to use.',
    'input_held': 'Unlike key_held, this asks if YOU are actually holding the physical button down. Mouse buttons use MOUSE_LEFT etc; controllers use Linux BTN names.',
    'wait_for_input': 'Chill until I actually hold or let go of that key, or until the timer runs out. True means we got the state we wanted.',
    'on_input': 'When I physically press or unpress this thingy, do the function I gave you. The original button still goes through to the desktop, and use listen or wait to let the callback run.',
    'off_input': 'Delete that input rule using the little ID you got from on_input.',
    'enable_input': 'Temporarily switch one of your physical button rules off or back on.',
    'list_input_bindings': 'Show all the physical button rules, their IDs, and whether they are enabled.',
    'controller_axis': 'Ask how far the little joystick is pushed. Normally -1 is one extreme, 0 is the middle and 1 is the other extreme (triggers are normalized the same way).',
    'map_input': 'When I press this button, ALSO press the keyboard thingy I told you. It is not a replacement: the original button still goes through.',
    'pause': 'Tell the macro to chill, release every key it is holding, and wait until you physically press the resume key. F8 by default. F12 still shuts the whole thing down.',
    'set_input_timing': 'Change the default amount of time each boop or mouse movement takes, so you do not have to type the duration every single time.',
})

def api_detail_text(entry):
    # Preserve the existing technical content and code example byte-for-byte.
    detail = 'dm.'+entry.signature+'\n\n'+entry.description+'\n\n'+entry.example
    explanation = BRAVO_EXPLANATIONS.get(entry.name)
    if explanation:
        detail += '\n\n'+BRAVO_HEADING+'\n'+explanation
    return detail

def api_folder_detail_text(folder):
    overview = API_FOLDER_HELP.get(folder)
    if overview is None:
        return folder + '\n\nSelect a command to read its documentation.'
    return (folder + '\n\n' + overview.description + '\n\n'
            + BRAVO_HEADING + '\n' + overview.bravo)


# Deep Aero: tinted ocean glass chrome, low-luminance editor and cool highlights.
BG='#10212d'; PANEL='#192e3d'; EDIT='#111e2a'; LINE='#355568'
FG='#d9e9f2'; MUTED='#8da8ba'; ACCENT='#64b7d7'; GREEN='#87dcb2'; RED='#e78696'
SELECT='#2c5870'; GUTTER='#162a38'; CHROME='#203b4d'
FONT=('DejaVu Sans',10); MONO=('DejaVu Sans Mono',11)
STARTER='''# DeckMacro Studio
# Preview simulates DeckMacro API calls; Live controls the desktop.
def main(dm):
    dm.press("H")
    dm.press("I")
    dm.press("ENTER")
    print("Done!")
'''
MAX_TEXT=2*1024*1024
SKIP={'.git','.venv','venv','__pycache__','node_modules','.studio-backups'}

def blend(a,b,f):
    """Interpolate RGB hex colours; used by the lightweight native theme."""
    aa=tuple(int(a[i:i+2],16) for i in (1,3,5))
    bb=tuple(int(b[i:i+2],16) for i in (1,3,5))
    f=max(0,min(1,f))
    return '#'+''.join(f'{round(x+(y-x)*f):02x}' for x,y in zip(aa,bb))

def gradient(stops,t):
    for (a,ac),(b,bc) in zip(stops,stops[1:]):
        if t<=b:return blend(ac,bc,(t-a)/(b-a) if b>a else 1)
    return stops[-1][1]

def inside_round(x,y,w,h,r,inset=0):
    if not (inset<=x<w-inset and inset<=y<h-inset):return False
    r=max(0,r-inset)
    cx=min(max(x,inset+r),w-inset-r-1)
    cy=min(max(y,inset+r),h-inset-r-1)
    return (x-cx)**2+(y-cy)**2<=r*r

def glossy_image(root,stops,border,w=44,h=26,r=6):
    """Nine-slice image for resizable, genuinely rounded glossy native buttons."""
    image=tk.PhotoImage(master=root,width=w,height=h)
    for y in range(h):
        row=[];start=None
        for x in range(w):
            if not inside_round(x,y,w,h,r):continue
            if start is None:start=x
            if not inside_round(x,y,w,h,r,1):color=border
            elif not inside_round(x,y,w,h,r,2):
                color=blend('#88a9b8',gradient(stops,y/max(1,h-1)),.88) if y<4 else gradient(stops,y/max(1,h-1))
            else:color=gradient(stops,(y-1)/max(1,h-3))
            row.append(color)
        if row:image.put('{'+' '.join(row)+'}',to=(start,y))
    return image

def install_gloss(style,root,style_name,element,base,edge,hover,pressed,focus_edge):
    """Use ttk image elements so buttons remain keyboard-accessible controls."""
    normal=glossy_image(root,base,edge)
    over=glossy_image(root,hover,focus_edge)
    down=glossy_image(root,pressed,focus_edge)
    focused=glossy_image(root,base,focus_edge)
    disabled=glossy_image(root,[(0,'#263946'),(1,'#1b2a35')],'#344b59')
    root._aero_images.extend((normal,over,down,focused,disabled))
    try:
        style.element_create(element,'image',normal,('disabled',disabled),('pressed',down),('active',over),
                             ('focus',focused),border=(6,6,6,6),sticky='nsew')
        style.layout(style_name,[(element,{'sticky':'nswe','children':[
            ('Button.padding',{'sticky':'nswe','children':[('Button.label',{'sticky':'nswe'})]})]})])
    except tk.TclError:
        # Native clam rendering is still functional on older Tk builds.
        pass

def theme(root):
    root.configure(bg=BG)
    style=ttk.Style(root);style.theme_use('clam')
    style.configure('.',background=PANEL,foreground=FG,font=FONT,bordercolor=LINE,fieldbackground=EDIT,
                    darkcolor='#162b38',lightcolor='#416173',troughcolor='#152632',arrowcolor='#92b2c4')
    style.configure('TFrame',background=PANEL)
    style.configure('Chrome.TFrame',background=CHROME)
    style.configure('TLabel',background=PANEL,foreground=FG)
    style.configure('Muted.TLabel',foreground=MUTED)
    style.configure('Section.TLabel',foreground='#a1d5e6',font=('DejaVu Sans',10,'bold'))
    style.configure('Chrome.TLabel',background=CHROME,foreground='#d5eaf4')
    style.configure('TButton',padding=(9,4),width=0,background='#2d5064',foreground='#e3f3fa',relief='raised',font=FONT)
    style.map('TButton',background=[('disabled','#233542'),('active','#355d73'),('pressed','#223c4e')],
              foreground=[('disabled','#7893a2'),('!disabled','#e3f3fa')])
    style.configure('Accent.TButton',width=0,background='#245c48',foreground='#e1f9e9',font=('DejaVu Sans',10,'bold'))
    style.map('Accent.TButton',background=[('disabled','#233542'),('active','#2c7056'),('pressed','#1b4937')],
              foreground=[('disabled','#7893a2'),('!disabled','#e1f9e9')])
    style.configure('Stop.TButton',width=0,background='#68424c',foreground='#ffe0e5')
    style.map('Stop.TButton',background=[('disabled','#233542'),('active','#79505b'),('pressed','#52303c')],
              foreground=[('disabled','#7893a2'),('!disabled','#ffe0e5')])
    style.configure('Tool.TButton',padding=(8,3),width=0,font=('DejaVu Sans',9))
    root._aero_images=[]
    # Smooth tint, no abrupt bands across button labels. The only shine
    # is a subtle, narrow reflection at the top border.
    blue=[(0,'#3b5e71'),(.25,'#315468'),(1,'#223c4e')]
    blue_hover=[(0,'#38677a'),(.25,'#315c70'),(1,'#2a4b61')]
    blue_down=[(0,'#233e51'),(1,'#33566a')]
    green=[(0,'#306b52'),(.25,'#245a46'),(1,'#1d4939')]
    green_hover=[(0,'#34765b'),(.25,'#2d694f'),(1,'#255c47')]
    green_down=[(0,'#204b3a'),(1,'#34745b')]
    coral=[(0,'#795260'),(.25,'#68434f'),(1,'#49303c')]
    coral_hover=[(0,'#875565'),(.25,'#784c5b'),(1,'#593b48')]
    coral_down=[(0,'#48313c'),(1,'#6c4653')]
    install_gloss(style,root,'TButton','Aero.Blue.border',blue,'#4b7487',blue_hover,blue_down,'#79c2da')
    install_gloss(style,root,'Tool.TButton','Aero.Tool.border',blue,'#45677b',blue_hover,blue_down,'#79c2da')
    install_gloss(style,root,'Accent.TButton','Aero.Green.border',green,'#549479',green_hover,green_down,'#8bd6af')
    install_gloss(style,root,'Stop.TButton','Aero.Coral.border',coral,'#966977',coral_hover,coral_down,'#e4a1ae')
    style.configure('TEntry',fieldbackground=EDIT,insertcolor=FG,padding=(5,4),bordercolor=LINE)
    style.configure('TCombobox',fieldbackground=EDIT,selectbackground=EDIT,selectforeground=FG,padding=(4,3),background='#2d5064')
    style.map('TCombobox',fieldbackground=[('readonly',EDIT)],foreground=[('readonly',FG)],selectbackground=[('readonly',EDIT)])
    style.configure('Treeview',background=EDIT,fieldbackground=EDIT,foreground=FG,rowheight=25,borderwidth=1,bordercolor=LINE)
    style.map('Treeview',background=[('selected',SELECT)],foreground=[('selected','#ecfaff')])
    style.configure('Treeview.Heading',background='#203b4d',foreground='#bad8e6',relief='flat',font=('DejaVu Sans',9,'bold'))
    style.configure('TNotebook',background=PANEL,borderwidth=1,bordercolor=LINE,tabmargins=(0,2,0,0))
    style.configure('TNotebook.Tab',background='#243e51',foreground='#9bb9cc',padding=(9,6),bordercolor=LINE)
    style.map('TNotebook.Tab',background=[('selected',EDIT),('active','#315166')],foreground=[('selected','#dbf2fb')])
    style.configure('TPanedwindow',background=BG)
    style.configure('Sash',sashthickness=5,sashpad=1,background='#274659',sashrelief='flat')
    style.configure('TScrollbar',background='#36586a',troughcolor='#132431',arrowcolor='#8daebe',
                    bordercolor='#203a49',darkcolor='#294352',lightcolor='#4b6d7c',arrowsize=10,width=12)
    style.map('TScrollbar',background=[('active','#4c798d'),('pressed','#426779')])
    root.option_add('*TCombobox*Listbox.background',EDIT)
    root.option_add('*TCombobox*Listbox.foreground',FG)
    root.option_add('*TCombobox*Listbox.selectBackground',SELECT)
    root.option_add('*TCombobox*Listbox.selectForeground',FG)
    root.option_add('*Menu.background','#203a4b')
    root.option_add('*Menu.foreground',FG)
    root.option_add('*Menu.activeBackground',SELECT)
    root.option_add('*Menu.activeForeground',FG)

def text_widget(parent,**kw):
    return tk.Text(parent,bg=EDIT,fg=FG,insertbackground='#8bcde7',selectbackground=SELECT,selectforeground='#ecfaff',
                   relief='flat',borderwidth=0,highlightthickness=0,font=MONO,**kw)

def list_widget(parent,**kw):
    return tk.Listbox(parent,bg=EDIT,fg=FG,selectbackground=SELECT,selectforeground='#ecfaff',relief='flat',
                      borderwidth=0,highlightthickness=0,font=FONT,activestyle='none',exportselection=False,**kw)

def toolbar_geometry(width,titles,left_widths,right_widths):
    """Choose a measured title and non-overlapping control groups.

    The title sizes come from Tk font measurements at the current DPI.
    A very narrow window adds a second row instead of covering the title.
    """
    gap=5;left_total=sum(left_widths)+gap*max(0,len(left_widths)-1)
    right_total=sum(right_widths)+gap*max(0,len(right_widths)-1)
    right_start=width-12-right_total
    for title,text_width in titles:
        start=55+text_width+16 if title else 55
        if start+left_total+12<=right_start:
            return title,start,right_start,False
    # Break into two rows before allowing any overlap between groups.
    for title,text_width in titles:
        start=55+text_width+16 if title else 55
        if start+left_total+12<=width:
            return title,start,max(12,right_start),True
    return '',55,max(12,right_start),True

# The animation uses its own clipped child canvas; nothing painted in it can
# cover real toolbar buttons. A narrow toolbar simply removes the quote slot.
def toolbar_quote_slot(width,left_end,right_start,two_rows):
    start=left_end+8
    end=(width if two_rows else right_start)-12
    available=end-start
    return (start,available) if available>=110 else None


def quote_frame(elapsed,viewport,text_width,speed=BRAVO_QUOTE_SPEED,hold=BRAVO_QUOTE_HOLD):
    """Return text x, fade amount, and whether to advance to the next quote."""
    fade=.35
    pad=6
    overflow=max(0,text_width+2*pad-viewport)
    if overflow:
        start_hold=1.4
        travel=overflow/max(1.0,speed)
        rest=1.4
    else:
        start_hold=max(0.0,hold)
        travel=0.0
        rest=0.0
    scroll_start=fade+start_hold
    scroll_end=scroll_start+travel
    fade_out=scroll_end+rest
    end=fade_out+fade
    elapsed=max(0.0,elapsed)
    if elapsed>=end:
        return pad-overflow,0.0,True
    offset=min(overflow,max(0.0,elapsed-scroll_start)*max(1.0,speed))
    opacity=min(1.0,elapsed/fade,max(0.0,(end-elapsed)/fade))
    return pad-offset,opacity,False


def advance_quote_state(index,special,count,odds,draw=random.randrange):
    """Rare inserts never skip an ordinary quote or appear consecutively."""
    if not count:
        return 0,False
    if special:
        return index%count,False
    next_index=(index+1)%count
    return next_index, bool(odds>0 and draw(odds)==0)


def easter_egg_rgb(elapsed,letter):
    """A moving, softly saturated rainbow, bright against Deep Aero chrome."""
    hue=(letter*.034-elapsed*.16)%1.0
    rgb=colorsys.hsv_to_rgb(hue,.58,1.0)
    return '#'+''.join(f'{round(channel*255):02x}' for channel in rgb)


class BravoQuoteTicker(tk.Canvas):
    """A self-contained, clipped, low-cost rotating quote marquee."""
    HEIGHT=24

    def __init__(self,parent,stops):
        super().__init__(parent,width=1,height=self.HEIGHT,bg=CHROME,
                         highlightthickness=0,borderwidth=0,takefocus=0)
        self.stops=stops
        self.quote_font=tkfont.Font(root=parent,family='DejaVu Sans',size=10,slant='italic')
        self.rare_font=tkfont.Font(root=parent,family='DejaVu Sans',size=10,weight='bold')
        self.special=False;self.rainbow_items=[]
        self.quote_color='#a0d7df'
        self.quotes=shuffled_quote_cycle(toolbar_quote_entries())
        self.index=0;self.viewport=0;self.slot_geometry=None;self.job=None
        self.started=0.0;self.text_width=0;self.base_color=CHROME
        self.text_item=self.create_text(6,self.HEIGHT/2,anchor='w',font=self.quote_font,
                                        fill=self.quote_color,text='')

    def fit(self,width,cy,bar_height):
        slot=(width,cy,bar_height)
        if not self.quotes or slot==self.slot_geometry:return
        self.slot_geometry=slot
        previous=self.viewport
        self.viewport=width
        self.delete('quote_bg')
        top=cy-self.HEIGHT//2
        for y in range(self.HEIGHT):
            self.create_line(0,y,width,y,fill=gradient(self.stops,(top+y)/max(1,bar_height-1)),tags='quote_bg')
        self.tag_lower('quote_bg')
        self.base_color=gradient(self.stops,cy/max(1,bar_height-1))
        if not previous or previous!=width:
            self._start_quote()
        if self.job is None:
            self._tick()

    def _start_quote(self):
        self.delete('easter_egg');self.rainbow_items.clear()
        if self.special:
            phrase=VIBECODED_EASTER_EGG_TEXT
            self.text_width=self.rare_font.measure(phrase)
            self.itemconfigure(self.text_item,state='hidden',text='')
            for i,letter in enumerate(phrase):
                if letter.isspace():continue
                offset=self.rare_font.measure(phrase[:i])
                ident=self.create_text(6+offset,self.HEIGHT/2,anchor='w',font=self.rare_font,
                                       fill=self.base_color,text=letter,tags='easter_egg')
                self.rainbow_items.append((ident,offset,i))
        else:
            quote,author=self.quotes[self.index]
            phrase='“'+quote+'” — '+author
            self.text_width=self.quote_font.measure(phrase)
            self.itemconfigure(self.text_item,state='normal',text=phrase)
        self.started=time.monotonic()

    def _tick(self):
        self.job=None
        if not self.viewport or not self.quotes:return
        elapsed=time.monotonic()-self.started
        hold=VIBECODED_EASTER_EGG_HOLD if self.special else BRAVO_QUOTE_HOLD
        x,opacity,done=quote_frame(elapsed,self.viewport,self.text_width,BRAVO_QUOTE_SPEED,hold)
        if done:
            finished_normal=not self.special
            self.index,self.special=advance_quote_state(self.index,self.special,len(self.quotes),
                                                       VIBECODED_EASTER_EGG_ODDS)
            if finished_normal and self.index==0:
                self.quotes=shuffled_quote_cycle(self.quotes,previous=self.quotes[-1])
            self._start_quote()
            x,opacity,elapsed=6,0.0,0.0
        if self.special:
            for ident,offset,i in self.rainbow_items:
                self.coords(ident,x+offset,self.HEIGHT/2)
                self.itemconfigure(ident,fill=blend(self.base_color,easter_egg_rgb(elapsed,i),opacity))
        else:
            self.coords(self.text_item,x,self.HEIGHT/2)
            self.itemconfigure(self.text_item,fill=blend(self.base_color,self.quote_color,opacity))
        # The RGB letters exist only during the rare line; normal animation is unchanged.
        self.job=self.after(40,self._tick)

    def hide(self):
        self.viewport=0;self.slot_geometry=None
        if self.job is not None:
            self.after_cancel(self.job);self.job=None

    def destroy(self):
        self.hide()
        super().destroy()


class AeroBar(tk.Canvas):
    """Deep ocean gradient bar containing real native widgets."""
    def __init__(self,parent):
        super().__init__(parent,bg=CHROME,height=54,highlightthickness=0,borderwidth=0)
        self.left=[];self.right=[]
        self.title_font=tkfont.Font(root=parent,family='DejaVu Sans',size=15,weight='bold')
        self.bind('<Configure>',self.paint)
        self._stops=[(0,'#2b5064'),(.2,'#25485d'),(1,'#192e40')]
        self.quotes=BravoQuoteTicker(self,self._stops)
        self.quote_window=self.create_window(0,0,window=self.quotes,anchor='w',
                                             height=self.quotes.HEIGHT,state='hidden',tags='quote_window')
        self.after_idle(self.paint)
    def add(self,widget,side='left'):
        collection=self.left if side=='left' else self.right
        collection.append((widget,self.create_window(0,0,window=widget,anchor='w',tags='control')))
        self.after_idle(self.paint)
        return widget
    def paint(self,event=None):
        self.delete('chrome')
        w=max(1,self.winfo_width())
        if w<100:return
        choices=[(title,self.title_font.measure(title)) for title in ('DeckMacro Studio','Studio','')]
        left_widths=[widget.winfo_reqwidth() for widget,_ in self.left]
        right_widths=[widget.winfo_reqwidth() for widget,_ in self.right]
        title,left_x,right_x,two_rows=toolbar_geometry(w,choices,left_widths,right_widths)
        desired=92 if two_rows else 54
        if int(float(self.cget('height')))!=desired:self.configure(height=desired)
        h=desired
        for y in range(h):
            self.create_line(0,y,w,y,fill=gradient(self._stops,y/max(1,h-1)),tags='chrome')
        # Thin specular line stays above the text; never overlays controls.
        self.create_line(0,1,w,1,fill='#51798a',tags='chrome')
        self.create_line(0,h-1,w,h-1,fill='#102330',tags='chrome')
        cy=27 if not two_rows else 24
        self.create_oval(14,cy-15,46,cy+15,fill='#28799a',outline='#4e91ab',tags='chrome')
        for y in range(-13,14):
            half=int((13*13-y*y)**.5)
            self.create_line(30-half,cy+y,30+half,cy+y,
                fill=gradient([(0,'#a9dae4'),(.25,'#5cb5cc'),(1,'#1e668a')],(y+13)/26),tags='chrome')
        self.create_oval(21,cy-11,34,cy-6,fill='#b4e6ee',outline='',tags='chrome')
        self.create_text(30,cy+3,text='D',fill='#123d51',font=('DejaVu Sans',11,'bold'),tags='chrome')
        if title:
            self.create_text(55,cy,text=title,anchor='w',font=self.title_font,fill='#d4eef6',tags='chrome')
        x=left_x
        for widget,ident in self.left:
            self.coords(ident,x,cy);x+=widget.winfo_reqwidth()+5
        slot=toolbar_quote_slot(w,x-5,right_x,two_rows)
        if slot and self.quotes.quotes:
            quote_x,quote_width=slot
            self.coords(self.quote_window,quote_x,cy)
            self.itemconfigure(self.quote_window,width=quote_width,state='normal')
            self.quotes.fit(quote_width,cy,h)
        else:
            self.itemconfigure(self.quote_window,state='hidden')
            self.quotes.hide()
        # Existing right collection stores rightmost widget first.
        x=w-12
        for widget,ident in self.right:
            x-=widget.winfo_reqwidth();self.coords(ident,x,68 if two_rows else cy);x-=5
        self.tag_lower('chrome')
        self.tag_raise('control')

class Editor:
    def __init__(self,studio,path=None,source=STARTER):
        self.studio,self.path=studio,path
        self.saved=source
        self.highlight_job=None;self.gutter_job=None
        self.frame=ttk.Frame(studio.tabs)
        self.frame.rowconfigure(0,weight=1);self.frame.columnconfigure(1,weight=1)
        self.gutter=tk.Canvas(self.frame,width=52,bg=GUTTER,highlightthickness=0)
        self.text=text_widget(self.frame,undo=True,wrap='none',padx=8,pady=5,
                              tabs=('32p',),maxundo=300)
        self.vs=ttk.Scrollbar(self.frame,orient='vertical',command=self.text.yview)
        self.hs=ttk.Scrollbar(self.frame,orient='horizontal',command=self.text.xview)
        self.text.configure(yscrollcommand=self.scrolled,xscrollcommand=self.hs.set)
        self.gutter.grid(row=0,column=0,sticky='ns')
        self.text.grid(row=0,column=1,sticky='nsew');self.vs.grid(row=0,column=2,sticky='ns')
        self.hs.grid(row=1,column=1,sticky='ew')
        self.breakpoints=[]
        self.bp_serial=0;self.highlight_job=None;self.gutter_job=None
        self.text.insert('1.0',source);self.text.edit_reset();self.text.edit_modified(False)
        for tag,color in [('keyword','#c3a5ec'),('string','#a4d7af'),('comment','#88a2b4'),('number','#e5b67e'),('api','#83d0eb')]:
            self.text.tag_configure(tag,foreground=color)
        self.text.tag_configure('error_line',background='#532f40')
        self.text.tag_configure('execution',background='#274b3b')
        self.text.tag_configure('breakpoint',background='#3b2b3c')
        self.text.tag_raise('sel')
        self.text.bind('<<Modified>>',self.changed)
        self.text.bind('<Configure>',lambda e:self.redraw())
        self.text.bind('<KeyRelease>',self.key_release)
        self.text.bind('<ButtonRelease-1>',lambda e:(self.studio.hide_completion(),self.studio.update_position()))
        self.text.bind('<Return>',self.enter)
        self.text.bind('<Tab>',self.tab_key)
        self.text.bind('<Control-space>',lambda e:self.studio.show_completions(force=True) or 'break')
        self.text.bind('<Escape>',lambda e:self.studio.hide_completion() or 'break')
        self.text.bind('<Down>',lambda e:self.studio.choose_completion(1))
        self.text.bind('<Up>',lambda e:self.studio.choose_completion(-1))
        self.text.bind('<<Paste>>',self.paste)
        self.text.bind('<Control-v>',self.paste)
        self.gutter.bind('<Button-1>',self.toggle_breakpoint_at)
        self.gutter.bind('<MouseWheel>',lambda e:self.text.yview_scroll(-1 if e.delta>0 else 1,'units'))
        self.gutter.bind('<Button-4>',lambda e:self.text.yview_scroll(-2,'units'))
        self.gutter.bind('<Button-5>',lambda e:self.text.yview_scroll(2,'units'))
        self.highlight();self.redraw()
    def content(self):return self.text.get('1.0','end-1c')
    def dirty(self):return self.content()!=self.saved
    def title(self):return (self.path.name if self.path else 'Untitled.py')+(' •' if self.dirty() else '')
    def is_python(self):return self.path is None or self.path.suffix.lower()=='.py'
    def scrolled(self,a,b):
        self.vs.set(a,b);self.redraw()
    def redraw(self):
        if self.gutter_job is None:self.gutter_job=self.frame.after_idle(self.draw_gutter)
    def draw_gutter(self):
        self.gutter_job=None
        self.gutter.delete('all')
        line=self.text.index('@0,0')
        line=f'{line.split(".")[0]}.0';bp=self.breakpoint_lines()
        while True:
            info=self.text.dlineinfo(line)
            if info is None:break
            number=int(line.split('.')[0]);y=info[1]+info[3]/2
            self.gutter.create_text(46,y,text=str(number),anchor='e',fill=FG if number==int(self.text.index('insert').split('.')[0]) else MUTED,font=('DejaVu Sans Mono',9))
            if number in bp:self.gutter.create_oval(7,y-4,15,y+4,fill=RED,outline='')
            nxt=self.text.index(line+'+1line')
            if nxt==line or self.text.compare(nxt,'>=','end'):break
            line=nxt
    def breakpoint_lines(self):
        result=set()
        for mark in self.breakpoints:
            result.add(int(self.text.index(mark).split('.')[0]))
        return result
    def toggle_breakpoint_at(self,event):
        line=int(self.text.index(f'@0,{event.y}').split('.')[0])
        self.toggle_breakpoint(line)
    def toggle_breakpoint(self,line):
        for mark in list(self.breakpoints):
            if int(self.text.index(mark).split('.')[0])==line:
                self.text.mark_unset(mark);self.breakpoints.remove(mark);self.decorate_breakpoints();return
        self.bp_serial+=1;mark=f'breakpoint_{self.bp_serial}'
        self.text.mark_set(mark,f'{line}.0');self.text.mark_gravity(mark,'right');self.breakpoints.append(mark);self.decorate_breakpoints()
    def decorate_breakpoints(self):
        self.text.tag_remove('breakpoint','1.0','end')
        for line in self.breakpoint_lines():self.text.tag_add('breakpoint',f'{line}.0',f'{line}.end+1c')
        self.text.tag_raise('execution');self.text.tag_raise('error_line');self.text.tag_raise('sel');self.redraw()
    def changed(self,event=None):
        if not self.text.edit_modified():return
        self.text.edit_modified(False)
        self.text.tag_remove('error_line','1.0','end')
        self.studio.update_tab(self)
        if self.highlight_job is not None:self.frame.after_cancel(self.highlight_job)
        self.highlight_job=self.frame.after(120,self.highlight)
        self.decorate_breakpoints()
    def highlight(self):
        self.highlight_job=None
        for tag in ('keyword','string','comment','number','api'):self.text.tag_remove(tag,'1.0','end')
        if not self.is_python():return
        try:
            for t in tokenize.generate_tokens(io.StringIO(self.content()).readline):
                tag={tokenize.STRING:'string',tokenize.COMMENT:'comment',tokenize.NUMBER:'number'}.get(t.type)
                if t.type==tokenize.NAME:
                    if keyword.iskeyword(t.string):tag='keyword'
                    elif t.string=='dm':tag='api'
                if tag:self.text.tag_add(tag,f'{t.start[0]}.{t.start[1]}',f'{t.end[0]}.{t.end[1]}')
        except (tokenize.TokenError,IndentationError,SyntaxError):pass
    def key_release(self,event):
        self.redraw();self.studio.update_position()
        if event.keysym not in ('Up','Down','Return','Tab','Escape','Control_L','Control_R') and self.is_python():
            self.studio.show_completions()
    def enter(self,event):
        if self.studio.completion is not None:
            self.studio.accept_completion();return 'break'
        prefix=self.text.get('insert linestart','insert')
        self.replace_selection('\n'+next_indent(prefix));return 'break'
    def tab_key(self,event):
        if self.studio.completion is not None:self.studio.accept_completion()
        else:self.replace_selection('    ')
        return 'break'
    def replace_selection(self,value):
        if self.text.tag_ranges('sel'):
            self.text.delete('sel.first','sel.last')
        self.text.insert('insert',value);self.text.edit_separator()
    def paste(self,event=None):
        try:value=self.text.clipboard_get()
        except tk.TclError:return 'break'
        self.studio.hide_completion();self.replace_selection(clean_paste(value));return 'break'
    def jump(self,line,tag=None,column=0):
        self.text.mark_set('insert',f'{max(1,line)}.{max(0,column)}')
        if tag:
            self.text.tag_remove(tag,'1.0','end');self.text.tag_add(tag,f'{line}.0',f'{line}.end+1c')
            self.text.tag_raise(tag);self.text.tag_raise('sel')
        self.text.see('insert');self.text.focus_set();self.redraw()
    def destroy(self):
        for ident in (self.highlight_job,self.gutter_job):
            if ident:
                try:self.frame.after_cancel(ident)
                except tk.TclError:pass
        self.frame.destroy()

class StudioEmergencyMonitor:
    """Optional, passive global emergency chord even when Studio has no runner.

    The existing evdev listener filters virtual devices. This adapter ignores
    ordinary Run/Record/Stop/activity events and only posts emergency requests.
    No worker thread makes Tk calls. Preview works without evdev or permissions.
    """
    def __init__(self):
        from deckmacro_hotkeys import Listener, DEFAULTS
        self.shutdown=threading.Event();self.emergency=threading.Event()
        self.available=threading.Event();self.requests=queue.Queue(maxsize=1)
        self.device_revision=0;self.hotkey_settings=DEFAULTS.copy()
        self.messages=self  # discard Listener's non-emergency activity messages
        class EmergencyOnlyListener(Listener):
            def publish(listener,keyboard,mouse,codes):
                listener.keyboard,listener.mouse,listener.available_codes=keyboard,mouse,codes
                if keyboard:listener.app.available.set()
                else:listener.app.available.clear()
            def dispatch(listener,command):
                if command=='emergency':
                    try:listener.app.requests.put_nowait(True)
                    except queue.Full:pass
        self.listener=EmergencyOnlyListener(self)
        self.thread=threading.Thread(target=self.listener.watch,name='Studio emergency shortcut',daemon=True)
    def put(self,message):
        pass
    def start(self):
        self.thread.start()
    def consume(self):
        try:self.requests.get_nowait();return True
        except queue.Empty:return False
    def close(self):
        self.shutdown.set()
        if self.thread.is_alive():self.thread.join(timeout=.35)
        self.available.clear()


class Studio:
    def __init__(self,root):
        self.root=root;theme(root)
        root.title('DeckMacro Studio');root.geometry('1280x780');root.minsize(900,570)
        self.project=None;self.editors={};self.tree_paths={}
        self.api_nodes={};self.api_folder_labels={};self.api_search_active=False
        self.api_saved_open=set();self.api_saved_selection=None
        self.native_ids=sorted(NATIVE_HELP);self.native_visible=[];self.native_specs={}
        self.process=None;self.channel=None;self.messages=queue.Queue(maxsize=500);self.paused=False;self.closing=False
        self.stop_pending_proc=None;self.emergency_pending=False;self.close_prompt_active=False;self.destroyed=False
        self.emergency_monitor=None
        self.completion=None;self.completion_entries=[];self.completion_editor=None;self.completion_list=None
        self.last_debug_path=None;self.debug_run=False
        self.status=tk.StringVar(value='Ready');self.position=tk.StringVar(value='Ln 1, Col 1')
        self.emergency_status=tk.StringVar(value='Emergency: focused only')
        self.mode=tk.StringVar(value='Preview')
        self.build_menu()
        head=AeroBar(root);head.pack(fill='x')
        for title,cmd in [('New',self.new),('Open',self.open),('Save',self.save),('Check',self.check)]:
            head.add(ttk.Button(head,text=title,command=cmd,width=max(4,len(title))))
        self.stop_button=head.add(ttk.Button(head,text='Stop',width=5,style='Stop.TButton',command=self.stop,state='disabled'),'right')
        self.debug_button=head.add(ttk.Button(head,text='Debug',width=6,command=lambda:self.run(True)),'right')
        self.run_button=head.add(ttk.Button(head,text='Run',width=5,style='Accent.TButton',command=self.run),'right')
        self.mode_widget=head.add(ttk.Combobox(head,textvariable=self.mode,values=('Preview','Live'),state='readonly',width=9),'right')
        views=ttk.Frame(root,style='Chrome.TFrame',padding=(10,3));views.pack(fill='x',pady=(0,4))
        self.project_toggle=ttk.Button(views,text='Project ▾',style='Tool.TButton',command=lambda:self.toggle_panel('project'))
        self.project_toggle.pack(side='left',padx=(0,4))
        self.inspector_toggle=ttk.Button(views,text='Inspector ▾',style='Tool.TButton',command=lambda:self.toggle_panel('inspector'))
        self.inspector_toggle.pack(side='left',padx=4)
        self.output_toggle=ttk.Button(views,text='Output ▾',style='Tool.TButton',command=lambda:self.toggle_panel('output'))
        self.output_toggle.pack(side='left',padx=4)
        self.continue_btn=ttk.Button(views,text='Continue',style='Accent.TButton',state='disabled',command=lambda:self.debug_command('continue'))
        self.step_btn=ttk.Button(views,text='Step',state='disabled',command=lambda:self.debug_command('step'))
        ttk.Button(views,text='Close tab',style='Tool.TButton',command=self.close_tab).pack(side='right',padx=4)
        self.outer=ttk.Panedwindow(root,orient='vertical');self.outer.pack(fill='both',expand=True,padx=8,pady=(0,5))
        self.top=ttk.Panedwindow(self.outer,orient='horizontal')
        self.bottom=ttk.Frame(self.outer);self.outer.add(self.top,weight=1);self.outer.add(self.bottom,weight=0)
        self.project_panel=ttk.Frame(self.top,padding=7,width=205)
        self.middle=ttk.Frame(self.top)
        self.inspector_panel=ttk.Frame(self.top,padding=7,width=305)
        self.project_panel.pack_propagate(False);self.inspector_panel.pack_propagate(False)
        self.top.add(self.project_panel,weight=0);self.top.add(self.middle,weight=1);self.top.add(self.inspector_panel,weight=0)
        project,middle,right,bottom=self.project_panel,self.middle,self.inspector_panel,self.bottom
        self.panel_visible={'project':True,'inspector':True,'output':True}
        self._panel_reset_job=None
        self.project_label=tk.StringVar(value='No project folder')
        ttk.Label(project,text='Project files',style='Section.TLabel').pack(anchor='w',pady=(0,4))
        ttk.Label(project,textvariable=self.project_label,style='Muted.TLabel',wraplength=190).pack(anchor='w',pady=(0,4))
        row=ttk.Frame(project);row.pack(fill='x',pady=(0,5))
        ttk.Button(row,text='Open folder',style='Tool.TButton',command=self.open_project).pack(side='left')
        ttk.Button(row,text='↻',style='Tool.TButton',width=3,command=self.refresh_tree).pack(side='right')
        self.tree=ttk.Treeview(project,show='tree',height=8,selectmode='browse')
        pscroll=ttk.Scrollbar(project,orient='vertical',command=self.tree.yview);self.tree.configure(yscrollcommand=pscroll.set)
        pscroll.pack(side='right',fill='y');self.tree.pack(fill='both',expand=True)
        self.tree.bind('<<TreeviewOpen>>',self.expand_tree);self.tree.bind('<Double-1>',self.open_tree_file)
        self.tabs=ttk.Notebook(middle);self.tabs.pack(fill='both',expand=True)
        self.tabs.bind('<<NotebookTabChanged>>',self.tab_changed)
        self.side_tabs=ttk.Notebook(right);self.side_tabs.pack(fill='both',expand=True)
        api=ttk.Frame(self.side_tabs,padding=5);modules=ttk.Frame(self.side_tabs,padding=5);native=ttk.Frame(self.side_tabs,padding=5);variables=ttk.Frame(self.side_tabs,padding=5)
        self.side_tabs.add(api,text='API');self.side_tabs.add(modules,text='Modules');self.side_tabs.add(native,text='Native');self.side_tabs.add(variables,text='Debug')
        self.vars_tab=variables
        self.query=tk.StringVar();self.query.trace_add('write',lambda *_:self.update_api())
        ttk.Label(api,text='Search API',style='Muted.TLabel').pack(anchor='w',pady=(0,3))
        ttk.Entry(api,textvariable=self.query).pack(fill='x',pady=(0,5))
        api_list_frame=ttk.Frame(api);api_list_frame.pack(fill='both',expand=True)
        self.api_list=ttk.Treeview(api_list_frame,show='tree',height=9,selectmode='browse')
        self.api_list.column('#0',width=205,minwidth=100,stretch=True)
        self.api_list.tag_configure('api_folder',foreground='#a1d5e6',font=('DejaVu Sans',10,'bold'))
        self.api_list.tag_configure('api_basics',foreground=GREEN,font=('DejaVu Sans',10,'bold'))
        api_scroll=ttk.Scrollbar(api_list_frame,orient='vertical',command=self.api_list.yview)
        self.api_list.configure(yscrollcommand=api_scroll.set);api_scroll.pack(side='right',fill='y')
        self.api_list.pack(fill='both',expand=True)
        self.api_list.bind('<<TreeviewSelect>>',self.show_api)
        self.api_list.bind('<Double-1>',self.activate_api)
        self.api_list.bind('<Return>',self.activate_api)
        self.api_list.bind('<KP_Enter>',self.activate_api)
        detail_frame=ttk.Frame(api);detail_frame.pack(fill='x',pady=(6,4))
        self.api_detail=text_widget(detail_frame,height=8,width=22,wrap='word',padx=7,pady=6)
        detail_scroll=ttk.Scrollbar(detail_frame,orient='vertical',command=self.api_detail.yview)
        self.api_detail.configure(yscrollcommand=detail_scroll.set);detail_scroll.pack(side='right',fill='y')
        self.api_detail.pack(fill='both',expand=True)
        self.api_detail.tag_configure('bravo_heading',foreground=GREEN,font=('DejaVu Sans',10,'bold'),spacing1=5,spacing3=5)
        self.api_detail.tag_configure('api_category_heading',foreground='#a1d5e6',font=('DejaVu Sans',11,'bold'),spacing3=4)
        self.api_detail.configure(state='disabled')
        self.api_insert_button=ttk.Button(api,text='Insert example',command=self.insert_api,state='disabled')
        self.api_insert_button.pack(fill='x')
        module_frame=ttk.Frame(modules);module_frame.pack(fill='both',expand=True)
        self.module_list=list_widget(module_frame,height=10,width=22)
        module_scroll=ttk.Scrollbar(module_frame,orient='vertical',command=self.module_list.yview)
        self.module_list.configure(yscrollcommand=module_scroll.set);module_scroll.pack(side='right',fill='y')
        self.module_list.pack(fill='both',expand=True)
        self.module_list.bind('<Double-1>',lambda e:self.insert_module())
        ttk.Button(modules,text='Refresh modules',command=self.refresh_modules).pack(fill='x',pady=4)
        ttk.Button(modules,text='Insert call',command=self.insert_module).pack(fill='x')
        ttk.Label(native,text='Native action IDs',style='Section.TLabel').pack(anchor='w',pady=(0,3))
        self.native_query=tk.StringVar()
        ttk.Entry(native,textvariable=self.native_query).pack(fill='x',pady=(0,4))
        self.native_query.trace_add('write',lambda *_:self.update_native())
        native_list_frame=ttk.Frame(native);native_list_frame.pack(fill='both',expand=True)
        self.native_list=list_widget(native_list_frame,height=7,width=18)
        nscroll=ttk.Scrollbar(native_list_frame,orient='vertical',command=self.native_list.yview)
        self.native_list.configure(yscrollcommand=nscroll.set);nscroll.pack(side='right',fill='y')
        self.native_list.pack(fill='both',expand=True)
        self.native_list.bind('<<ListboxSelect>>',self.show_native)
        self.native_list.bind('<Double-1>',lambda e:self.insert_native())
        native_detail_frame=ttk.Frame(native);native_detail_frame.pack(fill='x',pady=(6,4))
        self.native_detail=text_widget(native_detail_frame,height=8,width=18,wrap='word',padx=7,pady=6)
        ndscroll=ttk.Scrollbar(native_detail_frame,orient='vertical',command=self.native_detail.yview)
        self.native_detail.configure(yscrollcommand=ndscroll.set);ndscroll.pack(side='right',fill='y')
        self.native_detail.pack(fill='both',expand=True);self.native_detail.configure(state='disabled')
        self.native_detail.tag_configure('bravo_heading',foreground=GREEN,font=('DejaVu Sans',10,'bold'),spacing1=5,spacing3=5)
        ttk.Button(native,text='Insert example',command=self.insert_native).pack(fill='x')
        ttk.Button(native,text='Discover installed actions',style='Tool.TButton',command=self.discover_native).pack(fill='x',pady=(4,0))
        ttk.Label(variables,text='Variables',style='Section.TLabel').pack(anchor='w',pady=(1,4))
        self.var_tree=ttk.Treeview(variables,columns=('value',),show='tree headings',height=10)
        self.var_tree.heading('#0',text='Name');self.var_tree.heading('value',text='Value')
        self.var_tree.column('#0',width=85,minwidth=55);self.var_tree.column('value',width=135,minwidth=70)
        self.var_tree.pack(fill='both',expand=True)
        ttk.Label(variables,text='Call stack',style='Muted.TLabel').pack(anchor='w',pady=(6,2))
        self.stack=list_widget(variables,height=4,width=22);self.stack.pack(fill='x')
        console_header=ttk.Frame(bottom,style='Chrome.TFrame',padding=(8,3));console_header.pack(fill='x')
        ttk.Label(console_header,text='Output',style='Chrome.TLabel',font=('DejaVu Sans',10,'bold')).pack(side='left')
        ttk.Button(console_header,text='Clear',style='Tool.TButton',command=lambda:self.output('',clear=True)).pack(side='right')
        console_frame=ttk.Frame(bottom);console_frame.pack(fill='both',expand=True)
        self.console=text_widget(console_frame,height=6,wrap='word',padx=8,pady=5,state='disabled')
        sb=ttk.Scrollbar(console_frame,orient='vertical',command=self.console.yview);self.console.configure(yscrollcommand=sb.set)
        sb.pack(side='right',fill='y');self.console.pack(fill='both',expand=True)
        self.console.bind('<Double-1>',self.traceback_jump)
        foot=ttk.Frame(root,style='Chrome.TFrame',padding=(10,5));foot.pack(fill='x')
        ttk.Label(foot,textvariable=self.status,style='Chrome.TLabel').pack(side='left')
        ttk.Label(foot,textvariable=self.position,style='Chrome.TLabel').pack(side='right')
        ttk.Label(foot,textvariable=self.emergency_status,style='Chrome.TLabel').pack(side='right',padx=12)
        root.protocol('WM_DELETE_WINDOW',self.close)
        for key,fn in [('<Control-n>',self.new),('<Control-o>',self.open),('<Control-s>',self.save),
                       ('<Control-w>',self.close_tab),('<F5>',self.run),('<F6>',lambda:self.run(True)),
                       ('<F10>',lambda:self.debug_command('step')),('<F11>',self.toggle_breakpoint),('<F12>',self.stop),
                       ('<Control-Shift-F11>',self.emergency_exit)]:
            root.bind(key,lambda event,fn=fn:(fn(),'break')[1])
        self.update_api();self.update_native();self.refresh_modules();self.new()
        self._panel_reset_job=self.root.after(120,self.reset_panel_sizes)
        try:
            monitor=StudioEmergencyMonitor();monitor.start();self.emergency_monitor=monitor
        except Exception:
            # No evdev/access in Preview is supported; focused fallback still works.
            self.emergency_monitor=None
        root.after(70,self.poll)

    def build_menu(self):
        menu=tk.Menu(self.root)
        for title,items in [('File',[('New script',self.new),('Open file…',self.open),('Open project…',self.open_project),('Save',self.save),('Save as…',lambda:self.save(as_new=True)),('Close tab',self.close_tab)]),
                            ('Edit',[('Find…',self.find),('Go to line…',self.go_to_line),('Toggle breakpoint',self.toggle_breakpoint)]),
                            ('View',[('Toggle project files',lambda:self.toggle_panel('project')),('Toggle inspector',lambda:self.toggle_panel('inspector')),('Toggle output',lambda:self.toggle_panel('output')),('Reset panel sizes',self.reset_panel_sizes)]),
                            ('Run',[('Run',self.run),('Debug',lambda:self.run(True)),('Stop',self.stop),('Emergency exit (Ctrl+Shift+F11)',self.emergency_exit),('Check syntax',self.check)]),
                            ('Tools',[('Pick screen pixel…',self.pick_pixel),('Capture PNG reference…',self.pick_image),('Key name tester…',self.key_tester)])]:
            sub=tk.Menu(menu,tearoff=False)
            for label,cmd in items:sub.add_command(label=label,command=cmd)
            menu.add_cascade(label=title,menu=sub)
        self.root.configure(menu=menu)

    def reset_panel_sizes(self):
        self._panel_reset_job=None
        self.root.update_idletasks()
        width=self.top.winfo_width();height=self.outer.winfo_height()
        if self.panel_visible['project'] and len(self.top.panes())>1:
            self.top.sashpos(0,min(210,max(165,int(width*.17))))
        if self.panel_visible['inspector'] and len(self.top.panes())>1:
            right=min(310,max(235,int(width*.23)))
            self.top.sashpos(len(self.top.panes())-2,max(400,width-right-6))
        if self.panel_visible['output'] and len(self.outer.panes())>1:
            self.outer.sashpos(0,max(220,height-min(180,max(115,int(height*.22)))))
    def toggle_panel(self,panel):
        visible=self.panel_visible[panel]
        if panel=='project':
            if visible:self.top.forget(self.project_panel)
            else:self.top.insert(0,self.project_panel,weight=0)
            button=self.project_toggle;title='Project'
        elif panel=='inspector':
            if visible:self.top.forget(self.inspector_panel)
            else:self.top.add(self.inspector_panel,weight=0)
            button=self.inspector_toggle;title='Inspector'
        else:
            if visible:self.outer.forget(self.bottom)
            else:self.outer.add(self.bottom,weight=0)
            button=self.output_toggle;title='Output'
        self.panel_visible[panel]=not visible
        button.configure(text=title+(' ▾' if not visible else ' ▸'))
        if self._panel_reset_job is not None:
            self.root.after_cancel(self._panel_reset_job)
        self._panel_reset_job=self.root.after_idle(self.reset_panel_sizes)

    def current(self):
        try:return self.editors.get(self.tabs.select())
        except tk.TclError:return None
    def update_tab(self,editor):
        if str(editor.frame) in self.editors:self.tabs.tab(editor.frame,text=editor.title())
        self.update_position()
    def update_position(self):
        editor=self.current()
        if editor:
            line,col=editor.text.index('insert').split('.');self.position.set(f'Ln {line}, Col {int(col)+1}')
    def tab_changed(self,event=None):
        self.hide_completion();self.update_position()
        editor=self.current()
        if editor:editor.redraw()
    def create_tab(self,path=None,source=STARTER):
        editor=Editor(self,path,source);self.editors[str(editor.frame)]=editor
        self.tabs.add(editor.frame,text=editor.title());self.tabs.select(editor.frame)
        editor.text.focus_set();self.update_position();return editor
    def new(self):self.create_tab()
    def open(self):
        path=filedialog.askopenfilename(parent=self.root,initialdir=str(self.project or Path.home()),
                                        filetypes=[('Python and text','*.py *.json *.txt *.md'),('All files','*')])
        if path:self.open_path(Path(path))
    def open_path(self,path):
        path=Path(path).resolve()
        for editor in self.editors.values():
            if editor.path==path:self.tabs.select(editor.frame);return editor
        try:
            if path.stat().st_size>MAX_TEXT:raise ValueError('File exceeds the 2 MB editor limit.')
            if path.suffix.lower() not in ('.py','.json','.txt','.md','.toml','.ini','.yaml','.yml','.csv'):
                raise ValueError('This is not a supported text file. Assets can be accessed from the project folder.')
            return self.create_tab(path,path.read_text(encoding='utf-8'))
        except Exception as exc:messagebox.showerror('Open file',str(exc),parent=self.root);return None
    def save(self,editor=None,as_new=False):
        editor=editor or self.current()
        if not editor:return False
        path=editor.path
        if path is None or as_new:
            name=filedialog.asksaveasfilename(parent=self.root,initialdir=str(self.project or Path.home()),defaultextension='.py',
                filetypes=[('Python','*.py'),('All files','*')])
            if not name:return False
            path=Path(name).resolve()
        if any(e is not editor and e.path==path for e in self.editors.values()):
            messagebox.showerror('Save','That file is already open in another tab.',parent=self.root);return False
        try:
            text=editor.content();path.write_text(text,encoding='utf-8')
            editor.path=path;editor.saved=text;self.update_tab(editor);self.status.set('Saved '+path.name)
            if self.project:self.refresh_tree()
            return True
        except Exception as exc:messagebox.showerror('Save',str(exc),parent=self.root);return False
    def confirm(self,e):
        if not e.dirty():return True
        answer=messagebox.askyesnocancel('Unsaved script',f'Save changes to {e.title()}?',parent=self.root)
        return False if answer is None else self.save(e) if answer else True
    def close_tab(self):
        e=self.current()
        if e is None or not self.confirm(e):return
        self.hide_completion();self.tabs.forget(e.frame);self.editors.pop(str(e.frame));e.destroy()
        if not self.editors:self.new()
    def open_project(self):
        name=filedialog.askdirectory(parent=self.root,initialdir=str(self.project or Path.home()))
        if name:self.project=Path(name).resolve();self.project_label.set(self.project.name);self.refresh_tree()
    def refresh_tree(self):
        if not self.project:return
        self.tree.delete(*self.tree.get_children());self.tree_paths.clear();self.populate_tree('',self.project)
    def populate_tree(self,parent,path):
        try:items=sorted(os.scandir(path),key=lambda x:(not x.is_dir(follow_symlinks=False),x.name.casefold()))
        except OSError:return
        for entry in items[:1000]:
            if entry.name in SKIP or entry.name.startswith('.'):continue
            p=Path(entry.path)
            isdir=entry.is_dir(follow_symlinks=False)
            ident=self.tree.insert(parent,'end',text=('▸ ' if isdir else '  ')+entry.name)
            self.tree_paths[ident]=p
            if isdir:self.tree.insert(ident,'end',text='…')
    def expand_tree(self,event=None):
        ident=self.tree.focus();path=self.tree_paths.get(ident)
        if path and path.is_dir() and not path.is_symlink():
            children=self.tree.get_children(ident)
            if len(children)==1 and children[0] not in self.tree_paths:
                self.tree.delete(children[0]);self.populate_tree(ident,path)
    def open_tree_file(self,event=None):
        path=self.tree_paths.get(self.tree.focus())
        if path and path.is_file():self.open_path(path)

    def update_api(self):
        tree=self.api_list
        query=self.query.get();searching=bool(query.strip())
        roots=tree.get_children('')
        selection=tree.selection()
        selected=selection[0] if selection else None
        opened={iid for iid in roots if tree.item(iid,'open')}
        if searching and not self.api_search_active:
            self.api_saved_open=opened
            self.api_saved_selection=selected
        elif not searching and self.api_search_active:
            opened=self.api_saved_open
            selected=self.api_saved_selection
        self.api_search_active=searching
        if roots:tree.delete(*roots)
        self.api_nodes={};self.api_folder_labels={}
        first=None
        for folder,entries in api_folders(query):
            # Stable IDs preserve selection and expansion after search is cleared.
            parent='folder:'+folder
            self.api_folder_labels[parent]=folder
            tree.insert('','end',iid=parent,text=folder,open=searching or parent in opened,
                        tags=('api_basics' if folder==BASICS_FOLDER else 'api_folder',))
            for entry in entries:
                iid=parent+'/'+entry.name
                tree.insert(parent,'end',iid=iid,text=entry.name)
                self.api_nodes[iid]=entry
                if first is None:first=iid
        # No function selected in the compact initial view. During search show
        # the selected match, or the first matching command.
        direct_folder=next((iid for iid,label in self.api_folder_labels.items()
                            if label.casefold().rstrip('.')==query.strip().casefold().rstrip('.')),None) if searching else None
        if direct_folder:
            tree.selection_set(direct_folder);tree.focus(direct_folder);tree.see(direct_folder)
        elif selected and tree.exists(selected) and (not searching or selected in self.api_nodes):
            tree.selection_set(selected);tree.focus(selected);tree.see(selected)
        elif searching and first:
            tree.selection_set(first);tree.focus(first);tree.see(first)
        self.show_api()

    def detail(self,text):
        self.api_detail.configure(state='normal');self.api_detail.delete('1.0','end')
        self.api_detail.insert('1.0',text)
        if text.split('\n',1)[0] in API_FOLDER_HELP:
            self.api_detail.tag_add('api_category_heading','1.0','1.end')
        heading_pos=self.api_detail.search(BRAVO_HEADING,'1.0','end')
        if heading_pos:
            self.api_detail.tag_add('bravo_heading',heading_pos,f'{heading_pos}+{len(BRAVO_HEADING)}c')
        self.api_detail.configure(state='disabled')
        self.api_detail.yview_moveto(0)
    def selected_api(self):
        selected=self.api_list.selection()
        return self.api_nodes.get(selected[0]) if selected else None
    def show_api(self,event=None):
        entry=self.selected_api()
        self.api_insert_button.configure(state='normal' if entry else 'disabled')
        if entry:self.detail(api_detail_text(entry))
        else:
            selected=self.api_list.selection()
            folder=self.api_folder_labels.get(selected[0]) if selected else None
            if folder:self.detail(api_folder_detail_text(folder))
            elif not self.api_folder_labels:self.detail('No matching API commands.')
            else:self.detail('')
    def activate_api(self,event):
        tree=self.api_list
        # Mouse double-click inserts only on a command, not a folder; Tk's
        # Treeview class binding handles normal folder expansion.
        mouse=event.type==tk.EventType.ButtonPress
        if mouse:
            iid=tree.identify_row(event.y)
            if not iid:return 'break'
        else:
            selection=tree.selection()
            iid=selection[0] if selection else ''
        if iid in self.api_nodes:
            tree.selection_set(iid);self.insert_api();return 'break'
        if not mouse and iid in self.api_folder_labels:
            tree.item(iid,open=not tree.item(iid,'open'));return 'break'
        return None
    def insert_text(self,text):
        e=self.current()
        if not e:return
        prefix=e.text.get('insert linestart','insert')
        indent=prefix[:len(prefix)-len(prefix.lstrip())]
        e.replace_selection(text.replace('\n','\n'+indent));e.text.focus_set()
    def insert_api(self):
        entry=self.selected_api()
        if entry:self.insert_text(entry.example)
    def refresh_modules(self):
        self.module_list.delete(0,'end')
        try:
            from deckmacro_library import MacroLibrary
            for name in MacroLibrary().names():self.module_list.insert('end',name)
        except Exception as exc:
            self.module_list.insert('end','Library unavailable');self.status.set('Module library needs the DeckMacro runtime')
    def insert_module(self):
        selected=self.module_list.curselection()
        if selected:
            name=self.module_list.get(selected[0])
            if name!='Library unavailable':self.insert_text(f'dm.run_macro({name!r})')

    def update_native(self):
        query=self.native_query.get().casefold().strip()
        self.native_visible=[name for name in self.native_ids if not query or query in (name+' '+NATIVE_HELP.get(name,('','',''))[0]).casefold()]
        self.native_list.delete(0,'end')
        for name in self.native_visible:self.native_list.insert('end',name)
        if self.native_visible:self.native_list.selection_set(0)
        self.show_native()
    def selected_native(self):
        selection=self.native_list.curselection()
        return self.native_visible[selection[0]] if selection else None
    def show_native(self,event=None):
        name=self.selected_native()
        text=''
        if name in NATIVE_HELP:
            description,example,bravo=NATIVE_HELP[name]
            text=name+'\n\n'+description+'\n\n'+example+'\n\n'+BRAVO_HEADING+'\n'+bravo
        elif name:
            spec=self.native_specs.get(name)
            label=getattr(spec,'label',None) or name
            text=f'{name}\n{label}\n\nPlugin-defined native action. Use dm.action({name!r}, **parameters) with the documented plugin schema, or create a visual macro containing it. The schema is not inferred automatically.'
        self.native_detail.configure(state='normal')
        self.native_detail.delete('1.0','end');self.native_detail.insert('1.0',text)
        pos=self.native_detail.search(BRAVO_HEADING,'1.0','end')
        if pos:self.native_detail.tag_add('bravo_heading',pos,f'{pos}+{len(BRAVO_HEADING)}c')
        self.native_detail.configure(state='disabled');self.native_detail.yview_moveto(0)
    def insert_native(self):
        name=self.selected_native()
        if name in NATIVE_HELP:self.insert_text(NATIVE_HELP[name][1])
        elif name:self.status.set('Plugin action: consult its parameter schema before calling.')
    def discover_native(self):
        if self.process is not None:
            messagebox.showinfo('Native actions','Stop the running script before discovering plugins.',parent=self.root);return
        if not messagebox.askyesno('Discover trusted plugins','This imports installed DeckMacro action plugins into Studio. Only use trusted plugins. Continue?',parent=self.root):return
        try:
            from deckmacro_api import Registry
            registry=Registry.load()
            self.native_specs=dict(registry.actions)
            self.native_ids=sorted(registry.actions)
            self.update_native()
            self.status.set(f'{len(self.native_ids)} native actions registered'+(f' · {len(registry.errors)} plugin warnings' if registry.errors else ''))
            if registry.errors:self.output('\n'.join(registry.errors)+'\n')
        except Exception as exc:messagebox.showerror('Discover actions',str(exc),parent=self.root)

    def hide_completion(self):
        if self.completion is not None:
            try:self.completion.destroy()
            except tk.TclError:pass
        self.completion=None;self.completion_list=None
        self.completion_entries=[];self.completion_editor=None
    def show_completions(self,force=False):
        editor=self.current()
        if editor is None or not editor.is_python():return
        prefix=completion_prefix(editor.text.get('insert linestart','insert'))
        entries=completions(prefix) if prefix is not None else []
        if not entries or (not force and prefix in BY_NAME and len(entries)==1):
            self.hide_completion();return
        bounds=editor.text.bbox('insert')
        if bounds is None:return
        self.hide_completion();self.completion_editor=editor;self.completion_entries=entries[:12]
        pop=tk.Toplevel(self.root);self.completion=pop;pop.overrideredirect(True)
        x=editor.text.winfo_rootx()+bounds[0];y=editor.text.winfo_rooty()+bounds[1]+bounds[3]
        x=min(x,max(0,pop.winfo_screenwidth()-300));y=min(y,max(0,pop.winfo_screenheight()-220))
        pop.geometry(f'+{x}+{y}');self.completion_list=list_widget(pop,height=min(7,len(entries)),width=34)
        self.completion_list.pack(fill='both',expand=True)
        for item in self.completion_entries:self.completion_list.insert('end',item.name+'  ·  '+item.group)
        self.completion_list.selection_set(0)
        self.completion_list.bind('<Double-1>',lambda e:self.accept_completion())
        self.completion_list.bind('<Return>',lambda e:self.accept_completion())
        self.status.set('Tab or Enter to complete • ↑/↓ to choose')
    def choose_completion(self,direction):
        if self.completion is None:return None
        lb=self.completion_list;old=lb.curselection()
        i=max(0,min(len(self.completion_entries)-1,(old[0] if old else 0)+direction))
        lb.selection_clear(0,'end');lb.selection_set(i);lb.see(i);return 'break'
    def accept_completion(self):
        lb=self.completion_list;editor=self.completion_editor
        if lb is None or editor is None:return
        selected=lb.curselection()
        if not selected:return
        item=self.completion_entries[selected[0]]
        prefix=completion_prefix(editor.text.get('insert linestart','insert'))
        self.hide_completion()
        if prefix is None:return
        if prefix:editor.text.delete(f'insert-{len(prefix)}c','insert')
        editor.text.insert('insert',item.name+'()')
        if not item.signature.endswith('()'):editor.text.mark_set('insert','insert-1c')
        editor.text.focus_set()
        self.detail(api_detail_text(item))
        self.status.set('dm.'+item.signature)

    def find(self):
        e=self.current()
        if not e:return
        query=simpledialog.askstring('Find','Text to find:',parent=self.root)
        if not query:return
        pos=e.text.search(query,'insert+1c','end') or e.text.search(query,'1.0','end')
        if pos:
            e.text.tag_remove('sel','1.0','end');e.text.tag_add('sel',pos,f'{pos}+{len(query)}c');e.text.mark_set('insert',pos);e.text.see(pos);e.text.focus_set()
        else:self.status.set('No match')
    def go_to_line(self):
        e=self.current()
        if e:
            n=simpledialog.askinteger('Go to line','Line number:',minvalue=1,parent=self.root)
            if n:e.jump(n)
    def toggle_breakpoint(self):
        e=self.current()
        if e:e.toggle_breakpoint(int(e.text.index('insert').split('.')[0]))
    def check(self):
        editor=self.current()
        if not editor or not editor.is_python():
            self.status.set('Select a Python script to run.');return False
        try:
            compile(editor.content(),str(editor.path or 'Untitled.py'),'exec');self.status.set('Syntax check passed');return True
        except SyntaxError as exc:
            if not self.panel_visible['output']:self.toggle_panel('output')
            self.output(f'Syntax error: line {exc.lineno}, column {exc.offset}: {exc.msg}\n',clear=True)
            if exc.text:
                self.output(exc.text.rstrip()+'\n'+' '*max(0,(exc.offset or 1)-1)+'^\n')
                if '```' in editor.content():self.output('Tip: paste Python only. Surrounding Markdown code fences are not Python.\n')
            if exc.lineno:editor.jump(exc.lineno,'error_line',(exc.offset or 1)-1)
            self.status.set('Syntax check failed');return False

    def output(self,value,clear=False):
        self.console.configure(state='normal')
        if clear:self.console.delete('1.0','end')
        self.console.insert('end',value)
        if int(self.console.index('end-1c').split('.')[0])>4000:self.console.delete('1.0','1001.0')
        self.console.see('end');self.console.configure(state='disabled')
    def traceback_jump(self,event):
        line=self.console.get(f'@{event.x},{event.y} linestart',f'@{event.x},{event.y} lineend')
        m=re.search(r'File "([^"]+)", line (\d+)',line)
        if m and Path(m.group(1)).is_file():
            editor=self.open_path(Path(m.group(1)))
            if editor:editor.jump(int(m.group(2)),'error_line')

    def run(self,debug=False):
        if self.destroyed or self.closing or self.emergency_pending or self.process is not None or not self.check():return
        editor=self.current()
        if editor.path is None or editor.dirty():
            if not self.save(editor):return
        for other in self.editors.values():
            if other is not editor and other.path and other.dirty():
                if not messagebox.askyesno('Save dependency',f'Save modified {other.path.name} before running?',parent=self.root) or not self.save(other):return
        mode=self.mode.get().lower()
        warning=('Live executes keyboard and mouse actions; use a harmless target window. Physical F12 requests Stop; Ctrl+Shift+F11 requests emergency exit.'
                 if mode=='live' else 'Preview simulates the DeckMacro API. Other Python code still executes normally, including file or network access.')
        if not messagebox.askyesno('Run trusted Python',warning+'\n\nOnly run scripts you trust.',parent=self.root):return
        runner=Path(__file__).resolve().with_name('deckmacro_studio_runner.py')
        args=[sys.executable,'-u',str(runner),str(editor.path),'--mode',mode]
        parent=child=None;fds=()
        if debug:
            parent,child=socket.socketpair();fds=(child.fileno(),)
            points={str(e.path):sorted(e.breakpoint_lines()) for e in self.editors.values() if e.path and e.breakpoint_lines()}
            args+=['--debug-fd',str(child.fileno()),'--breakpoints',json.dumps(points)]
        try:
            proc=subprocess.Popen(args,cwd=self.project or editor.path.parent,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                                  encoding='utf-8',errors='replace',bufsize=1,pass_fds=fds,stdin=subprocess.DEVNULL)
        except Exception as exc:
            if parent:parent.close()
            if child:child.close()
            messagebox.showerror('Run error',str(exc),parent=self.root);return
        if child:child.close()
        if not self.panel_visible['output']:self.toggle_panel('output')
        self.process=proc;self.stop_pending_proc=None;self.channel=Channel(parent) if parent else None;self.debug_run=debug;self.run_mode=mode
        self.mode_widget.configure(state='disabled')
        self.output('',clear=True);self.status.set(('Debugging' if debug else 'Running')+' · '+mode.capitalize())
        self.run_button.configure(state='disabled');self.debug_button.configure(state='disabled');self.stop_button.configure(state='normal')
        self.clear_debug()
        def emit(kind,data):
            # Backpressure on output flood, no unbounded queue.
            self.messages.put((proc,kind,data))
        def read_stdout():
            # Do not wait indefinitely for a grandchild which inherited stdout.
            # Bound each chunk and drain output briefly after our child exits.
            decoder=codecs.getincrementaldecoder('utf-8')('replace')
            ended=None
            try:
                while True:
                    if proc.poll() is not None and ended is None:ended=time.monotonic()
                    if ended is not None and time.monotonic()-ended>.4:break
                    if not select.select([proc.stdout],[],[],.1)[0]:
                        if ended is not None:break
                        continue
                    chunk=os.read(proc.stdout.fileno(),16384)
                    if not chunk:break
                    text=decoder.decode(chunk)
                    if text:emit('output',text)
                tail=decoder.decode(b'',final=True)
                if tail:emit('output',tail)
            finally:
                proc.stdout.close();emit('done',proc.wait())
        threading.Thread(target=read_stdout,daemon=True).start()
        if self.channel:
            channel=self.channel
            def read_debug():
                try:
                    while True:
                        data=channel.receive()
                        if data is not None:emit('debug',data)
                except (EOFError,OSError,ValueError):pass
            threading.Thread(target=read_debug,daemon=True).start()
    def clear_debug(self):
        self.paused=False
        for e in self.editors.values():e.text.tag_remove('execution','1.0','end')
        self.var_tree.delete(*self.var_tree.get_children());self.stack.delete(0,'end')
        self.step_btn.configure(state='disabled');self.continue_btn.configure(state='disabled')
        self.step_btn.pack_forget();self.continue_btn.pack_forget()
    def paused_at(self,data):
        if data.get('event')!='paused':return
        self.clear_debug();self.paused=True
        path=Path(data['path'])
        e=self.open_path(path)
        if e:e.jump(data['line'],'execution')
        for name,value in data.get('locals',[]):self.var_tree.insert('','end',text=name,values=(value,))
        for p,line,name in data.get('stack',[]):self.stack.insert('end',f'{name} · {Path(p).name}:{line}')
        if not self.panel_visible['inspector']:self.toggle_panel('inspector')
        self.side_tabs.select(self.vars_tab);self.status.set(f'Paused · {path.name}:{data["line"]}')
        self.step_btn.configure(state='normal');self.continue_btn.configure(state='normal')
        self.continue_btn.pack(side='right',padx=3);self.step_btn.pack(side='right',padx=3)
    def debug_command(self,command):
        if not self.paused or self.channel is None:return
        try:
            points={str(e.path):sorted(e.breakpoint_lines()) for e in self.editors.values() if e.path and e.breakpoint_lines()}
            self.channel.send({'command':'breakpoints','values':points})
            self.channel.send({'command':command})
            self.clear_debug()
            self.status.set('Resuming in 3 seconds · switch to target' if self.run_mode=='live' else 'Debugging…')
        except (OSError,ValueError):self.status.set('Debugger disconnected')
    def stop(self):
        proc=self.process
        if proc is None or proc.poll() is not None or self.stop_pending_proc is proc:return
        self.stop_pending_proc=proc
        if self.channel and self.paused:
            try:self.channel.send({'command':'stop'})
            except (OSError,ValueError):pass
        self.stop_button.configure(state='disabled');self.status.set('Stopping…')
        try:proc.terminate()
        except ProcessLookupError:return
        def escalate():
            if self.process is proc and proc.poll() is None:
                self.output('Script did not respond; terminating its process.\n')
                try:proc.kill()
                except ProcessLookupError:pass
        self.root.after(4000,escalate)

    def emergency_exit(self):
        """Stop first, then close Studio; never discard dirty scripts silently."""
        if self.destroyed or self.emergency_pending:return False
        self.emergency_pending=True
        self.status.set('Emergency exit requested…')
        if self.process is not None:
            self.output('Emergency exit requested. Stopping script before closing Studio.\n')
            self.stop()
            return False
        return self.finish_close()

    def finish_close(self):
        if self.destroyed:return True
        if self.close_prompt_active:return False
        self.close_prompt_active=True
        try:
            for e in list(self.editors.values()):
                if not self.confirm(e):
                    self.closing=False;self.emergency_pending=False
                    self.status.set('Close cancelled · Studio remains open')
                    return False
        finally:self.close_prompt_active=False
        if self.process is not None:
            self.closing=True;self.stop();return False
        self.destroy();return True

    def destroy(self):
        if self.destroyed:return
        self.destroyed=True
        if self.emergency_monitor is not None:self.emergency_monitor.close()
        self.root.destroy()

    def poll(self):
        if self.destroyed:return
        monitor=self.emergency_monitor
        if monitor is not None:
            label='Emergency: global' if monitor.available.is_set() else 'Emergency: focused only'
            if self.emergency_status.get()!=label:self.emergency_status.set(label)
            if monitor.consume() and self.emergency_exit():return
        for _ in range(200):
            try:proc,kind,data=self.messages.get_nowait()
            except queue.Empty:break
            if proc is not self.process:continue
            if kind=='output':self.output(data)
            elif kind=='debug':
                if not self.emergency_pending:self.paused_at(data)
            elif kind=='done':
                if self.channel:self.channel.close()
                self.channel=None;self.process=None;self.stop_pending_proc=None;self.clear_debug();self.mode_widget.configure(state='readonly')
                if self.side_tabs.select()==str(self.vars_tab):self.side_tabs.select(0)
                self.run_button.configure(state='normal');self.debug_button.configure(state='normal');self.stop_button.configure(state='disabled')
                self.status.set('Completed' if data==0 else f'Exited ({data})')
                if self.closing:self.destroy();return
                if self.emergency_pending and self.finish_close():return
        if not self.destroyed:self.root.after(70,self.poll)

    def close(self):
        return self.finish_close()

    def tools_ready(self):
        if self.process is not None:
            messagebox.showinfo('Studio tools','Stop the running script before opening capture tools.',parent=self.root);return False
        return True
    def pick_pixel(self):
        if not self.tools_ready():return
        try:
            from plugins.vision.tools import pick_screen
            result=pick_screen(self.root,'pixel')
            if result:
                x,y,color=result;self.insert_text(f'dm.pixel_matches({x}, {y}, {color!r})')
                self.status.set(f'Pixel ({x}, {y}) · {color}')
        except Exception as exc:messagebox.showerror('Pixel picker',str(exc),parent=self.root)
    def pick_image(self):
        if not self.tools_ready():return
        try:
            from plugins.vision.tools import pick_screen,encode_png
            frame=pick_screen(self.root,'image')
            if frame is None:return
            name=filedialog.asksaveasfilename(parent=self.root,initialdir=str(self.project or Path.home()),defaultextension='.png',filetypes=[('PNG image','*.png')])
            if not name:return
            path=Path(name).resolve();path.write_bytes(encode_png(frame))
            relative=os.path.relpath(path,self.project) if self.project else str(path)
            self.insert_text(f'dm.find_image({relative!r}, desktop_coordinates=True)');self.refresh_tree();self.status.set('Reference PNG saved')
        except Exception as exc:messagebox.showerror('Image capture',str(exc),parent=self.root)
    def key_tester(self):
        dialog=tk.Toplevel(self.root);dialog.title('Key name tester');dialog.transient(self.root)
        dialog.geometry('350x150')
        frame=ttk.Frame(dialog,padding=15);frame.pack(fill='both',expand=True)
        ttk.Label(frame,text='Press a key while this window has focus.').pack(anchor='w')
        value=tk.StringVar(value='No key pressed')
        ttk.Label(frame,textvariable=value,font=('DejaVu Sans Mono',14,'bold')).pack(anchor='w',pady=12)
        def key(event):
            value.set(event.keysym+'  ·  Tk code '+str(event.keycode))
        dialog.bind('<KeyPress>',key)
        ttk.Button(frame,text='Close',command=dialog.destroy).pack(anchor='e')
        dialog.focus_set()

def main():
    root=tk.Tk();Studio(root);root.mainloop()
if __name__=='__main__':main()
