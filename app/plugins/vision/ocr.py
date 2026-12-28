"""Region OCR: RGB -> foreground mask -> lines/glyphs -> neural classifier.

Designed for high-contrast, horizontally laid out Latin text in small
game/UI regions. No third-party package, network or image files at runtime.
Font profiles are labelled glyph examples, never unverified self-training.
"""
from dataclasses import dataclass
from functools import lru_cache
import base64
import json
import math
from pathlib import Path
import statistics
import tempfile
import os
import zlib
from .neural import DenseClassifier

ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789.,:;!?/+-=%$#()[]_"
SIZE = 16
FEATURE_COUNT = SIZE * SIZE + 3
MAX_PIXELS = 500_000
MAX_GLYPHS = 256
MAX_PROFILE_BYTES = 1_500_000
MAX_SAMPLES_PER_CHAR = 16
UNKNOWN = "�"


def _validate_region(frame, region):
    if (not isinstance(region, (tuple, list)) or len(region) != 4
            or any(type(v) is not int for v in region)):
        raise ValueError("OCR region must be (x, y, width, height) in capture pixels.")
    x, y, w, h = region
    if x < 0 or y < 0 or w < 1 or h < 1 or x+w > frame.width or y+h > frame.height:
        raise ValueError("OCR region lies outside the captured monitor.")
    if w*h > MAX_PIXELS:
        raise ValueError("OCR region exceeds 500,000 pixels; choose a smaller text area.")
    return x, y, w, h


def _otsu(hist, total):
    weighted = sum(i*n for i, n in enumerate(hist))
    count = amount = 0
    best = -1.
    threshold = 127
    for i, n in enumerate(hist):
        count += n
        amount += i*n
        if not count or count == total:
            continue
        between = (amount/count - (weighted-amount)/(total-count))**2 * count*(total-count)
        if between > best:
            best, threshold = between, i
    return threshold+1


def foreground_mask(frame, region, *, polarity="light", threshold=None, check=lambda: None):
    x, y, w, h = _validate_region(frame, region)
    if polarity not in ("light", "dark"):
        raise ValueError("polarity must be light or dark.")
    if threshold is not None and (type(threshold) is not int or not 1 <= threshold <= 255):
        raise ValueError("threshold must be None or an integer 1–255.")
    rgb = frame.rgb
    gray = bytearray(w*h)
    hist = [0]*256
    for j in range(h):
        check()
        offset = ((y+j)*frame.width+x)*3
        for i in range(w):
            p = offset+3*i
            v = (77*rgb[p]+150*rgb[p+1]+29*rgb[p+2]) >> 8
            if polarity == "dark":
                v = 255-v
            gray[j*w+i] = v
            hist[v] += 1
    # Explicit threshold refers to the chosen foreground brightness
    # (for dark text, inverted luminance). Reject flat/no-contrast crops.
    occupied = [i for i, n in enumerate(hist) if n]
    if len(occupied) < 2 or occupied[-1]-occupied[0] < 25:
        return bytes(w*h), w, h
    cutoff = _otsu(hist,w*h) if threshold is None else threshold
    mask = bytes(v >= cutoff for v in gray)
    if sum(mask) > w*h*.62:
        return bytes(w*h), w, h
    return mask, w, h


def _runs(flags):
    start = None
    for i, v in enumerate(flags):
        if v and start is None:
            start = i
        if not v and start is not None:
            yield start, i
            start = None
    if start is not None:
        yield start, len(flags)


def _tight(mask, w, box):
    x0,y0,x1,y1=box
    xs,ys=[],[]
    for y in range(y0,y1):
        for x in range(x0,x1):
            if mask[y*w+x]:
                xs.append(x);ys.append(y)
    if not xs:
        return None
    return min(xs),min(ys),max(xs)+1,max(ys)+1


