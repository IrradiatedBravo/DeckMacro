"""Small cooperative, line-level debugger with private local JSON socket."""
import json
import select
import socket
import sys
from pathlib import Path

MAX_PACKET=524288
class DebugStopped(Exception):
    pass

class Channel:
    """One sender and one receiver; each message is a bounded JSON line."""
    def __init__(self,sock):
        self.sock=sock
        self.buffer=bytearray()
    def send(self,data):
        raw=(json.dumps(data,ensure_ascii=True)+'\n').encode()
        if len(raw)>MAX_PACKET: raise ValueError('Debugger packet too large.')
        self.sock.sendall(raw)
    def receive(self,timeout=None):
        while True:
            i=self.buffer.find(b'\n')
            if i>=0:
                if i>MAX_PACKET:raise ValueError('Debugger packet too large.')
                data=bytes(self.buffer[:i]);del self.buffer[:i+1]
                return json.loads(data)
            if len(self.buffer)>MAX_PACKET:raise ValueError('Debugger packet too large.')
            if not select.select([self.sock],[],[],timeout)[0]:return None
            chunk=self.sock.recv(8192)
            if not chunk:raise EOFError('Debugger disconnected.')
            self.buffer.extend(chunk)
    def close(self):
        try:self.sock.shutdown(socket.SHUT_RDWR)
        except OSError:pass
        self.sock.close()

def display_value(value,depth=0):
    """Bounded locals display; avoid calling arbitrary user-defined __repr__."""
    cls=type(value)
    if cls is str:return repr(value[:160])+('…' if len(value)>160 else '')
    if cls is bytes:return repr(value[:80])+('…' if len(value)>80 else '')
    if cls in (int,float,bool,type(None)):
        try:return str(value)[:160]
        except ValueError:return '<large number>'
    if depth>=2:return '<'+cls.__name__+'>'
    if cls in (list,tuple):
        left,right=('[' ,']') if cls is list else ('(',')')
        return left+', '.join(display_value(x,depth+1) for x in value[:6])+(', …' if len(value)>6 else '')+right
    if cls is dict:
        from itertools import islice
        return '{'+', '.join(display_value(k,depth+1)+': '+display_value(v,depth+1) for k,v in islice(value.items(),6))+(', …' if len(value)>6 else '')+'}'
    return '<'+cls.__name__+'>'

class LineDebugger:
    def __init__(self,channel,main_path,breakpoints,stop,resume_delay=0):
        self.channel,self.stop=channel,stop
        self.main=str(Path(main_path).resolve())
        self.breakpoints={str(Path(k).resolve()):set(v) for k,v in breakpoints.items()}
        self.watched={self.main,*self.breakpoints}
        self.step=True
        self.resume_delay=resume_delay
    def _file(self,frame):
        # Paths from Python code objects are stable during a run.
        return frame.f_code.co_filename
    def check(self):
        if self.stop.is_set():raise DebugStopped('Debug stopped.')
    def trace(self,frame,event,arg):
        path=self._file(frame)
        if path not in self.watched:return None
        self.check()
        if event=='line' and (self.step or frame.f_lineno in self.breakpoints.get(path,())):
            self.step=False
            items=[]
            for name,value in frame.f_locals.items():
                if name.startswith('__'):continue
                items.append([name[:80],display_value(value)[:250]])
                if len(items)>=80:break
            stack=[];current=frame
            while current is not None and len(stack)<16:
                if self._file(current) in self.watched:
                    stack.append([self._file(current),current.f_lineno,current.f_code.co_name])
                current=current.f_back
            self.channel.send({'event':'paused','path':path,'line':frame.f_lineno,'locals':items,'stack':stack})
            while True:
                self.check()
                command=self.channel.receive(.1)
                if command is None:continue
                action=command.get('command')
                if action=='stop':raise DebugStopped('Debug stopped.')
                if action in ('step','continue'):
                    self.step=action=='step'
                    for seconds in range(self.resume_delay,0,-1):
                        print(f'Debug resume in {seconds}… Switch to the target window.',flush=True)
                        if self.stop.wait(1):raise DebugStopped('Debug stopped.')
                    break
                if action=='breakpoints':
                    self.breakpoints={str(Path(k).resolve()):set(v) for k,v in command.get('values',{}).items()}
                    self.watched={self.main,*self.breakpoints}
        return self.trace
    def run(self,fn):
        previous=sys.gettrace()
        try:
            sys.settrace(self.trace)
            return fn()
        finally:sys.settrace(previous)
