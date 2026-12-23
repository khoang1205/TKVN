from vi_expand import *
import patch_vi_ui_and_balens as P
from PIL import Image,ImageDraw
import struct
swfs=Path(L.LANGUAGE).parent/'swf'
def inventory():
 items=[]
 failures=[]
 for i,f in enumerate(sorted((root/swfs).glob('*.swf'))):
  try:
   _,_,d=P.descramble_swf(f.read_bytes())
   tables=b''
   for c,b,_ in P.iter_tags(d,P.swf_header_end(d)):
    if c==8:tables=b
    if c not in (6,20,21,35,36):continue
    if c in (20,36):
     w,h=struct.unpack_from('<HH',b,3)
     if w<28 or h>100 or w<h*1.25:continue
    dec=P.decode_swf_image(c,b,tables)
    if not dec:continue
    cid,im=dec
    if im.width<28 or im.height>100 or im.width<im.height*1.25:continue
    im.thumbnail((128,44))
    items.append((f.stem,cid,im))
  except Exception as e:failures.append((f.name,str(e)))
 dump('sprites.json',[(f,c) for f,c,_ in items])
 print(len(items),failures)
 for n in range(0,len(items),120):
  canvas=Image.new('RGB',(134*8,62*15),'#302833')
  draw=ImageDraw.Draw(canvas)
  for j,(f,c,im) in enumerate(items[n:n+120]):
   x,y=j%8*134,j//8*62
   draw.text((x,y),str(n+j)+' '+f[:12],fill='#b3bbc7')
   canvas.paste(im,(x,y+15),im.getchannel('A') if im.mode=='RGBA' else None)
  canvas.save(work/f'sheet{n//120}.jpg',quality=92)
if __name__=='__main__':inventory()
