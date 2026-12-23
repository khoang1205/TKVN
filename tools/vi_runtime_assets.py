from vi_expand import *
from PIL import Image
import struct
from patch_vi_ui_and_balens import pack_tag
cdn=Path(L.LANGUAGE.parts[0])
res=root/cdn
dst=out/cdn
def save(path,data):
 p=dst/path
 p.parent.mkdir(parents=True,exist_ok=True)
 p.write_bytes(data)
icon=Image.open(res/'icon/upgradetip/sociaty.png').convert('RGBA')
(dst/'icon/upcoming').mkdir(exist_ok=True,parents=True)
icon.resize((40,40),Image.Resampling.LANCZOS).save(dst/'icon/upcoming/sociaty.png')
# A small, separate gold clasp for the female knight's existing rear cloak.
def uint(x,n):return format(x%(1<<n),'0%db'%n)
def bits(s):return int(s+'0'*(-len(s)%8),2).to_bytes((len(s)+7)//8,'big')
def rect(vals):return bits(uint(15,5)+''.join(uint(v,15) for v in vals))
def shape(cid,x,y,w,h,color):
 start=(x,y-h)
 points=[(w,h),(-w,h),(-w,-h),(w,-h)]
 s='00010000'+'0'+'00101'+uint(13,5)+uint(start[0],13)+uint(start[1],13)+'1'
 for dx,dy in points:s+='11'+uint(6,4)+'1'+uint(dx,8)+uint(dy,8)
 return pack_tag(2,struct.pack('<H',cid)+rect([x-w,x+w,y-h,y+h])+b'\x01\x00'+bytes(color)+b'\x00'+bits(s+'000000'))
def clasp():
 body=rect([0,11000,0,8000])+struct.pack('<HH',24*256,18)+pack_tag(69,struct.pack('<I',24))
 for i,(x,y,w,h,col) in enumerate([(2480,1020,76,96,(86,44,18)),(2480,1020,64,84,(252,204,90)),(2480,1020,34,52,(14,105,138)),(2470,1002,14,18,(170,246,254))],1):
  body+=shape(i,x,y,w,h,col)+pack_tag(26,struct.pack('<BHHB',6,i,i,0))
 body+=pack_tag(1,b'')*18+pack_tag(0,b'')
 return b'CWS\x0a'+struct.pack('<I',len(body)+8)+zlib.compress(body)
save('equip_show/warrior_default_body_cloak/front/0.swf',clasp())
import patch_vi_ui_and_balens as P
import hashlib
p=Path('ui/zh_cn/swf/mainloading.swf')
prefix,junk,data=P.descramble_swf((res/p).read_bytes())
assert data.count(b'frameTitleImage2')==3
data=data.replace(b'frameTitleImage2',b'loadrTitleImage2')
b=P.rescramble_swf(prefix,junk,data)
h=hashlib.md5(b[37:]).hexdigest()
save(p,b'road7'+h.encode()+b[37:])
size=dst/'ui/zh_cn/size.xml'
size.write_bytes(re.sub(rb'(<Item size=")\d+(" name="mainloading\.swf")',lambda m:m[1]+str(len(b)).encode()+m[2],size.read_bytes()))
rc=out/L.TEMPLATE.parts[0]/'client/resouececheck.sq'
d=L.uncompressed(rc)
d=re.sub(rb'(<Item name="ui\\zh_cn\\swf\\mainloading\.swf" md5=")[a-f0-9]{32}',lambda m:m[1]+h.encode(),d)
rc.write_bytes(zlib.compress(d))
# Remove the empty URL audio probe only. Real effects and BGM use separate paths.
import patch_web_client as web,subprocess
qa=work/'qa-live'
import tempfile
qa.mkdir(exist_ok=True)
tmp=tempfile.TemporaryDirectory(dir=qa)
qa=Path(tmp.name)
prefix,junk,swf=web.descramble_module((res/'2.png').read_bytes())
def run(cmd,*args):
 subprocess.run([web.RABC_DIR/(cmd+'.exe'),*args],cwd=qa,check=True)
(qa/'2.swf').write_bytes(swf)
run('abcexport','2.swf')
run('rabcdasm','2-2535.abc')
src=qa/'2-2535/com/pickgliss/utils/SoundManager.class.asasm'
s=src.read_text()
i=s.index('      findpropstrict      QName(PackageNamespace("flash.media"), "Sound")')
j=s.index('      returnvoid',i)
assert 'pushstring          ""' in s[i:j] and 'L135:' in s[i:j] and len(s[i:j])<1500
s=s[:i]+s[j:]
s,n=re.subn('    try from L122 to L124 target L125 .*? end\n','',s)
assert n==1
src.write_text(s)
run('rabcasm','2-2535/2-2535.main.asasm')
run('abcreplace','2.swf','2535','2-2535/2-2535.main.abc')
b=(qa/'2.swf').read_bytes()
if b.startswith(b'FWS'):b=b'CWS'+b[3:8]+zlib.compress(b[8:])
b=web.rescramble_module(prefix,junk,b)
h=hashlib.md5(b[37:]).hexdigest().encode()
save('2.png',b'road7'+h+b[37:])
size.write_bytes(re.sub(rb'(<Item size=")\d+(" name="2\.png")',lambda m:m[1]+str(len(b)).encode()+m[2],size.read_bytes()))
rc.write_bytes(zlib.compress(re.sub(rb'(<Item name="2\.png" md5=")[a-f0-9]{32}',lambda m:m[1]+h,d)))

