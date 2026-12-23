from vi_icons_review import *
from rapidocr_onnxruntime import RapidOCR
import numpy as np
import cv2
rec=RapidOCR(intra_op_num_threads=3,inter_op_num_threads=1,rec_batch_num=16).text_rec
imgs=[]
rows=[]
for i,f in enumerate(sorted((root/swfs).glob('*.swf'))):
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
  bg=Image.new('RGB',im.size,'#282021')
  bg.paste(im,(0,0),im.getchannel('A') if im.mode=='RGBA' else None)
  imgs.append(cv2.copyMakeBorder(np.array(bg)[:,:,::-1],3,3,4,4,0,value=(33,32,40)))
  rows.append((f.stem,cid,*im.size,round(im.convert('RGBA').getchannel('A').histogram()[0]/(im.width*im.height),2)))
assert [list(r[:2]) for r in rows]==read('sprites.json')
results=rec(imgs)[0]
dump('ocr.json',[[*r,t,float(conf)] for r,(t,conf) in zip(rows,results)])
