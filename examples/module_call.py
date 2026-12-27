"""Save a module named 'My module' in visual DeckMacro first."""
def main(dm):
    for _ in range(3):
        if not dm.running():
            break
        dm.run_macro("My module")
        dm.wait(1)