def segment(mask, w, h, *, check=lambda: None):
    """Return [(line_bbox, glyph_bboxes)] in reading order, exclusive ends."""
    rows = list(_runs([any(mask[y*w:(y+1)*w]) for y in range(h)]))
    if not rows:
        return []
    typical = statistics.median(b-a for a,b in rows)
    merged = []
    for a,b in rows:
        # A detached dot or accent may occupy its own short row run.
        if merged:
            c,d=merged[-1]
            gap=a-d
            if (gap <= 1 or (gap <= max(2,typical*.30)
                             and min(d-c,b-a) <= max(2,typical*.35))):
                merged[-1]=(c,b)
                continue
        merged.append((a,b))
    lines=[]
    glyph_total=0
    for y0,y1 in merged:
        check()
        xs=[False]*w
        for y in range(y0,y1):
            check()
            for x in range(w):
                if mask[y*w+x]:
                    xs[x]=True
        glyphs=[]
        for a,b in _runs(xs):
            check()
            box=_tight(mask,w,(a,y0,b,y1))
            if box is None:
                continue
            glyph_total+=1
            if glyph_total>MAX_GLYPHS:
                raise ValueError("Too many OCR glyphs; narrow the text region.")
            glyphs.append(box)
        if glyphs:
            lines.append(((glyphs[0][0],y0,glyphs[-1][2],y1),glyphs))
    return lines


def glyph_features(mask, w, box, line_box):
    """Aspect-preserving 16×16 sampled coverage + height and baseline cues."""
    x0,y0,x1,y1=box
    gw,gh=x1-x0,y1-y0
    scale=(SIZE-2)/max(gw,gh)
    dw,dh=max(1,round(gw*scale)),max(1,round(gh*scale))
    left,top=(SIZE-dw)//2,(SIZE-dh)//2
    out=[0.]*(SIZE*SIZE)
    # Four subpixel samples reduce aliasing on small raster glyphs.
    for dy in range(dh):
        for dx in range(dw):
            count=0
            for oy in (.25,.75):
                sy=y0+min(gh-1,int((dy+oy)*gh/dh))
                for ox in (.25,.75):
                    sx=x0+min(gw-1,int((dx+ox)*gw/dw))
                    count+=mask[sy*w+sx]
            out[(top+dy)*SIZE+left+dx]=count*.25
    ly0,ly1=line_box[1],line_box[3]
    lh=max(1,ly1-ly0)
    out.extend((min(1.,gw/gh/2), min(1.,gh/lh), (y0-ly0)/lh))
    return out


@lru_cache(maxsize=1)
def default_model():
    from .ocr_model import MODEL_B85
    data=json.loads(zlib.decompress(base64.b85decode(MODEL_B85)).decode("utf-8"))
    model=DenseClassifier.from_dict(data)
    if model.labels != tuple(ALPHABET) or model.input_size != FEATURE_COUNT:
        raise ValueError("Bundled OCR model has incompatible dimensions.")
    return model


def _validate_profile(data):
    if not isinstance(data,dict) or data.get("version")!=1 or not isinstance(data.get("samples"),dict):
        raise ValueError("Invalid OCR font profile.")
    result={}
    for char,samples in data["samples"].items():
        if char not in ALPHABET or len(char)!=1 or not isinstance(samples,list) or len(samples)>MAX_SAMPLES_PER_CHAR:
            raise ValueError("Invalid OCR profile character or sample count.")
        result[char]=[]
        for vector in samples:
            if (not isinstance(vector,list) or len(vector)!=FEATURE_COUNT or any(
                    type(v) not in (int,float) or not 0<=v<=1 for v in vector)):
                raise ValueError("Invalid OCR profile feature vector.")
            result[char].append(vector)
    return result


@lru_cache(maxsize=8)
def _cached_profile(path, modified, size):
    with open(path,"rb") as f:
        data=f.read(MAX_PROFILE_BYTES+1)
    if len(data)>MAX_PROFILE_BYTES:
        raise ValueError("OCR font profile exceeds size limit.")
    return _validate_profile(json.loads(data))


def load_profile(profile):
    if profile is None:
        return {}
    path=Path(profile).expanduser().resolve()
    st=path.stat()
    if st.st_size>MAX_PROFILE_BYTES:
        raise ValueError("OCR font profile exceeds size limit.")
    return _cached_profile(str(path),st.st_mtime_ns,st.st_size)


