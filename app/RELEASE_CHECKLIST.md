# Release validation checklist

## Automated

- Compile the shipped Python sources; run `python3 -m unittest discover -s tests -v`.
- Run Preview CLI sample and use fake devices for runtime checks.
- Check both desktop entries target distinct builds, backup existing entries, support spaces in paths and do not write into the system.
- Check the dependency report on a machine without input or Vision modules; missing hardware must not be claimed as ready.
- Copy/extract the release to a clean directory and rerun the checks there.
- Audit the exact files to be published for personal data, secrets, private recordings, screenshots, local paths and third-party notices. Before calling the project open source, confirm the selected repository licence grants that permission and that all included files may be distributed.

## On an actual Steam Deck (still required for this exact bundle)

1. From an ordinary user account in KDE Desktop Mode, check dependencies, install shortcuts and start both applications independently.
2. In visual DeckMacro, select keyboard/mouse, check F12 readiness, test simple key/mouse playback, Stop, emergency stop, recording and linked modules. Use a blank text editor, not an important app.
3. In Studio, run a Preview example, check syntax, debug a breakpoint, verify API folders, category overviews and quote ticker. Test Ctrl+Shift+F11 while idle with and without Studio focused. Verify its footer reports global/focused-only readiness; verify an unsaved edit can cancel the close. Test with a harmless Preview run and confirm the runner stops before the window closes. Switch to Live only after the input and safety checks pass; test F12 and emergency exit while a harmless script is running.
4. Test relative movement, instant absolute movement and smooth absolute movement (where supported), including display scaling and multi-monitor placement.
5. Check that authorized Vision capture works; deny/cancel once to verify correct handling. Verify screenshot coordinate conversion and pixel/image detection; avoid sensitive screens.
6. Test repeated runs, cancel during countdown or Vision, reconnect a physical device, and verify that virtual keys/buttons release on normal stop and exceptions.
7. Reopen after closing both apps; verify that shortcut targets remain distinct and that existing macro library/preferences are still present.

Headless tests cannot verify real uinput, portal authorization, physical device coverage, KDE/X11 pointer behaviour or actual Tk rendering. Keep this as a public beta until the hardware checks pass on the release bundle. Test other Linux distributions separately before claiming support.

For experimental Studio OCR, run the passive `examples/ocr_smoke.py` on a tight, non-sensitive text region. Check plain and detailed reads, uncertainty reporting, font calibration, adaptive mode and cancellation. Recheck under different fonts and backgrounds; do not assume a verified flag proves the text is correct.
