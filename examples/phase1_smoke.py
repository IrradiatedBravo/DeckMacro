"""Print-only input and timer smoke test. F12 stops; no virtual keys emitted."""
def main(dm):
    print("Physical devices:", dm.input_devices(), flush=True)
    dm.on_input("F6", lambda: print("F6 pressed!", flush=True))
    dm.on_input("F6", lambda: print("F6 released!", flush=True), event="release")
    dm.on_hotkey("F7", lambda: print("Physical F6 held:", dm.input_held("F6"), flush=True))
    dm.set_timer(1, lambda: print("Timer tick", flush=True))
    print("Press F6, then F7. Stop with F12.", flush=True)
    dm.listen()
