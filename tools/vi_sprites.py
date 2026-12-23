from vi_icons_review import *
import hashlib
from PIL import ImageFont
ocr=read('ocr.json')
keys=list(read('keys.json'))
labels={}
for line in (work/'buttons.txt').read_text('utf-8-sig').splitlines():
 n,s=line.split(' ',1)
 for j,t in enumerate(s.split('|'),int(n)):
  if t!='-':labels[keys[j]]=t
dump('dictionary.json',labels)
manual={1:'ĐÚNG!',2:'SAI!',44:'Dùng Đá Phù Văn để nâng cấp. Nhận đá ở Thử Thách Chiến Xa và Cửa Hàng Bí Ẩn.',86:'Chúc mừng bạn nhận được',102:'Mở khi lính đạt cấp 10',155:'Tất',156:'Tất',158:'Hủy đấu giá',176:'Đặt',194:'Bán đồ',195:'Bán đồ'}
for row in (work/'more.txt').read_text('utf-8-sig').splitlines():
 n,l=row.split(' ',1);manual[int(n)]=l
manual.update({3812:'Erandel (Cấp 51+)',3813:'Cát Tử Thần (Cấp 41-50)',2138:'Chúc phúc',372:'Chúc mừng! Bạn đã chọn bạn bè để nhận thưởng.',1966:'Đã dùng           Tốn thêm           để quay tiếp',5:'Xếp hạng'})
manual.update({int(i):v for i,v in read('overrides.json').items()})
targets=collections.defaultdict(dict)
for j,(f,c,w,h,a,s,p) in enumerate(ocr):
 if f in ('maintoolbar','toptoolbar','playerinfo') or c in P.TEXT_ONLY_PATCHES.get(f+'.swf',{}):continue
 v=manual.get(j,labels.get(s.strip().lower()) if p>=.75 else None)
 if v and (a>=.04 or j in manual):targets[f][c]=(j,v)
font=ImageFont.truetype('portal/public/fonts/arialbd.ttf',64)
def render(w,h,v,clr):
 factor=3
 line=[v]
 opts=[line]+[[v[:i],v[i+1:]] for i,ch in enumerate(v) if ch==' ' and h>=28 and len(v)>7]
 def fit(lines):
  return min((w-2)/max(font.getlength(l) for l in lines)*64,(h-1)/len(lines)*.86)
 line=max(opts,key=lambda ls:fit(ls)*(.84 if len(ls)>1 else 1))
 px=max(min(10,h*.82),fit(line))
 w0=w
 w=max(w,round(max(font.getlength(l) for l in line)*px/64)+3)
 f=font.font_variant(size=round(px*factor))
 canvas=Image.new('RGBA',(w*factor,h*factor))
 pen=ImageDraw.Draw(canvas)
 for n,l in enumerate(line):
  box=f.getbbox(l)
  y=(n+.5)*h*factor/len(line)-(box[3]+box[1])/2
  pen.text(((w*factor-box[2]-box[0])/2,y),l,font=f,fill=clr,stroke_width=max(2,round(px*.19)),stroke_fill='#271006')
 return canvas.resize((w0,h),Image.Resampling.LANCZOS),px