def _classify(features, model, profile, allowed):
    # User-provided font examples take precedence only for a very close
    # and unambiguous shape. Otherwise use the general softmax classifier.
    if profile:
        distances=[]
        for char,samples in profile.items():
            if char not in allowed or not samples:
                continue
            d=min(sum((a-b)**2 for a,b in zip(features,v))/FEATURE_COUNT for v in samples)
            distances.append((d,char))
        distances.sort()
        if distances:
            distance,char=distances[0]
            runner=distances[1][0] if len(distances)>1 else 1.
            if distance <= .025 and runner-distance >= .012:
                return char, max(.70,1-distance*5), "profile", min(1.,(runner-distance)*10)
    probs=model.predict_proba(features)
    ranked=sorted(((v,c) for c,v in probs.items() if c in allowed),reverse=True)
    confidence,char=ranked[0]
    runner=max((p for c,p in probs.items() if c!=char),default=0.)
    return char,confidence,"neural",confidence-runner


@dataclass(frozen=True)
class Glyph:
    text: str
    confidence: float
    box: tuple
    source: str
    verified: bool


@dataclass(frozen=True)
class OCRLine:
    text: str
    box: tuple
    glyphs: tuple
    # One entry per text position. A space maps to None.
    char_map: tuple


@dataclass(frozen=True)
class OCRResult:
    text: str
    confidence: float
    verified: bool
    lines: tuple

    def as_dict(self):
        return {"text":self.text,"confidence":round(self.confidence,4),"verified":self.verified,
                "lines":[{"text":line.text,"box":line.box,
                          "glyphs":[{"text":g.text,"confidence":round(g.confidence,4),"box":g.box,
                                     "source":g.source,"verified":g.verified} for g in line.glyphs]}
                         for line in self.lines]}


def _offset(box,x,y):
    return (box[0]+x,box[1]+y,box[2]+x,box[3]+y)


