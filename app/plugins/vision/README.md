# DeckMacro Vision

Independent visual detection plugin. Capture reads authorised monitor frames; detectors produce results; the normal DeckMacro functions perform keyboard/mouse actions.

## User workflow

| Function | Behaviour |
| --- | --- |
| Pixel wait | Wait for one screenshot pixel to match an RGB colour within tolerance |
| Image wait | Wait for an exact reference PNG match, optionally in a selected region |
| Pixel signal | Check a fixed pixel or search a region for a colour once |
| Image signal | Search for an exact reference PNG once |

Waits have configurable polling intervals and timeouts; a timeout stops the macro. Signals do not have an additional wait or retry. Capture/search failures stop playback, not ELSE. Every visual run requests permission to share one monitor. A looping macro reuses that stream across passes.

**Pick from screen** opens an authorised frozen preview. Select a pixel to fill X/Y and colour. **Capture image** allows cropping a rectangle and saving a PNG; **Select region** restricts searching; **Clear region** restores full-screen search. Use **Fit** for overview and **1:1 pixels** for precise selection. **Capture / refresh** obtains a new authorised frame. Switch to the intended window during the countdown. PNG references default to `plugins/vision/references/`; preserve them and their paths. Preview capture closes before selection; this is not a continuous live overlay.

## Circuits

Add a signal, then ordinary action rows. Newly inserted ordinary rows immediately after a detector or linked row inherit the branch. Edit a row to set IF true, ELSE false, or Unlink (always run). A new circuit or unlinked ordinary row ends the previous linked group. Existing rows are not automatically linked when a detector is inserted. Reordering next to another detector can change the source; review connector lines. Orphaned links are invalid.

| Gate | Meaning |
| --- | --- |
| BUFFER / New circuit | Own detection result |
| NOT | Invert own detector; start a new circuit |
| AND | Both true |
| OR | At least one true |
| XOR | Exactly one true |
| NAND | Not both true |
| NOR | Neither true |
| XNOR | Equal truth values |

Binary gates immediately follow another signal. All adjacent operands share one captured frame, evaluate left-to-right and do not short-circuit. The final truth controls the linked branches. A true gate retains the latest available positive operand's position, if any; NOT/NOR/etc. can be true without a target. Detected-target movement then fails safely instead of using an arbitrary location.

Example: Image signal → IF Mouse move (Detected target, offsets 0/0) → IF Click LEFT → ELSE Keyboard ESC → unlinked Wait. Mouse movement uses a matched pixel or image centre and optional logical desktop offsets. The match is not refreshed during linked actions. If the target moves, detect again. Screenshot coordinates are local to the selected monitor; pointer movement maps them using portal logical geometry. Use the same monitor, resolution and scale during configuration and playback. Legacy combined reaction actions and embedded conditions remain executable for compatibility but are not offered as new actions. Replace them with independent signal/action rows when editing.

## Capture architecture

- `actions.py` registers wait/signal actions and hidden legacy reactions.
- `capture.py` implements native portal/GStreamer/PipeWire capture with a bounded latest-frame queue and rate limiting.
- `stream.py` and `_stream_worker.py` isolate continuous playback capture, with bounded in-memory frame responses and child-specific cleanup.
- `tools.py` and `_snapshot_worker.py` isolate preview capture and provide Tk selection, cropping and PNG output.
- `detection.py` exposes frame access, exact matching and shared `VisionSession`; `pixel_detection.py`, `image_detection.py`, `circuits.py`, `reactions.py` and `_ui.py` implement the action/detector and compatibility layers. `reactions.py` is still used by circuits; do not delete it.

Current playback requests 10 FPS. No native capture session is started in the main app for normal Vision playback. One stream is shared for the visual sequence and closed after the last visual action on a non-looped run, or on completion/stop/error for looping runs. Child isolation reduces native crash risk, not all possible crashes.

Developer tools: `tools.pick_screen(parent, mode)` (`pixel`, `region`, `image`) returns `(x,y,hex)`, `(x,y,w,h)`, or a frame respectively, or None if cancelled. Call from the Tk UI thread. `tools.crop_frame` and `tools.encode_png` support reference creation. See source for exact signatures and bounds. Detection helpers include `parse_colour`, `pixel_matches`, `find_image`, `load_png`, and `VisionSession`. The core only prepares sessions for known Vision actions; custom session lifecycle integration requires care. Use cancellation and deadlines.

## Performance and limitations

Measured during standalone development on a 2560×1080 monitor (30 November 2026): Spectacle screenshot 4.40 s; first PipeWire frame 0.04 s after authorisation. Initial benchmark processed 28.05 FPS at 18.8% of one core, peak RSS 103.8 MiB. Rate-limited benchmark processed 9.98 FPS at 8.0%, peak RSS 104.2 MiB. These are earlier standalone-process measurements, not current integrated overhead or whole-system/GPU figures. Rebenchmark the isolated implementation before making release performance claims.

Exact RGB PNG matching remains unchanged; no fuzzy PNG matching or scale/rotation detection. Studio additionally provides experimental region OCR; see [OCR guide](../../OCR_GUIDE.md). Use small search regions and consistent rendering. Current capture handles one authorised monitor, and startup permission latency is separate from frame latency. Keep references and private screenshots out of public packages unless explicitly approved.