def build():
 import numpy as np
 size=Path(L.LANGUAGE.parent/'size.xml')
 rc=Path(L.TEMPLATE.parts[0])/'client/resouececheck.sq'
 rawrc=(root/rc).read_bytes()
 rct=L.uncompressed(root/rc).decode('utf-8')
 sizes=(root/size).read_bytes().decode('utf8')
 samples=[]
 report=[]
 for f,items in targets.items():
  path=swfs/(f+'.swf')
  p,junk,d=P.descramble_swf((root/path).read_bytes())
  hdr=P.swf_header_end(d)
  chunks=[d[:hdr]];tables=b''
  for code,b,orig in P.iter_tags(d,hdr):
   if code==8:tables=b
   cid=int.from_bytes(b[:2],'little')
   if code in (6,20,21,35,36) and cid in items:
    i,v=items[cid]
    _,im=P.decode_swf_image(code,b,tables)
    im=im.convert('RGBA')
    w,h=im.size
    assert [w,h]==ocr[i][2:4]
    frame={5:(.21,.79),29:(.08,.72),30:(.23,.86),261:(.1,.9),533:(.19,.81),706:(.1,.9),833:(.1,.9),894:(.1,.9),951:(.08,.92),975:(.055,.945),984:(.1,.9),999:(.035,.965),1077:(.1,.9),1405:(.08,.92),1435:(.23,.94),1460:(.29,.98),1484:(.09,.91),1672:(.24,.9),1679:(.24,.985),1842:(.05,.95),1906:(.1,.9),1923:(.08,.92),1933:(.21,.92),2191:(.3,.95),2201:(.36,.94),2362:(.36,.94),2365:(.36,.94),2388:(.3,.94),2521:(.08,.92),2559:(.08,.92),2633:(.08,.92),2875:(.1,.9),2879:(.1,.9),2968:(.1,.9),2971:(.1,.9),2994:(.12,.88),3106:(.3,.98),3633:(.25,.92),3634:(.25,.92)}
    x0,x1=(h+3,w) if i in (151,163) else (0,w)
    if i in frame:x0,x1=[round(q*w) for q in frame[i]]
    if i==2138:x1=round(.25*w)
    if i in (1523,3266):x0=int(.33*w)
    if i==29:x1=round(.69*w)
    if i==30:v='Tự chia'
    if v=='Vật phẩm' and w<52:v='Đồ'
    if v=='Kim Cương' and w<60:v='KC'
    if v=='Huấn luyện' and w<58:v='Luyện'
    if v=='Tham gia' and w<47:v='Vào'
    pix=np.asarray(im)[:,x0:x1]
    fg=pix[(pix[:,:,3]>100)&(pix[:,:,:3].max(axis=-1)>100)]
    clr=tuple(map(int,np.percentile(fg[:,:3],85,axis=0))) if len(fg) else (255,213,114)
    text,px=render(x1-x0,h,v,clr)
    if i in frame:
     final=im.copy()
     draw=ImageDraw.Draw(final)
     y0,y1=int(.18*h),int(.82*h)
     if i in (533,5):y0,y1=int(.25*h),int(.75*h)
     color=tuple(map(int,np.percentile(pix[y0:y1,:,:3],25,axis=(0,1))))
     draw.rounded_rectangle((x0,y0,x1,y1),radius=3,fill=color)
     text,px=render(x1-x0,y1-y0,v,(255,230,172))
     final.alpha_composite(text,(x0,y0));text=final
    elif i==2138:
     final=im.copy();final.paste(text,(0,0));text=final
    elif x0:
     final=Image.new('RGBA',im.size)
     final.paste(im.crop((0,0,x0,h)))
     final.paste(text,(x0,0));text=final
    orig=P.encode_lossless2(cid,text)
    samples.append((i,im,text))
    report.append([i,f,cid,ocr[i][5],v,round(px,1)])
   chunks.append(orig)
  new=P.rescramble_swf(p,junk,b''.join(chunks))
  if p:
   digest=hashlib.md5(new[37:]).hexdigest()
   new=b'road7'+digest.encode()+new[37:]
   pat=r'(<Item\s+name="'+re.escape(str(path.relative_to(path.parts[0])))+r'"\s+md5=")[a-fA-F0-9]{32}'
   rct,num=re.subn(pat,lambda m:m[1]+digest,rct)
   if not num:print('unlisted',f)
  sizes,num=re.subn(r'(<Item size=")\d+(" name="'+re.escape(path.name)+r'")',lambda m:m[1]+str(len(new))+m[2],sizes)
  if not num:print('no size',f)
  fd=P.descramble_swf(new)[2]
  tags=lambda data:list(P.iter_tags(data,P.swf_header_end(data)))
  for (c,b,o),(cc,bb,oo) in zip(tags(d),tags(fd),strict=True):
   if o!=oo:
    assert c in (6,20,21,35,36) and cc==36 and b[:2]==bb[:2] and int.from_bytes(b[:2],'little') in items
    assert P.decode_swf_image(cc,bb)[1].size==tuple(ocr[items[int.from_bytes(b[:2],'little')][0]][2:4])
  (out/path).parent.mkdir(exist_ok=True,parents=True)
  (out/path).write_bytes(new)
 for path,data in [(rc,zlib.compress(rct.encode(),6) if rawrc.startswith(b'x') else rct.encode()),(size,sizes.encode())]:
  (out/path).parent.mkdir(exist_ok=True,parents=True);(out/path).write_bytes(data)
 dump('patched.json',report)
 print(len(report),len(targets),'small',sum(r[-1]<9 for r in report))
 for n in range(0,len(samples),150):
  cv=Image.new('RGB',(1250,25*48),'#332b2a')
  draw=ImageDraw.Draw(cv)
  for k,(idx,im,t) in enumerate(samples[n:n+150]):
   x,y=k%6*208,k//6*48
   draw.text((x,y),str(idx),fill='#ccbb99')
   for m,a in enumerate((im,t)):
    a.thumbnail((165,22));cv.paste(a,(x+37,y+m*23),a)
  cv.save(work/f'check{n//150}.jpg',quality=92)
if __name__=='__main__':build()
