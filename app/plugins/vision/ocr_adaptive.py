"""Experimental multi-threshold segmentation for small UI text.

Search plausible character boundaries instead of trusting one projection mask.
Pure Python, bounded by crop and line sizes, with cancellation checks.
"""
import math
from functools import lru_cache

from . import ocr

MAX_REGION = 32000
MAX_LINE_WIDTH = 240
MAX_LINE_HEIGHT = 32
MAX_CANDIDATES = 1600

def _masks(frame, region, threshold, polarity, check):
    # Local background removal using the neighbourhood's lower quartile.
    # Use raw levels too: tiny antialiased strokes vary strongly with cutoff.
    x,y,w,h=ocr._validate_region(frame,region)
    if w*h>MAX_REGION:raise ValueError("Adaptive OCR needs a tight crop of at most 32,000 pixels.")
    rgb=frame.rgb
    g=[]
    hist=[0]*256
    for j in range(h):
        check()
        for i in range(w):
            p=3*((y+j)*frame.width+x+i)
            v=(77*rgb[p]+150*rgb[p+1]+29*rgb[p+2])>>8
            if polarity=="dark":v=255-v
            g.append(v);hist[v]+=1
    # Estimate background within a 9x9 tile, with a 32-pixel contrast floor.
    # Sample dark and bright values within a small horizontal neighbourhood;
    # don't classify flat bright patches as text.
    lo=[];hi=[]
    for j in range(h):
        check()
        for i in range(w):
            vals=[g[yy*w+xx] for yy in range(max(0,j-4),min(h,j+5),2)
                  for xx in range(max(0,i-5),min(w,i+6),2)]
            vals.sort()
            lo.append(vals[len(vals)//5])
            hi.append(vals[-1])
    base=threshold if threshold is not None else ocr._otsu(hist,len(g))
    levels=[max(1,min(255,base+d)) for d in (-20,-10,0,10)]
    masks=[]
    for lev in levels:
        m=bytes(int(v>=max(lev,bg+23) and peak-bg>=38) for v,bg,peak in zip(g,lo,hi))
        if 0<sum(m)<=w*h*.62 and m not in masks:masks.append(m)
    # A relative contrast mask helps on translucent HUDs.
    m=bytes(int(peak-bg>=45 and v>=max(bg+28,bg+round((peak-bg)*.48))) for v,bg,peak in zip(g,lo,hi))
    if 0<sum(m)<=w*h*.62 and m not in masks:masks.append(m)
    return masks,w,h

def _lines(masks,w,h,check):
    # Most stable middle mask establishes the horizontal line bounds.
    if not masks:return []
    reference=masks[len(masks)//2]
    detected=ocr.segment(reference,w,h,check=check)
    if not detected:return []
    # Recover faint edge pixels from nearby thresholds inside each row band.
    out=[]
    for n,(line,boxes) in enumerate(detected):
        y0,y1=line[1],line[3]
        y0=max(0,y0-1,detected[n-1][0][3] if n else 0)
        y1=min(h,y1+1,detected[n+1][0][1] if n+1<len(detected) else h)
        x0=max(0,line[0]-1);x1=min(w,line[2]+1)
        # Only use pixels common to a majority to avoid weak isolated speckles.
        votes=[sum(m[j*w+i] for m in masks) for j in range(y0,y1) for i in range(x0,x1)]
        allowed=max(1,len(masks)//2)
        union=bytearray(w*h)
        for j in range(y0,y1):
            for i in range(x0,x1):
                union[j*w+i]=votes[(j-y0)*(x1-x0)+i-x0]>=allowed
        box=ocr._tight(union,w,(x0,y0,x1,y1))
        if box:out.append((box,bytes(union)))
    return out

def _planes(features):
    planes=[0]*5
    for i,v in enumerate(features[:256]):
        planes[round(v*4)] |= 1<<i
    return planes, features[256:]

def _profile_matcher(font,alphabet):
    refs=[(char,*_planes(v)) for char,vs in font.items() if char in alphabet for v in vs]
    @lru_cache(maxsize=2048)
    def match(features):
        if not refs:return None
        bits,geom=_planes(features)
        distances={}
        for char,other,g in refs:
            extra=sum((a-b)**2 for a,b in zip(geom,g))
            # Binary masks encode quantised 0, .25, .5, .75, 1 pixel coverage.
            dist=(sum((bits[i]&other[j]).bit_count()*(i-j)**2
                      for i in range(5) for j in range(5) if i!=j)/16+extra)/259
            distances[char]=min(dist,distances.get(char,1.))
        ranked=sorted((d,c) for c,d in distances.items())
        dist,char=ranked[0]
        runner=ranked[1][0] if len(ranked)>1 else 1.
        if dist<=.025 and runner-dist>=.010:return char,1-dist*5
        return None
    return match

def _candidate(line, masks, union, w, a,b, model, font, alphabet, predict, match, check):
    x0,y0,x1,y1=line
    scores={}
    representatives={}
    variants=[]
    profile_supported=set()
    for m in masks:
        box=ocr._tight(m,w,(a,y0,b,y1))
        if box is None:continue
        gw,gh=box[2]-box[0],box[3]-box[1]
        area=sum(sum(m[row*w+box[0]:row*w+box[2]]) for row in range(box[1],box[3]))
        if area<2:continue
        f=tuple(ocr.glyph_features(m,w,box,line))
        if any(f==v[0] for v in variants):continue
        variants.append((f,box,area))
    if not variants:return None
    for f,box,area in variants:
        check()
        probs=predict(f)
        # retain top four rather than allowing a single outlier to define a cut
        options=sorted(probs.items(),key=lambda p:p[1],reverse=True)[:4]
        if font:
            matched=match(f)
            if matched:
                pc,pp=matched
                profile_supported.add(pc)
                options=[(pc,pp)]+[(c,p*.65) for c,p in options if c!=pc]
        for char,p in options:
            if char not in alphabet:continue
            if char not in scores:scores[char]=[]
            scores[char].append(p)
            if char not in representatives or p>representatives[char][0]:
                representatives[char]=(p,box,area,f)
    if not scores:return None
    ranked=[]
    for c,ps in scores.items():
        strength=sum(ps)/len(variants)
        # Preserve strong, repeated readings; isolated high-scoring guesses
        # from one threshold receive less weight.
        ranked.append((strength,c))
    ranked.sort(reverse=True)
    conf,char=ranked[0]
    runner=ranked[1][0] if len(ranked)>1 else 0.
    p,box,area,f=representatives[char]
    gh=box[3]-box[1];gw=box[2]-box[0];lh=line[3]-line[1]
    # Reject very wide candidates for narrow letters; cap long glued glyphs.
    # A small prior distinguishes x-height forms from likely capital forms.
    penalty=0
    if char in "Ilir1!" and gw>max(3,gh*.60):penalty+=.6
    if char.isupper() and char not in "CSOXZ" and gh<lh*.64:penalty+=.45
    if char.isalnum() and gh<lh*.48:penalty+=1.1
    if char in ".,:;_-" and gh>lh*.65:penalty+=.8
    ratio=gw/max(1,gh)
    wide=1.42 if char in "mMwW" else .98 if char in "GQOADHUNXCRS0123456789" else .85
    if char in "rJilI1":wide=.63
    if char.isalnum() and ratio>wide:penalty+=3.4*(ratio-wide)
    # A boundary that is consistently weak across multiple thresholds is
    # evidence that two adjacent glyphs should not be combined.
    if gw>=5:
        weak=[]
        for cut in range(box[0]+2,box[2]-1):
            counts=[sum(m[yy*w+cut-1] and m[yy*w+cut] for yy in range(y0,y1)) for m in masks]
            weak.append(sum(c<=0 for c in counts)/len(counts))
        if weak:penalty+=.8*max(weak)
    if gw==1 and char not in "ilIr1!|.:'":penalty+=.6
    # Blank columns inside wide glyphs are risky. Allow 1 column for fragmented
    # stems; ordinary word spaces must stay between glyphs.
    projection=[sum(union[yy*w+xx] for yy in range(y0,y1)) for xx in range(a,b)]
    if any(v-u>1 for u,v in ocr._runs([not v for v in projection])):penalty+=1.3
    score=-math.log(max(.025,conf)) + .10 + penalty
    source="adaptive-profile" if char in profile_supported else "adaptive-neural"
    if source=="adaptive-profile":score-=.60
    return score,char,conf,conf-runner,box,area,source,f

def search_line(line, union, masks, w, model, font, alphabet, check, min_confidence):
    x0,y0,x1,y1=line;lh=y1-y0
    if x1-x0>MAX_LINE_WIDTH or lh>MAX_LINE_HEIGHT:raise ValueError("Adaptive OCR supports lines up to 240×32 pixels.")
    proj=[sum(union[y*w+x] for y in range(y0,y1)) for x in range(x0,x1)]
    bridges=[0]+[sum(union[y*w+i-1] and union[y*w+i] for y in range(y0,y1)) for i in range(x0+1,x1)]+[0]
    @lru_cache(maxsize=2048)
    def predict(features):return model.predict_proba(features)
    match=_profile_matcher(font,alphabet)
    # Keep two distinct text paths per position. Different boundary positions
    # yielding the same string do not count as competing spellings.
    dp={x0:[(0.,[])]}
    def add(pos,cost,path):
        key="".join(v[1] for v in path)
        choices=dp.get(pos,[])
        for i,(old,old_path) in enumerate(choices):
            if "".join(v[1] for v in old_path)==key:
                if old<=cost:return
                choices=choices[:i]+choices[i+1:]
                break
        dp[pos]=sorted(choices+[(cost,path)],key=lambda x:x[0])[:2]
    count=0
    for a in range(x0,x1):
        if a not in dp:continue
        check()
        paths=dp[a]
        if proj[a-x0]==0:
            for cost,path in paths:add(a+1,cost,path)
            continue
        for b in range(a+1,min(x1,a+max(3,math.ceil(lh*1.10)))+1):
            if not proj[b-1-x0]:continue
            # Don't span an obvious gap between words.
            if any(v-u>=3 for u,v in ocr._runs([not v for v in proj[a-x0:b-x0]])):break
            count+=1
            if count>MAX_CANDIDATES:raise ValueError("Adaptive OCR candidate limit; choose a smaller region.")
            result=_candidate(line,masks,union,w,a,b,model,font,alphabet,predict,match,check)
            if result is None:continue
            score,char,conf,margin,box,area,source,f=result
            # Cutting through solid ink is costlier than a natural gap.
            cut=bridges[b-x0]/max(1,lh)
            for cost,path in paths:add(b,cost+score+cut*1.65,path+[result])
    choices=dp.get(x1,[])
    if not choices:return [],0.
    margin=choices[1][0]-choices[0][0] if len(choices)>1 else float("inf")
    return choices[0][1],margin


def read_adaptive(frame, region, *, profile=None, threshold=None, polarity="light",
                  alphabet=None, min_confidence=.65, check=lambda:None, model=None):
    """Read tight micro-text regions across several contrast levels."""
    if type(min_confidence) not in (int,float) or not .5<=min_confidence<=1:
        raise ValueError("min_confidence must be in [0.5, 1].")
    if polarity not in ("light","dark"):raise ValueError("polarity must be light or dark.")
    if threshold is not None and (type(threshold) is not int or not 1<=threshold<=255):
        raise ValueError("threshold must be None or an integer 1–255.")
    if alphabet is not None and (not isinstance(alphabet,str) or not alphabet or set(alphabet)-set(ocr.ALPHABET)):
        raise ValueError("alphabet must contain supported OCR characters only.")
    allowed=set(ocr.ALPHABET if alphabet is None else alphabet)
    model=model or ocr.default_model()
    font=ocr.load_profile(profile)
    x,y,_,_=ocr._validate_region(frame,region)
    masks,w,h=_masks(frame,region,threshold,polarity,check)
    detected=_lines(masks,w,h,check)
    lines=[]
    for line,union in detected:
        check()
        path,path_margin=search_line(line,union,masks,w,model,font,allowed,check,min_confidence)
        if not path:
            g=ocr.Glyph(ocr.UNKNOWN,0.,ocr._offset(line,x,y),"adaptive",False)
            lines.append(ocr.OCRLine(g.text,g.box,(g,),(g,)))
            continue
        boxes=[v[4] for v in path]
        cutoff=ocr._space_cutoff(boxes,line)
        glyphs=[];mapping=[];chars=[]
        for i,(_score,char,confidence,margin,box,area,source,_f) in enumerate(path):
            check()
            if i and box[0]-boxes[i-1][2]>=cutoff:
                chars.append(" ");mapping.append(None)
            # Return best candidate spelling in detailed mode even if the
            # DP alternatives are close. No verified lookup can use it.
            verified=area>=2 and confidence>=min_confidence and margin>=.08 and path_margin>=.18
            g=ocr.Glyph(char,confidence,ocr._offset(box,x,y),source,verified)
            chars.append(char);mapping.append(g);glyphs.append(g)
        lines.append(ocr.OCRLine("".join(chars),ocr._offset(line,x,y),tuple(glyphs),tuple(mapping)))
    glyphs=[g for l in lines for g in l.glyphs]
    return ocr.OCRResult("\n".join(l.text for l in lines),min((g.confidence for g in glyphs),default=0.),
                         bool(glyphs) and all(g.verified for g in glyphs),tuple(lines))
