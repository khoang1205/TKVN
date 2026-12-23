from vi_expand import *
from PIL import Image
import socket,subprocess,urllib.request as req,hashlib,os,time,zipfile
files=sorted(p.relative_to(out) for p in out.rglob('*') if p.is_file())
game,res=L.TEMPLATE.parts[0],L.LANGUAGE.parts[0]
sizes={r.get('name'):int(r.get('size')) for r in L.ET.parse(out/res/'ui/zh_cn/size.xml').iter('Item')}
hashes={r.get('name').replace(chr(92),'/'):r.get('md5') for r in L.root_xml(L.uncompressed(out/game/'client/resouececheck.sq')).iter('Item')}
L.verify(xml,L.root_xml(L.uncompressed(out/L.TEMPLATE)),L.split_lang(L.uncompressed(root/L.LANGUAGE)),L.split_lang(L.uncompressed(out/L.LANGUAGE)))
assert L.uncompressed(out/L.LANGUAGE)==(out/L.LANGUAGE).with_name('language.txt.descomprimido').read_bytes()
for p in files:
 if p.suffix=='.swf' and p.parts[1]=='equip_show':
  body=zlib.decompress((out/p).read_bytes()[8:])
  assert int.from_bytes((out/p).read_bytes()[4:8],'little')==8+len(body)
 elif p.suffix=='.swf':
  b=(out/p).read_bytes()
  assert sizes[p.name]==len(b),p
  if b.startswith(b'road7'):assert b[5:37].decode()==hashlib.md5(b[37:]).hexdigest()==hashes[p.relative_to(res).as_posix()],p
 if p.as_posix()==res+'/2.png':
  import patch_web_client as web
  b=(out/p).read_bytes()
  assert sizes[p.name]==len(b) and b[5:37].decode()==hashlib.md5(b[37:]).hexdigest()==hashes[p.name]
  assert web.descramble_module(b)[2].startswith(b'CWS')
 elif p.suffix=='.png':
  with Image.open(out/p) as im:
   im.load()
   assert im.getbbox() and im.mode=='RGBA'
   if (root/p).exists() and p.parent.name!='mapName':assert im.size==Image.open(root/p).size,p
print('Data OK',len(files),flush=True)
for active in (False,True):
 with socket.socket() as s:
  s.bind(('127.0.0.1',0));port=s.getsockname()[1]
 base=f'http://127.0.0.1:{port}'
 env=dict(os.environ,WARTUNE_PORTAL_ORIGIN=base,WARTUNE_GAME_ASSETS=str((root/game).resolve()),WARTUNE_RESOURCE_ASSETS=str((root/res).resolve()),WARTUNE_LOCAL_TRANSLATIONS=str(out.resolve()) if active else '')
 php=Path('.wartune-tools/php-8.4.28/php.exe')
 with (work/'http-test.log').open('ab') as log:
  proc=subprocess.Popen([php,'-n','-S',f'127.0.0.1:{port}','-t','portal/public','portal/router.php'],env=env,stdout=log,stderr=log,creationflags=subprocess.CREATE_NO_WINDOW)
  try:
   for _ in range(35):
    try:
     if req.urlopen(base+'/health',timeout=2).read()==b'ok':break
    except OSError:time.sleep(.1)
   count=0
   rev=re.search(r"'([a-z0-9-]+)' : 'vi-mine-click9'",Path('portal/runtime.php').read_text('utf8'))[1] if active else 'vi-mine-click9'
   for p in (files if active else [L.LANGUAGE,L.TEMPLATE,Path(res)/'ui/zh_cn/swf/army.swf']):
    if p.suffix=='.descomprimido':continue
    url=('/cdn/'+rev+'/' if p.parts[0]==res else '/game/'+(rev+'/' if p.parts[1]=='xml' else ''))+p.relative_to(p.parts[0]).as_posix()
    data=req.urlopen(base+url,timeout=8).read()
    assert data==((out if active else root)/p).read_bytes(),p
    count+=1
   assert req.urlopen(base+'/cdn/'+rev+'/icon/upcoming/army.png').read()==(root/res/'icon/upcoming/army.png').read_bytes()
   assert req.urlopen(base+'/resouececheck.sq').read()==((out if active else root)/game/'client/resouececheck.sq').read_bytes()
   if active:assert req.urlopen(base+'/cdn/'+rev+'/images/mapname/10000.png').read()==(out/res/'images/mapName/10000.png').read_bytes()
   print('HTTP',active,count,'and fallback OK')
  finally:proc.terminate();proc.wait()
dump('manifest.json',{p.as_posix():hashlib.sha256((out/p).read_bytes()).hexdigest() for p in files})
with zipfile.ZipFile(work/'Wartune-VI.zip','w',zipfile.ZIP_DEFLATED) as z:
 for p in files:z.write(out/p,'cdn/'+p.as_posix())
 z.write(work/'manifest.json','manifest.json')
with zipfile.ZipFile(work/'Wartune-VI.zip') as z:assert z.testzip() is None
print('ZIP OK')
