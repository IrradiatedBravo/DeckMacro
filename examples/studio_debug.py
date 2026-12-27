"""Start in Preview mode. Click Debug and step through this harmless sample."""
def main(dm):
    rounds = 3
    for i in range(rounds):
        text = f"Iteration {i+1}"
        print(text)
        dm.press("H")
        dm.wait(.2)
