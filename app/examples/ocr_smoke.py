"""Passive OCR check. Edit REGION to cover a visible text label."""
REGION = (100, 100, 300, 45)
PROFILE = None
THRESHOLD = None
POLARITY = "light"

def main(dm):
    result = dm.ocr(REGION, profile=PROFILE, threshold=THRESHOLD,
                    polarity=POLARITY, detailed=True)
    print("OCR text:", repr(result["text"]))
    print("Confidence:", result["confidence"], "Verified:", result["verified"])
    for line in result["lines"]:
        print("Line:", line)
