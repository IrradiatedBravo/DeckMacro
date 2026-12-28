# Software requirements and troubleshooting

DeckMacro is a native Linux Desktop Mode project. It is not a Windows app, a Flatpak, a Decky plugin or an APK. The release target is SteamOS KDE Plasma/Wayland. Other Linux distributions and X11 may work, but are not yet release-tested. Gaming Mode and non-KDE Wayland compositors are not supported targets for this beta.

## Check before installing anything

From the repository’s `app/` folder (or the folder containing `launch.py` for a standalone release), using the same Python you intend to launch Studio with:

```bash
python3 check_dependencies.py
python3 check_dependencies.py --mode preview
python3 check_dependencies.py --mode vision
```

The checker reports all groups every time. Its exit status only depends on the requested mode. Optional missing items don't prevent ordinary keyboard/mouse automation. It checks module imports, device accessibility and GStreamer element availability; it does **not** create a virtual input device, record events or request capture. A green report is preliminary, not proof that all features work on a particular machine.

## Core and Preview

| Required component | Why |
| --- | --- |
| Linux desktop session | Both graphical applications use Tk; KDE Desktop Mode is the primary target. |
| Python 3.12 or newer | Public beta supported baseline; automated suite run on Python 3.12; earlier development runs used SteamOS Python 3.14. |
| Tcl/Tk (Tkinter for that Python) | Graphical interfaces, dialogs, project browser. |

Studio Preview can run its simulated DeckMacro calls without evdev or Vision dependencies, but the native module library may be unavailable. Preview executes ordinary Python with your user privileges; it is **not a sandbox**.

## Real input: required for visual DeckMacro and Studio Live

| Required component | Why |
| --- | --- |
| Python `evdev` | Linux input bindings; the interpreter must be able to import it. |
| Linux `uinput` support and `/dev/uinput` | Virtual keyboard and mouse input; must be accessible to your regular user. |
| Read access to the selected physical `/dev/input/event*` devices | Recording, live input monitoring and physical Stop hotkeys. |
| Compatible keyboard with F12 and Ctrl+Shift+F11 | Mandatory live stop/emergency checks. A readable mouse is needed for mouse recording. |

No kernel module or input permission is changed by the installer or checker. Input access is security-sensitive: it can permit reading physical keyboard events or injecting input. Ask your system administrator for narrowly scoped access on a trusted local machine. Do not make input devices world-readable/writable, run this app as root, or grant broad input permissions indiscriminately. If `/dev/uinput` is absent, your Linux distribution must provide/enable uinput support. A working Preview does not prove Live is ready.

## Absolute pointer movement (optional)

- KDE Wayland: `kscreen-doctor` (usually part of KScreen), Linux uinput, a compatible monitor layout (origin at 0,0, bounded desktop size), and compositor support for the virtual absolute input device.
- Smooth absolute movement and actual pointer queries on KDE additionally use the session D-Bus, `libdbus-1` and KWin's cursor scripting interface. If a query fails, try instant absolute movement or relative input instead.
- X11: `libX11` and a working X11 display. Native X11 is distinct from an XWayland window in a Wayland session.

Relative movement does not require the KDE pointer query. Other Wayland compositors have not been validated.

## Vision: optional, for screen-based automation

The base application and ordinary scripts do not require Vision dependencies. Install these only if using pixel/image detection, screen pickers or screenshot-based logic.

| Component | Required capability |
| --- | --- |
| `dbus-python` (`import dbus`) | Desktop portal requests and GLib D-Bus integration. |
| PyGObject (`import gi`) | GLib and GObject introspection for GStreamer. |
| GStreamer 1.0 and `Gst` / `GstVideo` typelibs | Video capture and RGB conversion. |
| GStreamer base plugins and PipeWire plugin | `pipewiresrc`, `queue`, `videorate`, `videoconvert`, `appsink`. |
| PipeWire, a working user session and XDG Desktop Portal | Authorized screen sharing. On KDE, use the KDE portal implementation. |

