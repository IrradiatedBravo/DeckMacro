# Start here — DeckMacro public beta

## Fresh installation

Extract the whole release archive into a stable directory (for example `~/DeckMacro-Beta/DeckMacro`), or clone the public source repository once it is available. Close other DeckMacro installations and running scripts. Open Konsole in the repository’s `app/` folder (or the folder containing `launch.py` for a standalone release).

```bash
python3 check_dependencies.py
python3 install.py
```

No `sudo` is required or supported for these commands. The checker tells you what is missing; [REQUIREMENTS.md](REQUIREMENTS.md) explains the dependencies. The installer creates distinct DeckMacro and DeckMacro Studio shortcuts, backs up prior shortcut files, and does not replace your existing source folders or user macro data. Keep the folder in place.

To start without desktop integration:

```bash
python3 launch.py deckmacro
# or
python3 launch.py studio
```

To update, close both applications, extract the complete newer release to a new folder, check dependencies, and rerun `install.py` there. This changes the shortcut targets to the new folder. To roll back, rerun `install.py` in your previous complete source folder. Back up your private macro saves and reference images separately. Do not overwrite older source files with a partial archive.

## Which one to use?

- **DeckMacro:** record input, build action sequences and save reusable modules without coding. See [DECKMACRO_GUIDE.md](DECKMACRO_GUIDE.md).
- **DeckMacro Studio:** write Python scripts using `dm` commands. Open `examples/hello.py` in Preview first; see [STUDIO_GUIDE.md](STUDIO_GUIDE.md).

In the visual app, **Save module** stores a named JSON module under its XDG data folder. The script API can call it with `dm.run_macro("My module")`. Use the same user account for both applications. Live playback is exclusive; avoid running both frontends' global shortcuts at once.

Live Stop defaults to F12, with Ctrl+Shift+F11 for emergency stop. Test in a blank text editor before use. Preview is not a sandbox: run only trusted Python code.

## Removing the shortcuts

Remove the two `deckmacro.desktop` and `deckmacro-studio.desktop` application menu entries from your user applications directory (`$XDG_DATA_HOME/applications`, normally `~/.local/share/applications`), and the two shortcuts this installer placed on your Desktop if applicable. This does not delete your macros. Previous launcher backups, if any, are under `$XDG_DATA_HOME/deckmacro/launcher-backups` (normally `~/.local/share/deckmacro/launcher-backups`).
