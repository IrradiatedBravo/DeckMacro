# DeckMacro

**Linux desktop automation, from simple recorded macros to full Python scripts.**

Built for Steam Deck by **Bravo** (IrradiatedBravo), with AI-assisted development. Two separate applications, one shared automation engine. This is the public beta (`0.1.0-beta.3`), not a universal Linux compatibility guarantee.

**Community:** [Join the DeckMacro Discord](https://discord.gg/nFuz5dxqaX) to report bugs, share macros and scripts, and get help.

## Choose your application

| DeckMacro | DeckMacro Studio |
| --- | --- |
| Visual macro builder, recorder and playback | Full Python scripting environment |
| Keyboard, mouse, waits, loops and linked modules | 66 public automation methods, hotkeys, timers and physical input |
| Vision waits, signals, IF/ELSE logic and plugin actions | Preview/Live modes, debugger, autocomplete and API inspector |
| JSON macro saves | Python scripts and reusable JSON modules |
| `python3 launch.py deckmacro` | `python3 launch.py studio` |

Studio has a Deep Aero theme, named API folders (including The Basics.), category overviews, Bravo's Dummy Dum Dum explanations, and an animated quote ticker featuring questionable amounts of Bravo lore.

Both applications and their shared engine are in [app/](app/). Keep that folder together so its relative imports and plugins work.

## Quick start

1. Enter **Desktop Mode** on the Steam Deck. Download the repository ZIP or clone the complete source tree into a stable folder (`git clone https://github.com/IrradiatedBravo/DeckMacro.git`). If you are testing a new release, use a separate folder rather than overwriting your working copy.
2. Open a terminal in the repository folder, then enter the `app/` directory and check what is installed:

   ```bash
   cd app
   python3 check_dependencies.py
   ```

   If anything required is missing, read [REQUIREMENTS.md](app/REQUIREMENTS.md). Studio Preview can run without live input or Vision dependencies.
3. Install both per-user shortcuts (no sudo):

   ```bash
   python3 install.py
   ```

   Open **DeckMacro** or **DeckMacro Studio** from the application menu or Desktop. Existing shortcut entries are backed up before replacement. Keep the extracted files in place; rerun `install.py` if you move them. Use `--no-desktop` for application-menu entries only.

   Alternatively, launch directly in the terminal:

   ```bash
   python3 launch.py deckmacro
   # OR
   python3 launch.py studio
   ```

   The corresponding `launch-deckmacro.sh` and `launch-studio.sh` scripts are also included. The old development entrypoints (`deckmacro.py`, `deckmacro_studio.py`) still work.

### Required software

- Linux Desktop Mode, primarily KDE Plasma/Wayland on SteamOS.
- Python 3.12+ and Tkinter/Tcl-Tk.
- Real input: Python evdev, accessible physical input devices, a compatible Stop keyboard, and `/dev/uinput` access.
- Optional Vision: D-Bus Python bindings, PyGObject, GStreamer 1.0 with PipeWire support and a functioning screen-sharing portal.
- Optional absolute positioning: KDE KScreen and D-Bus/KWin support, or native X11 with libX11.

[Full dependency list, distro package names and troubleshooting](app/REQUIREMENTS.md). The installer does not install packages, disable SteamOS read-only mode or alter device permissions.

## First run

**DeckMacro:** select the compatible physical input devices in Settings. Add a simple key action or wait, then run with a blank text editor focused. F9 defaults to Run; F10 to Record; F12 to Stop. Verify the physical stop and emergency shortcut before using recording or playback.

**DeckMacro Studio:** open `app/examples/hello.py`, select Preview and click Run. The output shows simulated action calls. Then, only if Live passes your device checks, test in a blank text editor. Example:

```python
def main(dm):
    dm.type_text("Hello from DeckMacro!", layout="uk")
    dm.press("ENTER")
```

The API inspector contains actual signatures, examples and straightforward explanations of each command. Use the key layout matching yours and turn Caps Lock off for text typing.

## Experimental OCR in Studio
Read text, locate text, read numeric values and calibrate local font profiles using the built-in pure-Python neural classifier. A slower opt-in adaptive mode searches alternative glyph boundaries for tiny UI labels. No additional runtime dependencies beyond the existing Vision stack are required. Recognition is experimental: crop tightly and validate detected text before acting. See [the OCR guide](app/OCR_GUIDE.md) and the passive `ocr_smoke.py` example.

## Safety and compatibility

- F12 stops live automation; **Ctrl+Shift+F11** is the fixed emergency exit shortcut. Studio now responds while idle, in Preview or in Live; its footer indicates whether the physical global chord is available or only the focused-window fallback works. Studio stops its runner before closing, and protects unsaved scripts. Only one live playback session can own the virtual devices at a time. To avoid competing global hotkeys, close the other frontend when testing Live.
- The app requires sensitive desktop input permissions. Use a normal desktop account, trusted scripts/plugins and only approved automation targets. Never record passwords or capture private screens. Do not run the app as root.
- Preview simulates DeckMacro's own API calls; it is not a Python sandbox. Scripts and loaded plugins run with your account privileges. Arbitrary Python or independently spawned processes may not respond to Stop; Studio can terminate its own runner after a grace period. The code cannot guarantee cancellation of arbitrary user code.
- Intended for lawful, authorised automation. Users should check third-party service rules. Software is provided as-is; review and test it before use. This notice is not a guarantee of legal protection.
- Native SteamOS Desktop Mode is the release target. Other Linux systems, non-KDE Wayland, Gaming Mode and controller-exclusive environments have not been validated. Window management, a background daemon, hotstrings and full AHK language compatibility are not included.

The release contains source, trusted sample scripts and the built-in Vision plugin. No game-specific macro, private recordings, screenshots, device settings, old update bundles or backup directories are included.

## Documentation

- [Quick start / fresh installation](app/START_HERE.md)
- [Visual DeckMacro guide](app/DECKMACRO_GUIDE.md)
- [Studio guide](app/STUDIO_GUIDE.md)
- [API folders](app/API_FOLDERS_GUIDE.md), [expanded commands](app/COMMANDS_GUIDE.md), [input and events](app/PHASE1_GUIDE.md)
- [Experimental OCR guide](app/OCR_GUIDE.md)
- [Vision plugin](app/plugins/vision/README.md)
- [Developer guide](app/DEVELOPER.md) and [development history](app/DEVELOPMENT_HISTORY.md)
- [Release validation checklist](app/RELEASE_CHECKLIST.md)

Configuration lives under `~/.config/deckmacro/` (or `$XDG_CONFIG_HOME/deckmacro`) and named modules under `~/.local/share/deckmacro/macros/` (or `$XDG_DATA_HOME/deckmacro/macros`). The shortcut installer does not touch these. Keep backups of your own macro files and their referenced images.

## Development and feedback

From the repository root:

```bash
cd app
python3 -m unittest discover -s tests -v
```

The suite uses fake input devices where appropriate, subprocess Preview/debugger tests and headless UI/quote logic checks. It does not certify live input, capture or desktop rendering. See the release checklist before reporting full compatibility.

Please report reproducible bugs with your operating system, Python version, dependency report and relevant redacted error text. Avoid sharing personal input recordings or sensitive screenshots.

> “We overcame Wayland, implemented computer vision, and developed intelligent route planning. Then we discovered our greatest enemy: the number six.”
>
> — DeckMacro Development, 2026

## Licence

MIT — see [LICENSE](LICENSE). Separate third-party dependencies retain their own licences.