Vision asks you to select one monitor at run time. The checker does not contact the portal or verify a live frame; test it from Studio's **Tools → Pick screen pixel**. Use a non-sensitive monitor. Never share confidential screenshots in issue reports.

Optional desktop notifications use `notify-send` (often provided by libnotify). DejaVu Sans/Mono fonts are recommended for intended UI metrics. Spectacle is only used by an older diagnostic screenshot helper; normal Vision uses PipeWire, not Spectacle. Pillow, NumPy and OpenCV are **not needed** for the bundled Vision code, including OCR inference and local font calibration. The optional model-building tool is for developers only and uses NumPy and Pillow.

## Finding packages

**SteamOS:** check first. Bravo's development Deck already had the necessary libraries and device access configured, but another Deck may not. SteamOS system files are managed by Valve, and non-Flatpak changes can be lost on system upgrades. Do not disable read-only mode, modify system packages or run random installation scripts just to try DeckMacro. See [Valve's Desktop FAQ](https://help.steampowered.com/en/faqs/view/671A-4453-E8D2-323C/). If something is missing, use the distribution-supported method or request help and provide a redacted dependency report. Flatpak isolation may prevent the required direct device access; no Flatpak build is shipped.

For conventional mutable distributions, the following are common package names to look up in your distributor's package manager; they are **not** a SteamOS install command and have not been integration-tested on each distribution. Use the packages matching your actual Python and distribution release.

| Purpose | Arch Linux | Debian / Ubuntu family |
| --- | --- | --- |
| Python/Tk | `python`, `tk` | `python3`, `python3-tk` |
| evdev | `python-evdev` | `python3-evdev` |
| Vision bindings | `python-dbus`, `python-gobject` | `python3-dbus`, `python3-gi` |
| GStreamer | `gstreamer`, `gst-plugins-base`, `gst-plugins-base-libs`, `gst-plugin-pipewire` | `gir1.2-gstreamer-1.0`, `gir1.2-gst-plugins-base-1.0`, `gstreamer1.0-plugins-base`, `gstreamer1.0-pipewire` |
| Desktop integration | `pipewire`, `xdg-desktop-portal`, `xdg-desktop-portal-kde`, `kscreen`, `libnotify`, `libx11` | `pipewire`, `xdg-desktop-portal`, `xdg-desktop-portal-kde`, `kscreen`, `libnotify-bin`, `libx11-6` |

[Arch package database](https://archlinux.org/packages/) · [Debian package database](https://packages.debian.org/)

Use the distribution's system packages if possible: GI and D-Bus need compatible native libraries. `requirements.txt` lists only the pip-installable core dependency `evdev`, for a suitable user-managed Python virtual environment on a conventional Linux installation. It does not install Tk, GStreamer, system services or device permissions. Do not use sudo pip or mix incompatible system/virtual-environment bindings.

## Common errors

- `ModuleNotFoundError: evdev`: install a Python evdev package for the interpreter you are using, or use Studio Preview for now.
- `No module named tkinter`: install your distribution's matching Tk/Tcl-Python binding.
- `Global Stop or emergency keyboard unavailable`: choose a compatible physical keyboard; verify read access; check the configured hotkeys. Live execution deliberately stops if the safety listener is unavailable.
- `Permission denied: /dev/uinput`: check your system's device policy. Do not run as root as a workaround.
- `Missing GStreamer element: pipewiresrc`: the PipeWire GStreamer plugin is missing for the current user environment, not necessarily the PipeWire service itself.
- No screen-sharing dialog: ensure PipeWire and the correct desktop ScreenCast portal work in Desktop Mode. Cancel instead of sharing the wrong display.
- Absolute mouse unavailable: use relative or instant movement; check KDE display geometry and backend availability.
- Wrong app shortcut: rerun `python3 install.py` in the actual extracted release folder. The two generated launchers point to different frontend files through `launch.py`.

If reporting a bug, include your OS, Python version, selected feature and exact error. Review the report for sensitive details first; never upload your saved recordings, private macros or reference images by default.
