"""Public Python automation API. Constructed by the guarded script runner.

Use def main(dm): ... in a script. Python is trusted, not sandboxed.
"""
from pathlib import Path
import time
from deckmacro_core import parse_keys, number, integer, Cancelled, E, MOUSE_BUTTONS
from deckmacro_library import MacroLibrary, read_macro, CALL

_SCRIPT_BUTTONS = {name:getattr(E,'BTN_'+name) for name in ('LEFT','RIGHT','MIDDLE','SIDE','EXTRA','FORWARD','BACK','TASK')}

class Automation:
    def __init__(self, session, library=None, *, absolute_recordings=True, hotkeys=None, physical=None):
        self._session = session
        self._library = library if library is not None else MacroLibrary()
        self._absolute_recordings = absolute_recordings
        self._hotkeys = hotkeys
        from deckmacro_script_hotkeys import ScriptHotkeys
        from deckmacro_hotkeys import DEFAULTS
        self._events=hotkeys if hotkeys is not None else ScriptHotkeys(DEFAULTS)
        self._physical_inputs=physical
        self._persistent=set()
        self._timing={'key_duration':.08,'mouse_duration':.1,'text_interval':.03,'move_duration':0}

    def _physical(self):
        self._session.check()
        if self._physical_inputs is None:
            if self._hotkeys is None:raise RuntimeError('No guarded physical input service available.')
            from deckmacro_physical import PhysicalInputs
            self._physical_inputs=PhysicalInputs(self._session.stop,self._events)
        return self._physical_inputs

    def _close(self):
        if self._physical_inputs is not None:self._physical_inputs.close()

    def _sleep(self,seconds):
        self._session.check()
        if self._session.stop.wait(seconds):raise Cancelled('Automation stopped.')


    def running(self):
        """False after the physical stop shortcut or an IDE Stop."""
        return not self._session.stop.is_set()

    def on_hotkey(self, chord, callback, *, when=None):
        """Register a passive global chord. Use listen() to dispatch callbacks."""
        self._session.check()
        if self._hotkeys is None: raise RuntimeError('No physical hotkey service available.')
        self._hotkeys.bind(chord, callback, when)

    def off_hotkey(self,chord):
        """Remove a previously registered chord. Returns whether it existed."""
        self._session.check()
        if self._hotkeys is None:raise RuntimeError('No physical hotkey service available.')
        return self._hotkeys.unbind(chord)

    def poll_hotkeys(self,timeout=0,max_callbacks=32):
        """Dispatch queued physical callbacks without an indefinite listen()."""
        self._session.check()
        number(timeout,0,300);integer(max_callbacks,1,32)
        result=self._events.poll(self._session.stop,timeout,max_callbacks)
        self._session.check()
        return result

    def listen(self):
        """Run registered callbacks until Stop. Callbacks execute sequentially."""
        self._events.listen(self._session.stop)
        self._session.check()

    def enable_hotkey(self,chord,enabled=True):
        self._session.check()
        if self._hotkeys is None:raise RuntimeError('No physical hotkey service available.')
        return self._hotkeys.enable(chord,enabled)

    def list_hotkeys(self):
        return self._events.list_hotkeys()

    def set_timer(self,interval,callback,*,repeat=True):
        """Schedule a callback, in seconds, at cooperative dispatch points."""
        self._session.check()
        return self._events.set_timer(interval,callback,repeat)

    def cancel_timer(self,timer_id):
        integer(timer_id,1,2**31-1)
        return self._events.cancel_timer(timer_id)

    def list_timers(self):
        return self._events.list_timers()

    def poll_events(self,timeout=0,max_callbacks=32):
        """Dispatch queued physical events, hotkeys and due timers serially."""
        return self.poll_hotkeys(timeout,max_callbacks)

    def input_devices(self):
        """Enumerate readable physical input devices and their categories."""
        return self._physical().devices()

    def input_held(self,chord,*,device=None):
        """Query a physical key, button or chord (not virtual state)."""
        return self._physical().held(chord,device)

    def wait_for_input(self,chord,pressed=True,timeout=30,interval=.05,*,device=None):
        """Wait for current physical state; not a buffered event/history."""
        if type(pressed) is not bool:raise ValueError('pressed must be boolean.')
        number(timeout,0,86400);number(interval,.01,1)
        source=self._physical();deadline=time.monotonic()+timeout
        while self.running():
            if source.held(chord,device)==pressed:return True
            remaining=deadline-time.monotonic()
            if remaining<=0:return False
            self.wait(min(interval,remaining))
        self._session.check()

    def on_input(self,chord,callback,*,event='press',device=None,when=None):
        """Register a passive named physical trigger. Returns a binding ID."""
        return self._physical().bind(chord,callback,event=event,device=device,when=when)

    def off_input(self,binding_id):
        integer(binding_id,1,2**31-1)
        return self._physical().unbind(binding_id)

    def enable_input(self,binding_id,enabled=True):
        integer(binding_id,1,2**31-1)
        return self._physical().enable(binding_id,enabled)

    def list_input_bindings(self):
        return self._physical_inputs.list_bindings() if self._physical_inputs is not None else []

    def controller_axis(self,axis,*,device=None,normalized=True):
        return self._physical().axis(axis,device,normalized)

    def map_input(self,chord,keys,*,device=None,when=None):
        """Passive trigger-to-key mapping; does NOT suppress original input."""
        targets=self._key_codes(keys)
        if set(targets)&self._events.reserved:raise ValueError('Cannot map to reserved safety shortcuts.')
        return self.on_input(chord,lambda:self.press(keys),device=device,when=when)

    def pause(self,resume_key='F8',*,timeout=None,device=None):
        """Release virtual inputs, suspend dispatch, resume on a fresh physical press."""
        from deckmacro_physical import parse_input
        codes=parse_input(resume_key)
        if set(codes)&self._events.reserved:raise ValueError('Choose a non-reserved resume key.')
        if timeout is not None:number(timeout,.01,86400)
        source=self._physical()
        # Check existence before releasing anything and entering pause.
        initial=source.held(resume_key,device)
        self.release_inputs()
        self._events.begin_pause()
        try:
            deadline=None if timeout is None else time.monotonic()+timeout
            released=not initial
            while self.running():
                down=source.held(resume_key,device)
                if not down:released=True
                elif released:return True
                if deadline is not None and time.monotonic()>=deadline:return False
                self._sleep(.03 if deadline is None else min(.03,max(0,deadline-time.monotonic())))
            self._session.check()
        finally:self._events.end_pause()

    def set_input_timing(self,*,key_duration=None,mouse_duration=None,text_interval=None,move_duration=None):
        """Set defaults for future explicit API calls, not saved/native actions."""
        values={'key_duration':key_duration,'mouse_duration':mouse_duration,'text_interval':text_interval,'move_duration':move_duration}
        for k,v in values.items():
            if v is not None:
                number(v,.05 if k in ('key_duration','mouse_duration') else 0,2 if k=='text_interval' else 3600)
        if move_duration is not None and 0<move_duration<.05:raise ValueError('Smooth movement requires at least .05 seconds.')
        self._timing.update({k:v for k,v in values.items() if v is not None})

    def run_actions(self, actions):
        """Execute a complete sequence using the existing action registry."""
        self._session.check()
        try:
            plan = self._library.compile(actions, self._session.registry)
            for a in plan.all_actions():
                if a['type'] == 'recorded' and a.get('dual_mouse'):
                    # Respect the user's playback preference for both direct and linked calls.
                    a['_play_absolute'] = self._absolute_recordings and any('position' in f for f in a['frames'])
            self._session.prepare(plan)
            self._session.execute_plan(plan)
        except BaseException:
            self.release_inputs()
            raise
        else:
            # Keep explicit presses across successful commands; release any
            # temporary/raw recorded inputs not explicitly owned by the script.
            self._persistent.intersection_update(self._session.ctx.held_codes())
            error=self._session.ctx.release_all(self._persistent)
            if error:
                self.release_inputs()
                raise RuntimeError(error)

    def action(self, kind, **parameters):
        self.run_actions([{'type': kind, **parameters}])

    def _button(self,button):
        if not isinstance(button,str) or button.upper() not in _SCRIPT_BUTTONS:
            raise ValueError('Mouse button must be LEFT, RIGHT, MIDDLE, SIDE, EXTRA, FORWARD, BACK or TASK.')
        return _SCRIPT_BUTTONS[button.upper()]

    def _key_codes(self,keys):
        codes=parse_keys(keys)
        if not set(codes)<=self._session.keys:raise ValueError('Some keys are unavailable in this virtual input session.')
        return codes

    def _down(self,codes):
        self._session.check()
        try:
            for code in codes:
                self._session.check()
                if code not in self._session.ctx.held_codes():
                    self._session.ctx.emit([[E.EV_KEY,code,1]])
                self._persistent.add(code)
            self._session.check()
        except BaseException:
            self.release_inputs()
            raise

    def _up(self,codes):
        for code in reversed(codes):
            if code in self._session.ctx.held_codes():
                self._session.ctx.emit([[E.EV_KEY,code,0]])
            self._persistent.discard(code)

    def key_code(self,key):
        """Convert one Linux key name into its native numeric code."""
        codes=self._key_codes(key)
        if len(codes)!=1:raise ValueError('Specify one keyboard key.')
        return codes[0]

    def key_down(self,keys):
        """Hold a key/chord across API calls until key_up or cleanup."""
        self._down(self._key_codes(keys))

    def key_up(self,keys):
        """Release keys previously held by this virtual session."""
        self._up(self._key_codes(keys))

    def key_held(self,keys):
        """Whether all keys in a chord are held virtually, not physically."""
        return set(self._key_codes(keys))<=self._session.ctx.held_codes()

    def type_text(self,text,interval=None,*,layout='uk'):
        """Type UK/US QWERTY text; requires matching desktop layout and Caps Lock off."""
        from deckmacro_text_keys import text_codes
        if interval is None:interval=self._timing['text_interval']
        number(interval,0,2)
        chords=text_codes(text,layout)
        if any(c not in self._session.keys for chord in chords for c in chord):
            raise ValueError('Text requires a key unavailable in this virtual session.')
        if self._session.ctx.held_codes()-MOUSE_BUTTONS:
            raise ValueError('Release virtual keyboard holds before typing text.')
        for codes in chords:
            self._session.check()
            self._session.ctx.hold(codes,.035)
            self._sleep(interval)

    def mouse_down(self,button='LEFT'):
        self._down([self._button(button)])

    def mouse_up(self,button='LEFT'):
        self._up([self._button(button)])

    def mouse_held(self,button='LEFT'):
        return self._button(button) in self._session.ctx.held_codes()

    def release_inputs(self):
        """Release every virtual key and mouse button, including explicit holds."""
        self._persistent.clear()
        error=self._session.ctx.release_all()
        if error:raise RuntimeError(error)

    def press(self, keys, duration=None):
        """Press one or more keys using strings such as 'CTRL+A' or 'W'."""
        self.hold(keys,self._timing['key_duration'] if duration is None else duration)

    def hold(self, keys, seconds):
        self.action('hold', target='keyboard', codes=parse_keys(keys), duration=seconds)

    def click(self, button='LEFT', duration=None):
        if duration is None:duration=self._timing['mouse_duration']
        number(duration,.05,86400)
        self._session.check()
        self._session.ctx.hold([self._button(button)],duration)
        self._session.check()

    def double_click(self,button='LEFT',interval=.08):
        number(interval,0,2)
        self.click(button);self._sleep(interval);self.click(button)

    def drag_to(self,x,y,button='LEFT',duration=.3):
        """Drag to a logical desktop point, retaining any pre-existing hold."""
        integer(x,-100000,100000);integer(y,-100000,100000);number(duration,.05,3600)
        already=self.mouse_held(button)
        if not already:self.mouse_down(button)
        try:self.move_to(x,y,duration)
        finally:
            if not already:self.mouse_up(button)

    def mouse_position(self):
        """Return logical desktop X,Y where the compositor supports querying."""
        self._session.ensure_absolute()
        result=tuple(self._session.absolute.position())
        self._session.check()
        return result

    def move(self, dx, dy, duration=None):
        if duration is None:duration=self._timing['move_duration']
        self.action('move', x=dx, y=dy, duration=duration)

    def move_to(self, x, y, duration=None):
        if duration is None:duration=self._timing['move_duration']
        self.action('position', x=x, y=y, duration=duration)

    def scroll(self, steps):
        self.action('scroll', amount=steps)

    def scroll_horizontal(self,steps):
        integer(steps,-1000,1000)
        self._session.check()
        self._session.ctx.emit([[E.EV_REL,E.REL_HWHEEL,steps]])
        self._session.check()

    def wait_ms(self,milliseconds):
        number(milliseconds,0,86400000)
        self.wait(milliseconds/1000)

    def stop(self):
        """Request cooperative stop and end the script."""
        self._session.stop.set()
        self.release_inputs()
        raise Cancelled('Automation stopped.')

    def wait(self, seconds):
        number(seconds, 0, 86400)
        self._session.check()
        deadline=time.monotonic()+seconds
        # Event callbacks can run here, never inside a native action or while
        # another user callback is executing.
        while True:
            remaining=max(0,deadline-time.monotonic())
            self._events.poll(self._session.stop,min(.05,remaining))
            self._session.check()
            if time.monotonic()>=deadline:break

    def list_macros(self):
        """List named macro modules (no execution)."""
        return self._library.names()

    def available_actions(self):
        """List native action IDs loaded in this execution registry."""
        return sorted(self._session.registry.actions)

    def run_macro(self, name):
        """Load a named Studio module, including all linked children."""
        self.action(CALL, name=name)

    def run_file(self, path):
        self.run_actions(read_macro(Path(path).expanduser()))

    def _capture(self,timeout=8):
        self._session.ensure_vision()
        frame=self._session.vision.capture(self._session.stop,timeout)
        self._session.check()
        return frame

    def _region(self,frame,region):
        if region is None:return (0,0,frame.width,frame.height)
        if not isinstance(region,(tuple,list)) or len(region)!=4:raise ValueError('Region must be (x,y,width,height).')
        x,y,w,h=region
        for n in (x,y):integer(n,0,32767)
        for n in (w,h):integer(n,1,32767)
        if x+w>frame.width or y+h>frame.height:raise ValueError('Region outside the selected monitor screenshot.')
        return x,y,w,h

    def _point(self,point,frame,desktop_coordinates):
        if point is None:return None
        if desktop_coordinates:
            from plugins.vision.reactions import logical_point
            return logical_point(point,(frame.width,frame.height),self._session.vision.backend.monitor_bounds)
        return point


    def _ocr_frame(self,frame,region,*,profile=None,threshold=None,polarity="light",
                   alphabet=None,min_confidence=.65,deadline=None,adaptive=False):
        if type(adaptive) is not bool:raise ValueError("adaptive must be boolean.")
        if adaptive:
            from plugins.vision.ocr_adaptive import read_adaptive as read
        else:
            from plugins.vision.ocr import read
        region=self._region(frame,region) if region is not None else None
        def check():
            self._session.check()
            if deadline is not None and time.monotonic()>=deadline:
                raise TimeoutError('OCR time budget exhausted.')
        if region is None:raise ValueError('Specify a small OCR region (x,y,width,height).')
        check()
        result=read(frame,region,profile=profile,threshold=threshold,polarity=polarity,
                    alphabet=alphabet,min_confidence=min_confidence,check=check)
        check()
        return result

    def ocr(self,region,*,profile=None,threshold=None,polarity="light",alphabet=None,
            min_confidence=.65,detailed=False,adaptive=False):
        """Read a small high-contrast Latin text region; None on uncertain text."""
        if type(detailed) is not bool:raise ValueError('detailed must be boolean.')
        frame=self._capture()
        result=self._ocr_frame(frame,region,profile=profile,threshold=threshold,polarity=polarity,
                               alphabet=alphabet,min_confidence=min_confidence,deadline=time.monotonic()+8,adaptive=adaptive)
        return result.as_dict() if detailed else result.text if result.verified else None

    def ocr_find(self,text,region,*,profile=None,threshold=None,polarity="light",
                 min_confidence=.65,case_sensitive=False,desktop_coordinates=False):
        """Return centre of recognised text, or None. Does not click."""
        from plugins.vision.ocr import find
        if type(desktop_coordinates) is not bool:raise ValueError('desktop_coordinates must be boolean.')
        frame=self._capture()
        result=self._ocr_frame(frame,region,profile=profile,threshold=threshold,polarity=polarity,
                               min_confidence=min_confidence,deadline=time.monotonic()+8)
        hit=find(result,text,case_sensitive=case_sensitive)
        self._session.check()
        return self._point(hit,frame,desktop_coordinates)

    def ocr_wait(self,text,region,timeout=30,interval=.2,*,profile=None,threshold=None,
                 polarity="light",min_confidence=.65,case_sensitive=False,
                 desktop_coordinates=False,confirmations=2):
        """Wait for matching text in consecutive frames; return centre or None."""
        from plugins.vision.ocr import find
        number(timeout,.1,300);number(interval,.1,30);integer(confirmations,1,10)
        if type(desktop_coordinates) is not bool:raise ValueError('desktop_coordinates must be boolean.')
        self._session.ensure_vision()
        deadline=time.monotonic()+timeout
        stable=0;previous=None
        while self.running():
            remaining=deadline-time.monotonic()
            if remaining<=0:return None
            try:
                frame=self._capture(min(8,remaining))
                result=self._ocr_frame(frame,region,profile=profile,threshold=threshold,polarity=polarity,
                                       min_confidence=min_confidence,deadline=deadline)
                hit=find(result,text,case_sensitive=case_sensitive)
            except TimeoutError:return None
            self._session.check()
            if time.monotonic()>=deadline:return None
            if hit is None:stable=0
            elif previous is not None and max(abs(a-b) for a,b in zip(hit,previous))<=8:
                stable+=1
            else:stable=1
            previous=hit
            if stable>=confirmations:return self._point(hit,frame,desktop_coordinates)
            self.wait(min(interval,max(0,deadline-time.monotonic())))
        self._session.check()

    def ocr_number(self,region,*,profile=None,threshold=None,polarity="light",min_confidence=.65):
        """Read an unambiguous signed integer or decimal, or None."""
        import re
        value=self.ocr(region,profile=profile,threshold=threshold,polarity=polarity,
                       alphabet="0123456789.+-",min_confidence=min_confidence)
        if value is None or re.fullmatch(r"[+-]?[0-9]+(?:\.[0-9]+)?",value) is None:return None
        return float(value) if "." in value else int(value)

    def ocr_train(self,region,text,profile,*,threshold=None,polarity="light"):
        """Learn labelled glyph examples into a local JSON font profile."""
        from plugins.vision.ocr import train_profile
        frame=self._capture()
        if region is None:raise ValueError('Specify a small OCR training region.')
        region=self._region(frame,region)
        deadline=time.monotonic()+8
        def check():
            self._session.check()
            if time.monotonic()>=deadline:raise TimeoutError('OCR training time budget exhausted.')
        return train_profile(frame,region,text,profile,threshold=threshold,polarity=polarity,check=check)

    def screen_size(self):
        frame=self._capture()
        return frame.width,frame.height

    def screen_bounds(self):
        self._session.ensure_vision()
        bounds=self._session.vision.backend.monitor_bounds
        if bounds is None:raise RuntimeError('Monitor geometry unavailable.')
        return tuple(bounds)

    def sample_pixels(self,points):
        """Read several RGB pixels from one shared screenshot."""
        if not isinstance(points,(list,tuple)) or not points or len(points)>10000:
            raise ValueError('Specify 1–10,000 (x,y) points.')
        for point in points:
            if not isinstance(point,(list,tuple)) or len(point)!=2:raise ValueError('Each point must be (x,y).')
            integer(point[0],0,32767);integer(point[1],0,32767)
        frame=self._capture()
        return [tuple(frame.pixel(x,y)) for x,y in points]

    def find_pixel(self,colour,region=None,tolerance=0,*,desktop_coordinates=False):
        """Return the first matching RGB pixel in a screenshot or region."""
        from plugins.vision.detection import parse_colour
        from plugins.vision.reactions import find_colour
        target=parse_colour(colour);integer(tolerance,0,255)
        frame=self._capture()
        hit=find_colour(frame,target,tolerance,self._region(frame,region),self._session.stop,time.monotonic()+8)
        self._session.check()
        return self._point(hit,frame,desktop_coordinates)

    def wait_for_colour(self,colour,region=None,timeout=30,interval=.2,tolerance=0,*,desktop_coordinates=False):
        from plugins.vision.detection import parse_colour
        from plugins.vision.reactions import find_colour
        target=parse_colour(colour);integer(tolerance,0,255)
        number(timeout,1,300);number(interval,.1,30)
        self._session.ensure_vision()
        deadline=time.monotonic()+timeout
        while self.running():
            remaining=deadline-time.monotonic()
            if remaining<=0:return None
            try:
                frame=self._capture(min(8,remaining))
                hit=find_colour(frame,target,tolerance,self._region(frame,region),self._session.stop,deadline)
            except TimeoutError:return None
            self._session.check()
            if time.monotonic()>=deadline:return None
            if hit is not None:return self._point(hit,frame,desktop_coordinates)
            self.wait(min(interval,max(0,deadline-time.monotonic())))
        self._session.check()

    def screenshot(self,path,region=None,*,overwrite=False):
        """Save an explicitly requested PNG of the selected shared monitor."""
        from plugins.vision.tools import crop_frame, encode_png
        target=Path(path).expanduser().resolve()
        if target.suffix.lower()!='.png':raise ValueError('Screenshot path must end with .png.')
        if type(overwrite) is not bool:raise ValueError('overwrite must be boolean.')
        if target.exists() and not overwrite:raise FileExistsError(target)
        frame=self._capture()
        if region is not None:frame=crop_frame(frame,*self._region(frame,region))
        data=encode_png(frame)
        self._session.check()
        with target.open('wb' if overwrite else 'xb') as f:f.write(data)
        return str(target)

    def pixel(self, x, y):
        """RGB tuple at a screenshot pixel (not necessarily desktop coordinates)."""
        from deckmacro_core import integer
        integer(x, 0, 32767); integer(y, 0, 32767)
        self._session.ensure_vision()
        frame = self._session.vision.capture(self._session.stop, 8)
        result = tuple(frame.pixel(x, y))
        self._session.check()
        return result

    def pixel_matches(self, x, y, colour, tolerance=0):
        from plugins.vision.detection import parse_colour
        from deckmacro_core import integer
        integer(tolerance, 0, 255)
        target = parse_colour(colour)
        return max(abs(a-b) for a,b in zip(self.pixel(x,y), target)) <= tolerance

    def wait_for_pixel(self, x, y, colour, timeout=30, interval=.2, tolerance=0):
        from plugins.vision.detection import parse_colour, pixel_matches
        from deckmacro_core import integer
        integer(x,0,32767); integer(y,0,32767); integer(tolerance,0,255)
        target=parse_colour(colour)
        number(timeout,1,300); number(interval,.1,30)
        self._session.ensure_vision()
        deadline=time.monotonic()+timeout
        while self.running():
            remaining=deadline-time.monotonic()
            if remaining<=0:return False
            try:frame=self._session.vision.capture(self._session.stop,min(8,remaining))
            except TimeoutError:return False
            self._session.check()
            if time.monotonic()<deadline and pixel_matches(frame,x,y,target,tolerance):return True
            self.wait(min(interval,max(0,deadline-time.monotonic())))
        self._session.check()

    def find_image(self, path, *, desktop_coordinates=False, region=None):
        """Exact PNG search; return its centre or None. Opt into logical desktop coordinates."""
        from plugins.vision.detection import load_png, find_image
        from plugins.vision.tools import crop_frame
        self._session.ensure_vision()
        stop = self._session.stop
        template = load_png(Path(path).expanduser().resolve(), stop)
        frame = self._session.vision.capture(stop, 8)
        x,y,w,h=self._region(frame,region)
        source=frame if region is None else crop_frame(frame,x,y,w,h)
        point=find_image(source,template,stop,time.monotonic()+8)
        self._session.check()
        if point is None:return None
        centre=(x+point[0]+template.width//2,y+point[1]+template.height//2)
        return self._point(centre,frame,desktop_coordinates)

    def wait_for_image(self, path, timeout=30, interval=.2, *, desktop_coordinates=False, region=None):
        from plugins.vision.detection import load_png, find_image
        from plugins.vision.tools import crop_frame
        number(timeout, 1, 300)
        number(interval, .1, 30)
        self._session.ensure_vision()
        stop = self._session.stop
        template = load_png(Path(path).expanduser().resolve(), stop)
        deadline = time.monotonic()+timeout
        while self.running():
            remaining = deadline-time.monotonic()
            if remaining <= 0: return None
            try:
                frame = self._session.vision.capture(stop, min(8,remaining))
                x,y,w,h=self._region(frame,region)
                source=frame if region is None else crop_frame(frame,x,y,w,h)
                point = find_image(source, template, stop, deadline)
            except TimeoutError:
                return None
            self._session.check()
            if time.monotonic() >= deadline: return None
            if point is not None:
                centre = (x+point[0]+template.width//2, y+point[1]+template.height//2)
                return self._point(centre,frame,desktop_coordinates)
            self.wait(min(interval, max(0,deadline-time.monotonic())))
        self._session.check()
