"""Opt-in passive physical state and edge events; no grabs, no history, no injection."""
from dataclasses import dataclass
import glob
import os
import select
import threading
import time

from evdev import InputDevice
from deckmacro_core import E, MOUSE_BUTTONS, parse_keys
from deckmacro_script_hotkeys import MODIFIERS

MOUSE_ALIASES = {'MOUSE_'+n:getattr(E,'BTN_'+n) for n in ('LEFT','RIGHT','MIDDLE','SIDE','EXTRA','FORWARD','BACK','TASK')}
WHEEL = {'WHEEL_UP':(E.REL_WHEEL,1),'WHEEL_DOWN':(E.REL_WHEEL,-1),
         'WHEEL_RIGHT':(E.REL_HWHEEL,1),'WHEEL_LEFT':(E.REL_HWHEEL,-1)}

def physical_paths():
    return sorted(p for p in glob.glob('/dev/input/event*')
        if '/virtual/' not in os.path.realpath('/sys/class/input/'+os.path.basename(p)+'/device'))

def parse_input(chord, *, wheel=False):
    if not isinstance(chord,str):raise ValueError('Input name must be a string.')
    codes=[]
    parts=chord.upper().split('+')
    if not 1<=len(parts)<=8:raise ValueError('Use one to eight input names.')
    for i,part in enumerate(parts):
        part=part.strip()
        if part in WHEEL:
            if not wheel or i!=len(parts)-1:raise ValueError('Wheel directions are event triggers, not held buttons.')
            code=WHEEL[part]
        elif part in MOUSE_ALIASES:code=MOUSE_ALIASES[part]
        elif part.startswith('BTN_'):
            code=E.ecodes.get(part)
            if not isinstance(code,int) or code<=0:raise ValueError('Unknown button: '+part)
        else:code=parse_keys(part)[0]
        if code in codes:raise ValueError('Repeated input in chord.')
        codes.append(code)
    return tuple(codes)

def _physical_device(d):
    return 'deckmacro' not in str(d.name).lower()

def _identity(d):
    return (d.name,getattr(d,'phys',None),getattr(d,'uniq',None),str(getattr(d,'info',None)))

def _caps(d):
    return {kind:{entry[0] if isinstance(entry,tuple) else entry for entry in entries}
            for kind,entries in d.capabilities().items()}

def _controller(caps):
    keys=caps.get(E.EV_KEY,set())
    # Joystick/gamepad button range, excluding ordinary mouse/keyboard buttons.
    return bool(caps.get(E.EV_ABS)) and any(E.BTN_JOYSTICK<=c<E.BTN_DIGI for c in keys)

@dataclass
class InputBinding:
    chord: str
    codes: tuple
    event: str
    callback: object
    device: object
    when: object
    identity: object=None
    enabled: bool=True
    generation: int=0

