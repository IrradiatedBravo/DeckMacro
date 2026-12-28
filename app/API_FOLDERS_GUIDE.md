# DeckMacro Studio — API folders

The API inspector is now a collapsible tree. The top folder, **The Basics.**,
contains eight shortcuts: press, hold, type_text, click, move, move_to, wait
and stop. Each is also available in its normal folder.

The primary groups are Keyboard, Mouse, Flow & Safety, Hotkeys, Physical Input,
Timers & Events, Screen & Vision, and Modules & Macros. All 66 public Studio
methods are included. Folders initially start closed. Click the disclosure
triangle or double-click a folder to expand/collapse it. Select any folder
to read its purpose, a technical overview, and the familiar Bravo's Dummy
dum dum explanation. Example insertion is disabled for folders. Select a
command to read its existing documentation and Bravo's explanation. Double-click a
command (or press Enter) to insert its example.

Search filters across names, categories, signatures and technical descriptions,
expanding matching groups automatically. Typing a complete displayed folder
name opens just that category and selects its overview; searching "basics click" searches the special
folder. Clearing search restores the previous open folders and selection.
Autocomplete, all other inspector tabs and the Deep Aero theme are unchanged.

This full release includes the Phase 1 API and the folder inspector already. The two frontend launchers share the same backend and saved macro library.

The automated tests cover category coverage, search, selection, insertion and
expansion/restore logic. The live Tk layout must still be checked on SteamOS.
