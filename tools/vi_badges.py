from vi_sprites import render
from vi_expand import *
from PIL import Image, ImageDraw
import math
base=Path(L.LANGUAGE.parts[0])/'images'
x=L.root_xml(L.uncompressed(out/L.TEMPLATE))
campaigns={r.get('CampaignId'):r.get('CampaignName') for r in x.find('Campaigns')}
titles={r.get('TemplateId'):r.get('Title') for r in x.find('AppellInfos')}
gallery=[]
for p in (root/base/'InstanceImg').glob('*/*.png'):
 if p.stem not in ('name','small'):continue
 w,h=Image.open(p).size
 label=campaigns[p.parent.name]
 t,px=render(w,h,label,(255,213,115) if p.stem=='name' else (255,244,205))
 f=out/p.relative_to(root);f.parent.mkdir(exist_ok=True,parents=True);t.save(f)
 gallery.append(t)
print('Campaign labels',len(gallery))
frames={2040:10,3600:20,2800:14,3200:16,2880:24,5200:26,2100:14,2520:14,1209:13,1014:13,1534:13,3000:15}
boxes={23:(11,29,142,53),24:(39,47,141,72),40:(45,32,155,57),41:(40,30,160,56),42:(41,29,159,56),44:(13,34,107,55),45:(50,15,150,50),50:(43,37,157,53),100:(32,36,118,74),101:(8,38,142,59),102:(12,34,138,57),103:(20,32,160,56),104:(30,34,150,57),105:(20,32,160,57),1001:(13,18,118,44),1002:(1,14,127,36),1003:(0,0,105,25),1005:(7,52,168,74),1006:(54,110,175,138),1007:(21,26,119,70),1008:(28,20,172,49)}
for p in sorted((root/base/'appell').glob('*.png')):
 idx=int(p.stem)
 im=Image.open(p).convert('RGBA')
 count={1007:15,103:16}.get(idx,frames.get(im.width,1))
 assert im.width%count==0
 w,h=im.width//count,im.height
 label=titles[p.stem]
 assert label==read('title-map.json')[p.stem],(p,label)
 dest=Image.new('RGBA',im.size)
 for j in range(count):
  tile=im.crop((j*w,0,(j+1)*w,h))
  x0,y0,x1,y1=boxes.get(idx,(0,0,w,h))
  if idx in boxes:
   d=ImageDraw.Draw(tile)
   d.rounded_rectangle((x0,y0,x1-1,y1-1),radius=4,fill='#361823',outline='#aa7739')
   x0+=2;x1-=2;y0+=1;y1-=1
  else:tile=Image.new('RGBA',(w,h))
  pulse=int(26*(1+math.sin(2*math.pi*j/count)))
  color=(255,198+pulse,97+pulse) if count>1 or idx in boxes else (225,198,255)
  if 120<=idx<=124:color=(255,129+pulse,120+pulse)
  txt,sz=render(x1-x0,y1-y0,label,color)
  tile.alpha_composite(txt,(x0,y0))
  dest.paste(tile,(j*w,0))
  if j==0:gallery.append(tile)
 f=out/p.relative_to(root);f.parent.mkdir(exist_ok=True,parents=True);dest.save(f)
print('Titles',len(list((out/base/'appell').glob('*png'))))
cv=Image.new('RGB',(960,800),'#221f29')
for i,t in enumerate(gallery[-73:]):
 t.thumbnail((154,59));cv.paste(t,(i%6*160,i//6*61),t)
cv.save(work/'titles-vi.jpg',quality=95)