def _space_cutoff(boxes, line):
    gaps=[b[0]-a[2] for a,b in zip(boxes,boxes[1:])]
    height=line[3]-line[1]
    near=sorted(gaps)[:max(1,len(gaps)//2)]
    baseline=statistics.median(near) if near else 1
    return max(3.,height*.30,baseline+max(2.,height*.16))


def read(frame, region, *, profile=None, threshold=None, polarity="light",
         alphabet=None, min_confidence=.65, check=lambda: None, model=None):
    if type(min_confidence) not in (float,int) or not .5<=min_confidence<=1:
        raise ValueError("min_confidence must be in [0.5, 1].")
    if alphabet is not None and (not isinstance(alphabet,str) or not alphabet or set(alphabet)-set(ALPHABET)):
        raise ValueError("alphabet must contain supported OCR characters only.")
    allowed=set(ALPHABET if alphabet is None else alphabet)
    x,y,_,_=_validate_region(frame,region)
    mask,w,h=foreground_mask(frame,region,polarity=polarity,threshold=threshold,check=check)
    detected=segment(mask,w,h,check=check)
    if not detected:
        return OCRResult("",0.,False,())
    model=model or default_model()
    font=load_profile(profile)
    lines=[]
    for line_box,boxes in detected:
        cutoff=_space_cutoff(boxes,line_box)
        chars=[];glyphs=[];mapping=[]
        for i,box in enumerate(boxes):
            check()
            features=glyph_features(mask,w,box,line_box)
            char,confidence,source,margin=_classify(features,model,font,allowed)
            # Ambiguous characters are never reported as confirmed text.
            area=sum(sum(mask[row*w+box[0]:row*w+box[2]]) for row in range(box[1],box[3]))
            verified=area>=2 and confidence>=min_confidence and margin>=.08
            glyph=Glyph(char if verified else UNKNOWN,confidence,_offset(box,x,y),source,verified)
            if i:
                gap=box[0]-boxes[i-1][2]
                # Narrow glyphs (especially the digit 1) have extra side bearings.
                spacing=cutoff + (max(1., (line_box[3]-line_box[1])*.13) if glyphs[-1].text=="1" else 0.)
                if gap>=spacing:
                    chars.append(" ");mapping.append(None)
            chars.append(glyph.text);glyphs.append(glyph);mapping.append(glyph)
        lines.append(OCRLine("".join(chars),_offset(line_box,x,y),tuple(glyphs),tuple(mapping)))
    all_glyphs=[g for line in lines for g in line.glyphs]
    return OCRResult("\n".join(line.text for line in lines),min(g.confidence for g in all_glyphs),
                     all(g.verified for g in all_glyphs),tuple(lines))


def find(result, text, *, case_sensitive=False):
    if not isinstance(text,str) or not text.strip() or "\n" in text or UNKNOWN in text or any(c not in ALPHABET+" " for c in text):
        raise ValueError("Search text must be a nonempty single line.")
    if type(case_sensitive) is not bool:
        raise ValueError("case_sensitive must be boolean.")
    needle=text if case_sensitive else text.casefold()
    for line in result.lines:
        hay=line.text if case_sensitive else line.text.casefold()
        start=hay.find(needle)
        while start>=0:
            selected=[g for g in line.char_map[start:start+len(needle)] if g is not None]
            if selected and all(g.verified for g in selected):
                x0=min(g.box[0] for g in selected);y0=min(g.box[1] for g in selected)
                x1=max(g.box[2] for g in selected);y1=max(g.box[3] for g in selected)
                return ((x0+x1)//2,(y0+y1)//2)
            start=hay.find(needle,start+1)
    return None


def train_profile(frame, region, text, profile, *, threshold=None, polarity="light", check=lambda: None):
    """Calibrate a font from correctly labelled, visibly separated glyphs.

    No raw screenshots are saved. Existing examples are retained; mismatched
    segmentation is rejected before writing the profile.
    """
    if not isinstance(text,str) or not text.strip():
        raise ValueError("Training requires the exact visible text.")
    expected=["".join(c for c in line if not c.isspace()) for line in text.splitlines() if line.strip()]
    if any(c not in ALPHABET for line in expected for c in line):
        raise ValueError("Training text contains an unsupported character.")
    mask,w,h=foreground_mask(frame,region,polarity=polarity,threshold=threshold,check=check)
    detected=segment(mask,w,h,check=check)
    if len(detected)!=len(expected) or any(len(b)!=len(t) for (_,b),t in zip(detected,expected)):
        raise ValueError("Training glyph count differs from labelled text; crop tightly or adjust threshold.")
    path=Path(profile).expanduser().resolve()
    if path.suffix.lower()!=".json":
        raise ValueError("Use a .json path for the OCR font profile.")
    existing=load_profile(path) if path.exists() else {}
    samples={char:[v[:] for v in vectors] for char,vectors in existing.items()}
    added=0
    for (line,boxes),labels in zip(detected,expected):
        for box,char in zip(boxes,labels):
            check()
            vals=[round(v,4) for v in glyph_features(mask,w,box,line)]
            bucket=samples.setdefault(char,[])
            if vals not in bucket:
                bucket.append(vals)
                del bucket[:-MAX_SAMPLES_PER_CHAR]
                added+=1
    payload=json.dumps({"version":1,"samples":samples},separators=(",",":"))
    if len(payload.encode("utf-8"))>MAX_PROFILE_BYTES:
        raise ValueError("Font profile exceeds the size limit.")
    check()
    path.parent.mkdir(parents=True,exist_ok=True)
    temp=None
    try:
        with tempfile.NamedTemporaryFile(mode="w",encoding="utf-8",dir=path.parent,delete=False) as f:
            temp=Path(f.name)
            f.write(payload)
        check()
        os.replace(temp,path)
    finally:
        if temp is not None and temp.exists():
            temp.unlink()
    _cached_profile.cache_clear()
    return {"path":str(path),"characters":len(samples),"added_samples":added,"total_samples":sum(map(len,samples.values()))}
