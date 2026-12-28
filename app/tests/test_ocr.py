"""Offline OCR tests: no external ML/image libs or real devices."""
import io
import tempfile
import threading
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace

from test_runtime import Automation
from deckmacro_studio_runner import PreviewAutomation
from plugins.vision.detection import Frame, load_png
from plugins.vision.neural import DenseClassifier
from plugins.vision.ocr import read, find, train_profile, UNKNOWN

FIXTURES = Path(__file__).parent / "fixtures"

def fixture(name):
    frame = load_png(FIXTURES / ("ocr_" + name + ".png"))
    return frame, (0, 0, frame.width, frame.height)

class NeuralTests(unittest.TestCase):
    def test_train_nonlinear_problem_and_round_trip(self):
        model = DenseClassifier(2, 8, ["even", "odd"], seed=4)
        examples = [([0,0],"even"), ([1,1],"even"), ([0,1],"odd"), ([1,0],"odd")]
        losses = model.fit(examples, epochs=400, learning_rate=.1)
        self.assertLess(losses[-1], losses[0] / 4)
        loaded = DenseClassifier.from_dict(model.to_dict())
        for features, label in examples:
            self.assertEqual(loaded.predict(features)[0], label)
            self.assertAlmostEqual(sum(loaded.predict_proba(features).values()), 1.)

    def test_cancel_training(self):
        model = DenseClassifier(2, 4, ["a","b"])
        def stop():
            raise InterruptedError()
        with self.assertRaises(InterruptedError):
            model.fit([([0,0],"a")],check=stop)

class OCRTests(unittest.TestCase):
    def test_bundled_model(self):
        for name, expected, polarity in [
            ("ready","Ready Up 0/1","light"), ("number","123.5","light"),
            ("dark","42","dark"), ("label","Sentry Gun","light")]:
            with self.subTest(name=name):
                frame, region = fixture(name)
                result = read(frame, region, polarity=polarity)
                self.assertTrue(result.verified)
                self.assertEqual(result.text, expected)
                self.assertIsNotNone(find(result,expected))
                self.assertIsNone(find(result,"MISSING"))

    def test_profile_and_bad_training(self):
        frame, region = fixture("ready")
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "font.json"
            info = train_profile(frame,region,"Ready Up 0/1",path)
            self.assertGreater(info["added_samples"],0)
            saved = path.read_bytes()
            result = read(frame, region, profile=path)
            self.assertEqual(result.text,"Ready Up 0/1")
            self.assertTrue(result.verified)
            self.assertTrue(all(g.source=="profile" for line in result.lines for g in line.glyphs))
            with self.assertRaises(ValueError):
                train_profile(frame,region,"incorrect",path)
            self.assertEqual(path.read_bytes(),saved)

    def test_empty_region_and_one_pixel(self):
        black = Frame(20,20,bytes(20*20*3))
        self.assertFalse(read(black,(0,0,20,20)).verified)
        rgb=bytearray(black.rgb);rgb[3*210:3*211]=b"\xff\xff\xff"
        isolated = Frame(20,20,bytes(rgb))
        result = read(isolated,(0,0,20,20))
        self.assertEqual(result.text,UNKNOWN)
        self.assertFalse(result.verified)
        with self.assertRaises(ValueError):
            read(black,(0,0,21,20))
        with self.assertRaises(InterruptedError):
            read(black,(0,0,20,20),check=lambda:(_ for _ in ()).throw(InterruptedError()))

    def test_live_api_with_fake_capture(self):
        frame, region = fixture("ready")
        api = Automation.__new__(Automation)
        api._session=SimpleNamespace(stop=threading.Event(), check=lambda:None, ensure_vision=lambda:None)
        api._capture=lambda timeout=8:frame
        api.wait=lambda seconds:None
        self.assertEqual(api.ocr(region),"Ready Up 0/1")
        self.assertTrue(api.ocr(region,detailed=True)["verified"])
        hit=api.ocr_find("Ready Up",region)
        self.assertIsNotNone(hit)
        self.assertEqual(api.ocr_wait("Ready Up",region,timeout=1),hit)
        self.assertIsNone(api.ocr_number(region))
        frame, region = fixture("number")
        self.assertEqual(api.ocr_number(region),123.5)

    def test_preview_no_profile_written(self):
        with tempfile.TemporaryDirectory() as temp, redirect_stdout(io.StringIO()):
            path=Path(temp)/"not-created.json"
            dm=PreviewAutomation(threading.Event())
            self.assertIsNone(dm.ocr((0,0,50,50)))
            self.assertFalse(dm.ocr((0,0,50,50),detailed=True)["verified"])
            self.assertIsNone(dm.ocr_train((0,0,50,50),"abc",str(path)))
            self.assertFalse(path.exists())

if __name__=="__main__":
    unittest.main()

class AdaptiveOCRTests(unittest.TestCase):
    def test_adaptive_read_and_api(self):
        from plugins.vision.ocr_adaptive import read_adaptive
        frame, region = fixture("number")
        result=read_adaptive(frame,region,threshold=150)
        self.assertEqual(result.text,"123.5")
        self.assertTrue(result.verified)
        api=Automation.__new__(Automation)
        api._session=SimpleNamespace(stop=threading.Event(),check=lambda:None)
        api._capture=lambda timeout=8:frame
        self.assertEqual(api.ocr(region,threshold=150,adaptive=True),"123.5")
    def test_dark_and_limits(self):
        from plugins.vision.ocr_adaptive import read_adaptive
        frame, region=fixture("dark")
        self.assertEqual(read_adaptive(frame,region,polarity="dark",threshold=150).text,"42")
        blank=Frame(200,200,bytes(200*200*3))
        with self.assertRaises(ValueError):
            read_adaptive(blank,(0,0,200,200))
        with self.assertRaises(InterruptedError):
            read_adaptive(frame,region,check=lambda:(_ for _ in ()).throw(InterruptedError()))
    def test_profile_fast_match(self):
        from plugins.vision.ocr_adaptive import _profile_matcher
        from plugins.vision.ocr import glyph_features,foreground_mask,segment
        frame, region=fixture("label")
        mask,w,h=foreground_mask(frame,region)
        line,boxes=segment(mask,w,h)[0]
        vec=tuple(glyph_features(mask,w,boxes[0],line))
        match=_profile_matcher({"S":[vec]},{"S","T"})
        self.assertEqual(match(vec),("S",1.0))
