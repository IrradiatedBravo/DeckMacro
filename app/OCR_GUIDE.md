# DeckMacro Vision — experimental OCR

## What is new?

Studio can now read small, high-contrast text regions without Tesseract,
OpenCV, NumPy, Pillow, PyTorch, a cloud service or extra installed packages.
Existing screen sharing, Python, and DeckMacro's native input/capture
requirements still apply. This is an experimental feature in the public beta.

The OCR pipeline crops the captured RGB frame, converts it to luminance,
thresholds the foreground, segments lines and separated glyphs, samples
each glyph into 259 features, and classifies it with a trained dense neural
network (259 inputs, 72 ReLU hidden units, 80 output classes; see
`ALPHABET` for the authoritative character set). The model weights are
compressed and embedded in `plugins/vision/ocr_model.py`. No fonts or
images need to be installed. The classifier uses plain Python math.

## First test

Open `examples/ocr_smoke.py` in Studio. Change REGION to a tight crop of
a known text label, choose Live, and select the game monitor in the
existing KDE screen-sharing dialog. This example is read-only: no key
presses, camera movement, mouse movement or clicks.

```python
def main(dm):
    # Replace with your actual capture-pixel rectangle.
    region = (100, 100, 300, 45)
    result = dm.ocr(region, detailed=True)
    print(result)
```

Use a bright label on a dark, preferably uniform background. Try larger
text first (roughly 16–24 pixels or above); tiny HUD labels may not read
accurately. Do not overlap the edge of the text or include surrounding
graphics. Region tuples are (x, y, width, height), in screenshot pixels
(not desktop logical coordinates).

## Studio API

| Method | Result |
| --- | --- |
| `dm.ocr(region)` | Text, or None if empty or a glyph fails confidence checks. |
| `dm.ocr(region, detailed=True)` | Text (with replacement characters where uncertain), minimum glyph confidence, verified flag, line/glyph boxes, recognition sources. |
| `dm.ocr_find("Ready Up", region)` | Capture-pixel centre (x, y) of verified matching text, or None. No clicks. |
| `dm.ocr_wait("Ready Up", region, timeout=10)` | Centre after two consecutive matching readings within 8 pixels, or None on timeout. |
| `dm.ocr_number(region)` | Signed integer or decimal as a Python number, or None if uncertain or not a complete number. |
| `dm.ocr_train(region, "Ready Up 0/1", "font.json")` | Adds labelled glyph examples to a local profile. Returns profile path and sample counts. |

Read, find, wait, and number accept `profile="font.json"`,
`threshold=160`, `polarity="light"` or `"dark"`, and
`min_confidence=.80`. When threshold is omitted, OCR estimates it from
the crop; for dark text, it applies the threshold to inverted luminance.
Confidence is a heuristic/model score, **not a guarantee of correctness**.
Find and wait support `case_sensitive=True` and
`desktop_coordinates=True`. Wait has `interval=.2` seconds and
`confirmations=2` (range 1–10). Read can constrain the character set with
`alphabet="0123456789"`; disallowed characters are not blindly forced
into the allowed alphabet. Boxes use exclusive right and bottom edges.

Preview simulates the calls without capture or writing profiles. F12
and the existing emergency-stop path remain available in Live.
The maximum region is 500,000 pixels and maximum segment count is 256
glyphs. Tight crops are much faster than reading whole screens.

## Teach an unfamiliar font

Place a known label on screen and label it exactly, including the case.

```python
def main(dm):
    region = (100, 100, 300, 45)
    print(dm.ocr_train(region, "Ready Up 0/1", "hud-font.json"))
    print(dm.ocr(region, profile="hud-font.json", detailed=True))
```

Repeat with different labels/digits from the same font and resolution
to expand the profile. Profiles preserve up to 16 labelled examples per
character, store extracted features only (not raw screenshots), and
are saved atomically. The tool rejects a mismatch in segmented glyph
count, but you must independently verify that the crop is correctly
segmented and labelled. The profile uses close glyph exemplars as a
fallback/override; this is calibration, not gradient-based retraining of
the bundled network. Keep profiles separate for visually different fonts.

## Train a neural network using Python only

Advanced scripts can import `plugins.vision.neural.DenseClassifier`.
It supports inference, softmax scores, cross-entropy SGD/backpropagation,
seeded initialization, cancellable fitting, and JSON-compatible
serialization. For example, learning XOR:

```python
from plugins.vision.neural import DenseClassifier

model = DenseClassifier(2, 8, ["even", "odd"], seed=4)
model.fit([
    ([0, 0], "even"), ([1, 1], "even"),
    ([0, 1], "odd"), ([1, 0], "odd"),
], epochs=400, learning_rate=.1)
print(model.predict([1, 0]))
```

The bundled bootstrap model was trained offline on rendered synthetic
Latin glyphs from DejaVu, Liberation and Noto fonts. The optional
developer-only helper in `devtools/build_ocr_model.py` uses NumPy and
Pillow to accelerate that preparation. Neither dependency is used by
the shipped OCR, local profile calibration, or the pure Python network's
training methods. The bootstrap helper is not part of the installation
requirements.

## Important limitations

- English letters, digits and a limited set of punctuation; no general
  Unicode, handwriting, arbitrary rotations, or full-page document OCR.
- Touching/overlapping glyphs, textured backgrounds, unusual fonts,
  very small text and faint contrast can lead to missing or incorrect
  readings; even high confidence may be wrong (e.g. 0 vs O).
- The selected prefix of a line can match even when other parts of the
  line are uncertain. Re-check complete numeric/state values separately.
- The first model was trained on synthetic font examples and tested on
  representative clear text. It was substantially less reliable with
  tiny game/UI labels using the original segmentation mode. Keep existing
  template detectors and safety guards until you have validated OCR. Do not use an OCR result alone to trigger
  an irreversible action or overwrite your existing working macro.
- Tested offline with fake capture; Steam Deck KDE/portal live behaviour
  and performance are still to be verified.

## Adaptive micro-text mode

The original fast recogniser is unchanged. For a small HUD label, opt in:

```python
result = dm.ocr(region, profile="font.json", threshold=150,
                alphabet="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz",
                adaptive=True, detailed=True)
print(result)
```

Adaptive mode compares several brightness cutoffs and a local-contrast
mask. It searches alternative boundaries to handle joined letters and
split strokes, scores the glyph candidates with the same neural model
and optional character profile, and keeps competing segmentation paths.
The reported spelling in detailed mode is a candidate; the normal
non-detailed call returns None when verification fails. Close competing
paths can prevent verification. Neither verification nor high
confidence proves a spelling is correct.

This mode is slower, intended for a tightly cropped region (at most
32,000 pixels; lines at most 240×32 pixels), and subject to the existing
8-second OCR processing budget and emergency stop. It is not the default
and is currently available only through `dm.ocr(..., adaptive=True)`.
Font calibration, number reading, lookup and wait retain their existing
behaviour. The provided screenshot-specific example uses only letters;
change the alphabet if the label contains digits or punctuation.

Live testing on a Steam Deck successfully read multiple small UI labels
with a locally calibrated profile, including labels not used during
calibration. This is a limited validation, not a benchmark or a guarantee
of correctness. Raw in-game screenshots, game-specific scripts and
private calibration profiles are not part of this repository.
