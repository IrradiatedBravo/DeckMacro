"""Press Ctrl+G in a blank text editor. F12 stops the script."""
def main(dm):
    dm.on_hotkey("CTRL+G", lambda: dm.press("H"))
    print("Listening for left Ctrl + G. The original chord passes through.")
    dm.listen()