class PhysicalInputs:
    def __init__(self,stop,hooks,*,device_factory=InputDevice,paths=physical_paths,selector=select.select):
        self.stop=stop;self.hooks=hooks
        self.factory=device_factory;self.paths=paths;self.selector=selector
        self.lock=threading.Lock();self.bindings={};self.next_id=1
        self.closed=threading.Event();self.thread=None
        self.error=None;self.ready=threading.Event()
        self.revision=0;self.scanned_revision=-1;self.epochs={}

    def _open(self,device=None):
        """Only currently enumerated physical paths; never open arbitrary paths."""
        paths=list(self.paths())
        if device is not None:
            if not isinstance(device,str) or device not in paths:raise RuntimeError('Selected physical device is unavailable. Run input_devices() again.')
            paths=[device]
        for path in paths:
            d=None
            try:
                d=self.factory(path)
                if not _physical_device(d):continue
                yield path,d,_caps(d)
            except OSError:continue
            finally:
                if d is not None:d.close()

    def devices(self):
        result=[]
        for path,d,caps in self._open():
            keys=caps.get(E.EV_KEY,set());rel=caps.get(E.EV_REL,set())
            kinds=[]
            if E.KEY_A in keys or E.KEY_F12 in keys:kinds.append('keyboard')
            if keys & MOUSE_BUTTONS or E.REL_X in rel:kinds.append('mouse')
            if _controller(caps):kinds.append('controller')
            if not kinds and keys:kinds.append('buttons')
            if kinds:result.append({'path':path,'name':d.name,'kinds':kinds})
        return result

    def held(self,chord,device=None):
        codes=set(parse_input(chord))
        supported=set();held=set()
        for _,d,caps in self._open(device):
            match=codes & caps.get(E.EV_KEY,set())
            if not match:continue
            try:state=set(d.active_keys()) & match
            except OSError:continue
            supported.update(match);held.update(state)
        if not codes<=supported:raise RuntimeError('Requested input is not available on a readable physical device.')
        return codes<=held

    def axis(self,axis,device=None,normalized=True):
        if not isinstance(axis,str) or type(normalized) is not bool:raise ValueError('Specify an ABS axis name and boolean normalized.')
        code=E.ecodes.get(axis.upper() if axis.upper().startswith('ABS_') else 'ABS_'+axis.upper())
        if not isinstance(code,int):raise ValueError('Unknown controller axis.')
        hits=[]
        for _,d,caps in self._open(device):
            if not _controller(caps) or code not in caps.get(E.EV_ABS,set()):continue
            try:info=d.absinfo(code)
            except OSError:continue
            if info is not None:hits.append(info)
        if len(hits)!=1:raise RuntimeError('Select one readable controller exposing that axis using input_devices().')
        info=hits[0]
        if not normalized:return info.value
        if info.max<=info.min:raise RuntimeError('Controller axis range is invalid.')
        return max(-1.,min(1.,2*(info.value-info.min)/(info.max-info.min)-1))

    def _validate_trigger(self,chord,event,device):
        codes=parse_input(chord,wheel=True)
        if any(c not in MODIFIERS for c in codes[:-1]):raise ValueError('Use modifier(s) plus one trigger.')
        if any(c in self.hooks.reserved for c in codes if isinstance(c,int)):raise ValueError('Stop, emergency and configured shortcuts are reserved.')
        if event not in ('press','release'):raise ValueError('event must be press or release.')
        primary=codes[-1]
        if isinstance(primary,tuple) and event!='press':raise ValueError('Wheel triggers have no release.')
        # Require a currently available primary and modifiers. A device filter
        # constrains the entire chord; use no filter for keyboard+mouse combos.
        supported=set();identity=None
        for _,d,caps in self._open(device):
            if device is not None:identity=_identity(d)
            supported.update(caps.get(E.EV_KEY,set()) & set(c for c in codes if isinstance(c,int)))
            if isinstance(primary,tuple) and primary[0] in caps.get(E.EV_REL,set()):supported.add(primary)
        if not set(codes)<=supported:raise RuntimeError('Trigger is not available on readable physical devices.')
        return codes,identity

    def bind(self,chord,callback,*,event='press',device=None,when=None):
        if not callable(callback) or (when is not None and not callable(when)):raise TypeError('Callback and optional predicate must be callable.')
        codes,identity=self._validate_trigger(chord,event,device)
        with self.lock:
            if len(self.bindings)>=64:raise ValueError('At most 64 input bindings per script.')
            ident=self.next_id;self.next_id+=1
            self.bindings[ident]=InputBinding(chord,codes,event,callback,device,when,identity)
            self.revision+=1;revision=self.revision
            self.ready.clear()
            if self.thread is None:
                self.thread=threading.Thread(target=self._watch,name='DeckMacro input events',daemon=True)
                self.thread.start()
        deadline=time.monotonic()+1.5
        while not self.stop.is_set() and time.monotonic()<deadline:
            self.ready.wait(.03)
            with self.lock:
                if self.scanned_revision>=revision:return ident
        self.unbind(ident)
        raise RuntimeError('Physical input event listener did not become ready.')

    def unbind(self,ident):
        with self.lock:
            found=self.bindings.pop(ident,None) is not None
            if found:self.revision+=1
            return found

    def enable(self,ident,enabled=True):
        if type(enabled) is not bool:raise ValueError('enabled must be boolean.')
        with self.lock:
            b=self.bindings.get(ident)
            if b is None:return False
            b.enabled=enabled;b.generation+=1
            return True

    def list_bindings(self):
        with self.lock:return [{'id':i,'chord':b.chord,'event':b.event,'device':b.device,'enabled':b.enabled} for i,b in self.bindings.items()]

    def _dispatch(self,trigger,event,path,local,global_,identity):
        with self.lock:
            epoch=self.epochs.get(path)
            entries=[(i,b,b.generation) for i,b in self.bindings.items() if b.enabled and b.event==event
                and b.codes[-1]==trigger and (b.device is None or (b.device==path and b.identity==identity))
                and set(b.codes[:-1]) <= (local if b.device else global_)]
        for ident,b,generation in entries:
            def invoke(ident=ident,b=b,generation=generation):
                with self.lock:valid=self.bindings.get(ident) is b and b.enabled and b.generation==generation and self.epochs.get(path)==epoch
                if valid and (b.when is None or b.when()):b.callback()
            self.hooks.enqueue(invoke)

    def _watch(self):
        devices={};states={};specs={};desynced=set();next_scan=0;last_interest=None
        def remove(path):
            d=devices.pop(path,None);states.pop(path,None);specs.pop(path,None);desynced.discard(path)
            if d is not None:
                with self.lock:self.epochs[path]=self.epochs.get(path,0)+1
                try:d.close()
                except OSError:pass
        try:
            while not self.closed.is_set() and not self.stop.is_set():
                with self.lock:
                    bindings=list(self.bindings.values());revision=self.revision
                keys={c for b in bindings for c in b.codes if isinstance(c,int)}
                wheels={c[0] for b in bindings for c in b.codes if isinstance(c,tuple)}
                interest=(frozenset(keys),frozenset(wheels))
                now=time.monotonic()
                if interest!=last_interest or now>=next_scan:
                    if interest!=last_interest:
                        for p in list(devices):remove(p)
                    last_interest=interest;next_scan=now+.5
                    wanted=set(self.paths()) if bindings else set()
                    for p in set(devices)-wanted:remove(p)
                    for p in sorted(wanted-set(devices)):
                        d=None
                        try:
                            d=self.factory(p)
                            if not _physical_device(d):continue
                            caps=_caps(d)
                            k=keys & caps.get(E.EV_KEY,set());w=wheels & caps.get(E.EV_REL,set())
                            if not k and not w:continue
                            states[p]=set(d.active_keys()) & k if k else set()
                            specs[p]=(k,w)
                            devices[p]=d
                            with self.lock:self.epochs[p]=self.epochs.get(p,0)+1
                            d=None
                        except OSError:continue
                        finally:
                            if d is not None:d.close()
                with self.lock:
                    self.scanned_revision=revision
                    if revision==self.revision:self.ready.set()
                if not devices:
                    self.closed.wait(.05);continue
                try:ready,_,_=self.selector(list(devices.values()),[],[],.05)
                except (OSError,ValueError):
                    for p in list(devices):remove(p)
                    next_scan=0;continue
                for d in ready:
                    p=d.path
                    if p not in devices:continue
                    try:batch=list(d.read())
                    except BlockingIOError:continue
                    except OSError:remove(p);next_scan=0;continue
                    k,w=specs[p]
                    for ev in batch:
                        if self.closed.is_set() or self.stop.is_set():break
                        if ev.type==E.EV_SYN and ev.code==E.SYN_DROPPED:
                            desynced.add(p)
                            with self.lock:self.epochs[p]=self.epochs.get(p,0)+1
                            continue
                        if p in desynced:
                            if ev.type==E.EV_SYN and ev.code==E.SYN_REPORT:
                                try:states[p]=set(d.active_keys()) & k
                                except OSError:states[p].clear()
                                desynced.discard(p)
                            continue
                        if ev.type==E.EV_KEY and ev.code in k:
                            old=ev.code in states[p]
                            if ev.value==1 and not old:states[p].add(ev.code);event='press'
                            elif ev.value==0 and old:states[p].discard(ev.code);event='release'
                            else:continue
                            self._dispatch(ev.code,event,p,states[p],set().union(*states.values()),_identity(d))
                        elif ev.type==E.EV_REL and ev.code in w and ev.value:
                            self._dispatch((ev.code,1 if ev.value>0 else -1),'press',p,states[p],set().union(*states.values()),_identity(d))
        except Exception as exc:
            self.error=str(exc)
            self.stop.set() # fail closed; existing independent stop listener remains separate
        finally:
            self.ready.set()
            for p in list(devices):remove(p)

    def close(self):
        self.closed.set()
        with self.lock:self.bindings.clear()
        if self.thread is not None and self.thread.is_alive():self.thread.join(timeout=1)
