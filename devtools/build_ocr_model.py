"""Build-time-only bootstrap of an OCR model from freely available local fonts.
Runtime neural.py, ocr.py and model are standard-library-only.
"""
from pathlib import Path
import sys,random,json,zlib,base64,textwrap,time
import numpy as np
from PIL import Image,ImageDraw,ImageFont,ImageFilter
base=Path(__file__).resolve().parents[1]/'app'
sys.path.insert(0,str(base))
from plugins.vision.ocr import ALPHABET,FEATURE_COUNT,glyph_features
root=Path('/usr/share/fonts/truetype')
paths=[next(root.rglob(n)) for n in [
 'DejaVuSans.ttf','DejaVuSans-Bold.ttf','DejaVuSansMono.ttf','DejaVuSerif.ttf',
 'LiberationSans-Regular.ttf','LiberationSans-Bold.ttf','LiberationSerif-Regular.ttf',
 'LiberationMono-Regular.ttf','NotoSans-Regular.ttf','NotoSansMono-Regular.ttf']]
holdout=next(root.rglob('LiberationSans-Italic.ttf'))
rng=random.Random(1042)
def data(font_paths,sizes,aug):
 xx=[];yy=[]
 for path in font_paths:
  for size in sizes:
   font=ImageFont.truetype(str(path),size)
   ref=Image.new('L',(size*9+24,size*3+24))
   ImageDraw.Draw(ref).text((10,8),'AgjpQH',font=font,fill=255)
   ref_bbox=ref.point(lambda x:255 if x>=100 else 0).getbbox()
   for k,char in enumerate(ALPHABET):
    im=Image.new('L',(size*3+24,size*3+24));ImageDraw.Draw(im).text((10,8),char,font=font,fill=255)
    for q in (65,120,175):
     maskim=im.point(lambda x:255 if x>=q else 0)
     box=maskim.getbbox()
     if box is None or box[2]-box[0]==0:continue
     mask=bytes(v>0 for v in maskim.tobytes())
     if sum(mask)<2:continue
     # Normal mixed-case line, all-cap line, and single-label line.
     for i in range(aug):
      if i==0:ly0=min(ref_bbox[1],box[1]);ly1=max(ref_bbox[3],box[3])
      elif i==1:ly0=box[1];ly1=box[3]
      else:
       ly0=min(box[1],ref_bbox[1]+rng.randint(0,max(1,size//7)))
       ly1=max(box[3],ref_bbox[3]-rng.randint(0,max(1,size//7)))
      x=glyph_features(mask,im.width,box,(0,ly0,im.width,ly1))
      xx.append(x);yy.append(k)
 return np.asarray(xx,dtype=np.float32),np.asarray(yy,dtype=np.int32)
start=time.time();X,y=data(paths,[8,10,12,15,20,28,38],3);V,v=data([holdout],[10,14,18,22],2)
print('samples',len(X),'validation',len(V),'features',X.shape,flush=True)
rg=np.random.default_rng(1337)
N=len(ALPHABET);H=72
W1=(rg.standard_normal((FEATURE_COUNT,H))*np.sqrt(2/FEATURE_COUNT)).astype(np.float32)
b1=np.zeros(H,np.float32)
W2=(rg.standard_normal((H,N))*np.sqrt(2/H)).astype(np.float32)
b2=np.zeros(N,np.float32)
params=[W1,b1,W2,b2]
m=[np.zeros_like(p) for p in params];vv=[np.zeros_like(p) for p in params];step=0
def predict(x):
 a=np.maximum(0,x@W1+b1);z=a@W2+b2
 return z
for epoch in range(60):
 for indexes in np.array_split(rg.permutation(len(X)),int(np.ceil(len(X)/256))):
  x=X[indexes];labels=y[indexes];z1=x@W1+b1;h=np.maximum(0,z1)
  z=h@W2+b2;z-=z.max(axis=1,keepdims=True);p=np.exp(z);p/=p.sum(axis=1,keepdims=True)
  p[np.arange(len(indexes)),labels]-=1
  p/=len(indexes)
  dh=(p@W2.T)*(z1>0)
  grads=[x.T@dh,dh.sum(axis=0),h.T@p,p.sum(axis=0)]
  step+=1
  rate=.002 if epoch<30 else .001 if epoch<45 else .0005
  for j,(a,g) in enumerate(zip(params,grads)):
   m[j]*=.9;m[j]+=.1*g;vv[j]*=.999;vv[j]+=.001*g*g
   a-=rate*(m[j]/(1-.9**step))/(np.sqrt(vv[j]/(1-.999**step))+1e-8)
 if epoch%10==9 or epoch==59:print('epoch',epoch+1,'train',round((predict(X).argmax(1)==y).mean()*100,1),'held-out italic',round((predict(V).argmax(1)==v).mean()*100,1),'sec',round(time.time()-start,1),flush=True)
model={'version':1,'input_size':FEATURE_COUNT,'hidden_size':H,'labels':list(ALPHABET),'w1':W1.T.round(6).tolist(),'b1':b1.round(6).tolist(),'w2':W2.T.round(6).tolist(),'b2':b2.round(6).tolist()}
# Round via Python floats; NumPy float32 .tolist() otherwise uses long reprs.
model.update(w1=[[round(float(x),6) for x in row] for row in W1.T],b1=[round(float(x),6) for x in b1],w2=[[round(float(x),6) for x in row] for row in W2.T],b2=[round(float(x),6) for x in b2])
encoded=base64.b85encode(zlib.compress(json.dumps(model,separators=(',',':')).encode(),9)).decode()
out=base/'plugins/vision/ocr_model.py'
out.write_text('"""Bundled bootstrap character classifier (trained on synthetic glyphs).\nNo font or ML library is required at runtime. See OCR_GUIDE.md.\n"""\nMODEL_B85 = (\n'+''.join('    '+repr(line)+'\n' for line in textwrap.wrap(encoded,100,break_on_hyphens=False)) +')\n')
print('Saved',out,'bytes',out.stat().st_size,flush=True)
