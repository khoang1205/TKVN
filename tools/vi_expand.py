import sys,json,zlib,re,collections
from pathlib import Path
import localize_cdn as L
root=next(Path('..').glob('Wartune*CDN*'))
work=Path('../vi-review')
out=work/'cdn'
model=Path('.wartune-tools/translate-en_vi-1_9')
extra="""BuildingTempInfos Activity
DropViewInfos Names
PawnTempInfos PawnName Description
EffectTempInfos Description EffectName
UpGradeTempInfos TemplateName
MapPhysicsTempInfos MapPhysicsTempName Description
SuiteTempInfos TemplateName
RewardTemps Title Detail
RewardCondictionInfos CondictionTitle
MapInfos MapName
Campaigns CampaignName Description
ConsortiaLevelInfos LevelName Description
GameHeroTemp TemplateName AddName
LeedTemp Title
starTempInfos TemplateName Description
SpecialTempInfos TemplateName Description
VipPrerogativeTempInfos name
MountTempInfos TemplateName Description
ActiveTempInfos ActiveName Detail
KingContracts Name Description
AppellInfos Title Descript Perfix
VehicleObjectTempInfos TemplateName Description
MapNodeInfos NodeName Dialogue
RecoverInfos Title
SimpleTasks Detail
FishTemplateInfos TemplateName
PowcardTempInfos TemplateName Description1 Description2 Description3
PowCardSuiteTemInfos TemplateName
FbEvents DialogName Caption Description
MarrySpecTempInfos TemplateName
HeartTempInfos Question Option1 Option2 Option3 Option4 Option5"""
fields={k:set(v) for k,*v in map(str.split,extra.splitlines())}
L.XML_FIELDS.update(fields)
def dump(name,d):
 (work/name).write_text(json.dumps(d,ensure_ascii=False,indent=1),'utf8')
def read(name):
 f=work/name
 return json.loads(f.read_text('utf-8-sig')) if f.exists() else {}
raw=L.uncompressed(root/L.TEMPLATE)
xml=L.root_xml(raw)
records=list(L.selected(xml))
def eligible(c,v):
 return c in fields and not re.search('[À-ỹ]',v) and not L.CJK.search(v)
if __name__=='__main__' and 'translate' in sys.argv:
 import sentencepiece as sp
 tok=sp.SentencePieceProcessor(model_file=str(model/'sentencepiece.model'))
 engine=L.cpu_translator(str(model/'model'),6)
 def run(texts):
  results=engine.translate_batch(tok.encode(texts,out_type=str),beam_size=2,max_batch_size=512,batch_type='tokens',max_decoding_length=200,repetition_penalty=1.09)
  return [tok.decode(r.hypotheses[0]) for r in results]
 src={part for c,row,k,v in records if eligible(c,v) for part in L.parts(v)}
 dump('zh.json',sorted({v for c,row,k,v in records if c in fields and L.CJK.search(v)}))
 L.translate_parts(src,L.load_overrides(None),run,work/'cache.json',read('cache.json'))

