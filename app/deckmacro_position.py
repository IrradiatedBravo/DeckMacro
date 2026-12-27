#!/usr/bin/env python3
"""Experimental DeckMacro absolute-pointer backend and movement-only probe.
Run directly to test; import AbsolutePointer to use the backend.
No clicks, key presses, system configuration changes or privileged commands.
"""
import math
import os
import re
import subprocess
import threading
from dataclasses import dataclass

AXIS_MAX = 32767

@dataclass(frozen=True)
class Output:
    name: str
    x: int
    y: int
    width: int
    height: int
    def contains(self, x, y):
        return self.x <= x < self.x + self.width and self.y <= y < self.y + self.height


def parse_outputs(text):
    text = re.sub(r'\x1b\[[0-?]*[ -/]*[@-~]', '', text)
    outputs = []
    for block in re.split(r'(?m)^\s*Output:\s*', text)[1:]:
        name_match = re.match(r'\d+\s+(\S+)', block)
        if not name_match or not re.search(r'(?m)^\s*(?:enabled|disable unsupported)\s*$', block):
            # Older kscreen-doctor prints status on the Output: line.
            if not name_match or not re.search(r'\benabled\b', block.splitlines()[0]):
                continue
        if re.search(r'\bdisconnected\b', block):
            continue
        geometry = re.search(r'\bGeometry:\s*(-?\d+)\s*,\s*(-?\d+)\s+(\d+)\s*x\s*(\d+)', block)
        if geometry:
            x, y, w, h = map(int, geometry.groups())
            if w > 0 and h > 0:
                outputs.append(Output(name_match[1], x, y, w, h))
    if not outputs:
        raise RuntimeError('No enabled display geometry detected. Run kscreen-doctor -o to inspect your layout.')
    return outputs


def detect_outputs():
    try:
        result = subprocess.run(['kscreen-doctor', '-o'], capture_output=True, text=True,
                                timeout=5, check=True, env={**os.environ, 'LC_ALL': 'C'})
    except (OSError, subprocess.SubprocessError) as exc:
        raise RuntimeError(f'Could not read the display layout: {exc}') from exc
    return parse_outputs(result.stdout)


def axis_value(pixel, size):
    if not 0 <= pixel < size or size > AXIS_MAX + 1:
        raise ValueError('Coordinate or display size outside supported range.')
    return min(AXIS_MAX, math.ceil(pixel * (AXIS_MAX + 1) / size))


class AbsolutePointer:
    def __init__(self, stop=None, outputs=None):
        from evdev import UInput, AbsInfo, ecodes as E
        self.E = E
        self.stop = stop if stop is not None else threading.Event()
        self.outputs = detect_outputs() if outputs is None else outputs
        self.width = max(o.x + o.width for o in self.outputs)
        self.height = max(o.y + o.height for o in self.outputs)
        if min(o.x for o in self.outputs) != 0 or min(o.y for o in self.outputs) != 0:
            raise RuntimeError('This experimental backend requires a desktop layout starting at (0, 0).')
        if not (1 <= self.width <= AXIS_MAX + 1 and 1 <= self.height <= AXIS_MAX + 1):
            raise RuntimeError('Desktop dimensions outside supported range.')
        self.device = None
        self.last = (0, 0)
        caps = {E.EV_KEY: [E.BTN_LEFT, E.BTN_RIGHT, E.BTN_MIDDLE],
                E.EV_ABS: [(E.ABS_X, AbsInfo(0, 0, AXIS_MAX, 0, 0, 100)),
                           (E.ABS_Y, AbsInfo(0, 0, AXIS_MAX, 0, 0, 100))]}
        try:
            self.device = UInput(caps, name='DeckMacro Virtual Absolute Mouse',
                                 input_props=[E.INPUT_PROP_POINTER], bustype=E.BUS_USB)
            # Allow udev and the compositor to discover the device.
            if self.stop.wait(2):
                raise InterruptedError('Positioning cancelled.')
        except BaseException:
            self.close()
            raise

    def _emit(self, x, y):
        E = self.E
        self.device.write(E.EV_ABS, E.ABS_X, x)
        self.device.write(E.EV_ABS, E.ABS_Y, y)
        self.device.syn()
        self.last = (x, y)

    def move(self, x, y):
        if self.stop.is_set():
            raise InterruptedError('Positioning cancelled.')
        if not any(o.contains(x, y) for o in self.outputs):
            raise ValueError(f'Position ({x}, {y}) is outside the active displays.')
        target = (axis_value(x, self.width), axis_value(y, self.height))
        # Linux suppresses identical absolute events; ensure repeated targets emit motion.
        if target == self.last:
            self._emit(target[0] + (1 if target[0] < AXIS_MAX else -1), target[1])
        self._emit(*target)

    def close(self):
        if self.device is not None:
            self.device.close()
            self.device = None


def main():
    pointer = None
    try:
        outputs = detect_outputs()
        print('Detected active displays (logical desktop coordinates):', flush=True)
        for o in outputs:
            print(f'  {o.name}: {o.width}x{o.height} at ({o.x}, {o.y})', flush=True)
        # Prefer a larger display for easily visible movement.
        o = max(outputs, key=lambda item: item.width * item.height)
        points = [(o.x + o.width // 4, o.y + o.height // 4),
                  (o.x + 3 * o.width // 4, o.y + 3 * o.height // 4)]
        print('Creating virtual absolute mouse. No clicking or typing will occur.', flush=True)
        pointer = AbsolutePointer(outputs=outputs)
        print('Virtual device created. Starting in 3 seconds. Ctrl+C cancels.', flush=True)
        pointer.stop.wait(3)
        for x, y in [points[0], points[1], points[0]]:
            print(f'Moving to ({x}, {y})', flush=True)
            pointer.move(x, y)
            pointer.stop.wait(2)
        print('Test finished. Did the cursor jump between the two points?', flush=True)
    except KeyboardInterrupt:
        print('\nTest cancelled.', flush=True)
    except Exception as exc:
        print(f'Test failed: {exc}', flush=True)
        return 1
    finally:
        if pointer is not None:
            pointer.close()
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
