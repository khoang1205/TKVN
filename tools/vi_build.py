from vi_expand import *
from PIL import Image, ImageDraw, ImageFont
import shutil
mapping={}
for line in (work/'names.txt').read_text('utf-8-sig').splitlines():
 g,t=line.split(' ',1)
 mapping[g]=dict(zip(read('sourcekeys.json')[g],t.split('|'),strict=True))
manual={s:t for g in mapping.values() for s,t in g.items() if s}
manual.update({'Starter Dungeon':'Phụ Bản Tân Thủ','Guild Battle PvE':'Bang Chiến PvE','Celestial Altar':'Tế Đàn Thiên Giới','Sylph Atoll':'Đảo Tinh Linh','The Stranger':'Người Lạ','Capture':'Bắt giữ','Guild':'Bang Hội','Guild Shop':'Cửa Hàng Bang','Altar':'Tế Đàn','Vault':'Kho Bang','Skill Academy':'Học Viện Kỹ Năng','Warrior':'Chiến Binh','Archer':'Cung Thủ','Mage':'Pháp Sư','Increases maximum troop levels.':'Tăng giới hạn cấp binh lính.','Used to upgrade/unlock new technologies.':'Dùng để nâng cấp hoặc mở khóa công nghệ mới.','测试用':'Thử nghiệm','Gold':'Vàng','Click on the':'Nhấn nút','button ─〉Defeat the enemy.':'để đánh bại kẻ địch.','Shop Item':'Vật phẩm cửa hàng','HP':'HP','PATK':'Công Vật Lý','PDEF':'Thủ Vật Lý','MATK':'Công Phép','MDEF':'Thủ Phép','Strength':'Sức Mạnh','Charisma':'Mị Lực','Defense':'Phòng Thủ','Intellect':'Trí Lực','Endurance':'Thể Lực'})
for s,t in list(manual.items()):
 manual[s.replace(' (Nightmare)','(Nightmare)')]=t
 for sex,v in [('M','Nam'),('F','Nữ')]:
  if s in ('Archer','Mage','Warrior'):manual[s+' ('+sex+')']=t+' ('+v+')'
for s,t in zip(read('zh.json')[:6],['Trong sự kiện, Bảng Thưởng có thể xuất hiện nhiệm vụ Thách Đấu Quân Đoàn Tử Thần. Nhận nhiệm vụ rồi vào mục Nhiệm vụ thưởng và nhấn 【Đi chinh phạt】.</font><br>Đánh bại kẻ địch để nhận hoa hồng và đổi quà.']+['Mang lời chúc của thần tình yêu đến '+n+'.</font><br>Hãy trao lời chúc để nhận phúc lành cho đôi bạn. Mở bản đồ và chọn đường đến '+n+'.' for n in ['Larry','Gloria','Alex']]+['Diệt quái.</font><br>Quái vật thường tấn công khách đến Đảo Mây. Dùng Mũi Tên Chì Của Cupid để tìm mục tiêu và cùng bạn đời tiêu diệt nó.','Bắn pháo hoa.</font><br>Mỗi ngày bên nhau đều đáng trân trọng. Dùng Pháo Hoa Rực Rỡ để tìm vị trí rồi cùng bạn đời đến đó bắn pháo hoa.']):
 manual[s]=s[:s.index('>')+1]+t
dialog=list(dict.fromkeys(r.get(k) for g,k in [('MapNodeInfos','Dialogue'),('ActiveTempInfos','Detail')] for r in xml.find(g) if r.get(k)))
manual.update(dict(zip(dialog,(work/'dialog.txt').read_text('utf-8-sig').splitlines(),strict=True)))
manual.update({'1-Click Astral Capture':'Bắt Tinh Vận 1 lần nhấn','1-Click Blessing':'Cầu phúc 1 lần nhấn','A place to buy and sell guild supplies. Upgrade to unlock sales for the next level.':'Mua bán vật tư bang. Nâng cấp để mở hàng hóa cấp cao hơn.','A place to research and learn new skills. Upgrade to unlock more powerful skills.':'Nghiên cứu và học kỹ năng mới. Nâng cấp để mở kỹ năng mạnh hơn.',"Kim Cương won't be consumed when you speed-up cultivation in the Altar of Ennoblement.":'Không tốn Kim Cương khi tăng tốc tu luyện tại Tế Đàn Vinh Dự.'})
terms=read('base-review.json')
for line in (work/'terms.txt').read_text('utf-8-sig').splitlines():
 n,l=line.split(' ',1)
 for idx,vi in enumerate(l.split('|'),int(n)):
  s=terms[idx]
  if vi!='-':
   assert L.accepted(s,vi),(s,vi)
   manual[s]=vi
manual.update({'Elite':'Tinh Anh','Warlock':'Thuật Sĩ','Windwalker':'Lữ Khách Gió','Assassin':'Sát Thủ','Sorcerer':'Phù Thủy','Swarmking':'Vua Bầy Đàn','Firelord':'Chúa Lửa','Wyvern':'Phi Long','Demonic Mage':'Pháp Sư Quỷ','Bloodfang':'Nanh Máu','Tree of the Ancients':'Cây Cổ Thụ','Wilds':'Ngoại Thành','Harvest':'Thu hoạch','Wood':'Gỗ','Amethyst':'Tử Tinh','Click':'Nhấn','Click the':'Nhấn','Apprehend Now':'Truy bắt ngay','Astro':'Tinh Vận','Blacksmith':'Lò Rèn','Barracks':'Trại Lính','Enchant':'Cường hóa','Socket':'Khảm ngọc','Synthesize':'Tổng hợp','Start Game':'Bắt đầu','Souls':'Linh hồn','Treasure Cache':'Kho Báu','Guild Contribution':'Cống hiến bang','and select':'và chọn','and':'và','button then':'rồi','button ─〉Click on':'rồi chọn','button ─〉Collect Astrals.':'để thu thập Tinh Vận.','button ─〉Complete the QTE Training.':'để hoàn thành bài tập QTE.','button ─〉Complete the Whack-a-Mouse quest.':'để hoàn thành nhiệm vụ Đập Chuột.','button ─〉Enter the Resource Quarry to harvest':'rồi vào Mỏ Tài Nguyên để thu thập','button and sacrifice a soul.':'và hiến tế một linh hồn.','in the toolbar and then':'trên thanh công cụ rồi','on the toolbar then':'trên thanh công cụ rồi','in your city to recruit':'trong thành để chiêu mộ','under the quest panel ─〉Enter battle and defeat enemy':'trong bảng nhiệm vụ, sau đó vào trận và tiêu diệt kẻ địch','below to begin QTE training.':'bên dưới để luyện QTE.','below to smash some pesky mice.':'bên dưới để đập chuột.','─〉Select':'→ Chọn','─〉Select and attack one':'→ Chọn và tấn công một','─〉Socket any gem.':'→ Khảm một viên ngọc bất kỳ.','─〉Enchant any equipment.':'→ Cường hóa trang bị bất kỳ.','─〉Synthesize any item.':'→ Tổng hợp một vật phẩm bất kỳ.',"─〉Energize a friend's Tree of the Ancients.":'→ Tiếp sức cho Cây Cổ Thụ của bạn bè.','Send for The Stranger.':'Tìm Người Lạ.','Send message to The Stranger.':'Chuyển tin cho Người Lạ.','Send message to Dinah.':'Chuyển tin cho Dinah.','Click the map and select Sylph Atoll. The Stranger will be at the entrance.':'Mở bản đồ và chọn Đảo Tinh Linh. Người Lạ đang chờ ở lối vào.','In Cloud City click the map to transport to the Sylph Atoll.':'Tại Đảo Mây, mở bản đồ để dịch chuyển đến Đảo Tinh Linh.','You can find Rose Lilies in Cloud City.':'Bạn có thể tìm thấy Bách Hợp Hồng ở Đảo Mây.'})
soldiers=dict(zip('Angels Gryphons Hunters Knights Lancers Paladins Priests'.split(),['Thiên Thần','Sư Ưng','Thợ Săn','Kỵ Sĩ','Thương Binh','Thánh Kỵ Sĩ','Linh Mục']))
manual.update(soldiers)
def quest(s):
 if s in manual:return manual[s]
 n=re.findall(r'\d[\d,:]*\d|\d',s)
 no=n[0] if n else 'một'
 for en,vi in soldiers.items():
  if s.endswith(' '+en) and s[0].isdigit():return no+' '+vi
  if en in s and s.lower().startswith('the empire'):return 'Đế quốc đang thiếu quân cho chiến dịch sắp tới. Hãy chiêu mộ đủ '+vi+' để hoàn thành nhiệm vụ và nhận thưởng.'
 if s.startswith('Click on the map near'):return 'Nhấn gần '+s.split('near ')[1].split()[0]+' trên bản đồ để tự tìm đường.'
 if s.startswith('Message for '):return s.replace('Message for ','Gửi tin cho ')
 if s.startswith('─〉Recruit '):return '→ Chiêu mộ '+no
 if s.startswith('─〉Contribute '):return '→ Cống hiến '+no+' vàng cho bang.'
 if s.startswith('. Donate'):return '. Quyên góp '+no+' vàng.'
 if s.startswith('. Enchant'):return '. Cường hóa trang bị '+no+' lần.'
 if s.startswith('Challenge ') and len(n)==2:return 'Khiêu chiến '+no+' Tinh Linh tại tầng '+n[1]+' Đảo Tinh Linh.'
 if s.startswith('Complete circuit quests'):return 'Hoàn thành nhiệm vụ tuần hoàn để nhận thưởng lớn. Nhiệm vụ đặt lại lúc '+no+' thứ Hai hằng tuần. Hãy hoàn thành sớm để không bỏ lỡ phần thưởng!'
 if s.startswith('Defeat any '):return 'Hạ '+no+' quái vật chênh lệch không quá mười cấp so với bạn.'
 if s.startswith('Eliminate all'):return 'Diệt toàn bộ quái tại {0}.'
 if s.startswith('Fetch a'):return 'Tìm {0}'+('!' if s.endswith('!') else '')
 if s.startswith('Constructing a city'):return 'Xây thành trên trời cần nhiều tài nguyên. Hãy tìm một {0} cho Lilith tại {1}.'
 if s.startswith('Increase Guild') or s.startswith('The empire urges'):return 'Tăng '+no+' điểm cống hiến bang để hoàn thành nhiệm vụ.'
 if s.startswith('Enchanting can'):return 'Cường hóa giúp tăng chỉ số trang bị. Hãy đến Lò Rèn và cường hóa thành công '+('hai' if 'twice' in s else no)+' lần để hoàn thành nhiệm vụ.'
 if 'All lords covet' in s:return (no+' lần. ' if s[0].isdigit() else '')+'Các lãnh chúa đều muốn sở hữu những ngôi sao huyền bí này để tăng sức mạnh. Đến đền bắt Tinh Vận '+(n[-1] if 'once' not in s and n else 'một')+' lần để hoàn thành nhiệm vụ.'
 for en,vi in [('Foxtails','Cỏ Đuôi Chồn'),('Tulips','Tulip'),('Perennials','Cây Lâu Năm'),('Cornflowers','Hoa Thanh Cúc'),('Rose Lilies','Bách Hợp Hồng')]:
  if en in s:return ('Thu thập '+no+' '+vi+'.') if s.startswith('Collect') else 'Tìm '+vi+' tại tầng '+no+' Đảo Tinh Linh.'
 if re.fullmatch(r'\d+ times?\.',s):return no+' lần.'
 if re.fullmatch(r'\d+ gem\.',s):return no+' viên ngọc.'
 return None
for r in xml.find('RewardTemps'):
 for s in L.parts(r.get('Detail','')):
  v=quest(s)
  if v and L.accepted(s,v):manual[s]=v

titles={}
for line in (work/'titles.txt').read_text('utf-8-sig').splitlines():
 n,l=line.split(' ',1)
 for j,v in enumerate(l.split('|'),int(n)):titles[str(j)]=v
dump('title-map.json',titles)
for r in xml.find('AppellInfos'):
 if r.get('TemplateId') in titles:manual[r.get('Title')]=titles[r.get('TemplateId')]
manual.update({'Angel':'Thiên Thần','Assaulter':'Xung Kích','Blacktooth':'Nanh Đen','Bonewalker':'Bộ Xương Biết Đi','Caveman':'Người Hang Động','Desktop computer':'Máy tính để bàn','Doombringer':'Sứ Giả Diệt Vong','Goldbear':'Gấu Vàng','Hunter':'Thợ Săn','Invader':'Kẻ Xâm Lược','Perplexed Argor':'Argor Hoang Mang','Rebirth':'Tái Sinh','Seditionist':'Kẻ Nổi Loạn','Shadowsword':'Kiếm Bóng Tối','Templar':'Thánh Binh','Wilderness Rover':'Lữ Khách Hoang Dã','Wrathwing':'Cánh Thịnh Nộ','I got through the {CampaignName} region on Wartune.':'Tôi đã vượt qua vùng {CampaignName} trong Wartune.','I joined {GuildName} guild on Wartune.':'Tôi đã gia nhập bang {GuildName} trong Wartune.','My name is {AccountName}, embarked on a magical journey as new lord on Wartune.':'Tôi là {AccountName}, lãnh chúa mới bắt đầu hành trình kỳ diệu trong Wartune.'})
cache={}
for s,t in read('cache.json').items():
 t=' '.join(t.replace('▁',' ').replace('♪','').split())
 if not L.accepted(s,t) or re.search(r'970\d{3}|^(?:Name|Comment|Error|Tiếng Việt|Không rõ|[?\-]+)$|(.{3,}?)\1\1',t,re.I):continue
 if re.search('Name|Comment|Máy tính|Tháng Ba|Giu - đa|9700[0-9]{2}',t):continue
 if t.isascii() and not re.search(r'[À-ỹ]',t):continue
 cache[s]=t
over=L.load_overrides(None)
over.update(manual)
patterns={'Gold Production +#/hour':'Sản lượng vàng +#/giờ','Gold Production +#%':'Sản lượng vàng +#%','Gold Capacity: #':'Sức chứa vàng: #','Max Population #':'Dân số tối đa #','Troop Count +#':'Quân số +#','Max Energy #':'Năng lượng tối đa #','Upgrading will increase your guild\'s maximum membership to #.':'Nâng cấp để tăng giới hạn thành viên bang lên #.','Upgrading will increase the capacity of your guild vault to # items.':'Nâng cấp để tăng sức chứa kho bang lên # vật phẩm.','Offer blessings to the guild and receive valuable items! (Max # times per day)':'Cầu phúc cho bang để nhận vật phẩm quý! (Tối đa # lần mỗi ngày)'}
for s in ['HP','PATK','MATK','PDEF','MDEF','Strength','Intellect','Charisma','Defense','Endurance','Gold']:
 t=manual[s]
 patterns.update({s+' +#':t+' +#','Troop '+s+' +#':t+' của lính +#',s+' +# (Hero)':t+' +# (Anh hùng)',s+' Boost':'Tăng '+t,s+' Transformation':'Chuyển Hóa '+t})
 for a in ['Increases player ','Boosts player ']:
  for b in [' the equivalent of ',' by ']:patterns[a+s+b+'#% of troop '+s+'.']='Tăng '+t+' của nhân vật bằng #% '+t+' của lính.'
chests='Trói Bóng|Giấc Mộng Đỏ|Tái Sinh Rực Lửa|Ngày Hè Mát Dịu|Chúa Tể Băng Trời|Tốc Độ Và Đam Mê|Hạ Vui|Duyên Thoáng Qua|Thiên Ân|Tiên Nhân Thái Cổ|Hậu Duệ Tro Tàn|Vinh Quang Bộ Tộc|Bá Chủ Tàn Lửa|Linh Hồn Bạc|Vua Bí Ngô|Sứ Giả Ánh Sáng|Lưỡi Đao Ma Kết|Khúc Mộng Ca|Tri Ân Hoàng Kim|Phượng Hoàng Niết Bàn|Phán Quan Máy|Sứ Giả Đông Sao|Bá Chủ Mặt Nạ Bóng Tối|Đại Họa Đáng Yêu|Giao Ước Sao Băng|Phúc Tinh Thăng Thiên|Yêu Từ Mũi Tên Đầu|Chúa Tể Băng Giá|Sứ Giả Tận Thế Neon|Hậu Duệ Cát Lún|Tiếng Vọng Nhật Luân|Sinh Từ Biển Sâu|Người Thì Thầm Số Mệnh|Người Giữ Lời Thề Dưới Sao|Đao Phủ Hoàng Hôn|Bá Chủ Địa Ngục|Hào Quang Hoa Mặt Trời|Vua Vàng|Cư Dân Sương Mù|Vương Miện Mộng Mơ|Mảnh Sao'.split('|')
for r,v in zip([r for r in xml.find('AppellInfos') if 'Title Chest' in r.get('Descript','')],chests,strict=True):
 manual[r.get('Title')]=v
 s=r.get('Descript')
 if s.startswith('A golden glow'):continue
 lead=''
 if s.startswith('The jolly'):lead='Vua Bí Ngô mang đến những trò tinh nghịch, bánh kẹo và tiếng cười mỗi đêm Halloween. '
 elif s.startswith('Struck by'):lead='Một mũi tên của Cupid đã khiến tình yêu nảy nở. '
 elif s.startswith('A vow'):lead='Dưới trăng sao, lời thề gắn kết tình yêu với số phận. '
 manual[s]=lead+'Dùng Rương Danh Hiệu '+v+' để kích hoạt danh hiệu.'
manual.update({"Viscount Remus's Will":'Ý Chí Tử Tước Remus','The Multi-player Dungeon':'Phụ Bản Tổ Đội','I got the yellow star Enhanced Will Destroyer by capturing Astrals on Wartune.':'Tôi vừa bắt được Tinh Vận vàng Phá Ý Chí Cường Hóa trong Wartune.','I got the yellow star Pristine Willpower by capturing Astrals on Wartune.':'Tôi vừa bắt được Tinh Vận vàng Ý Chí Thuần Khiết trong Wartune.'})
fixlong={'A black horse with':'Ngựa ô với bờm đen như màn đêm, chỉ xuất hiện ở Đầm Lầy Hôi Thối.','Darkness follows':'Bóng tối bám theo từng bước chân của con thú cực khó thuần hóa này.','A noble, extremely':'Loài thú cổ quý hiếm này chỉ chịu khuất phục những chiến binh mạnh nhất.','Born in the polar':'Thú cưỡi vùng cực này rất khó thuần hóa.','This monstrosity has':'Gấu khổng lồ canh giữ Núi Vàng từ xa xưa. Bộ vuốt có thể chẻ đá khiến kẻ yếu chẳng dám bén mảng.','A gentle and intelligent':'Sinh vật hiền lành, thông minh từ miền đất lạ. Khi đến Gaia, nó được đặt tên Denbosch, nghĩa là niềm hy vọng kỳ diệu.','Summer is coming!':'Hè đến rồi! Còn gì tuyệt hơn khi ngâm mình trong bồn tắm hình voi mát rượi?','Vibrant and quirky':'Cà Rốt Kỳ Diệu rực rỡ và tinh nghịch sẽ mang niềm vui đến mọi cuộc phiêu lưu trên không.','What a cart of sweetness':'Cỗ xe chở đầy ngọt ngào và hạnh phúc, thật hợp với mùa thu hoạch và những bữa tiệc thịnh soạn.','Ancient and imposing':'Vị hộ vệ cổ xưa uy nghi canh giữ vùng đất bị lãng quên. Thân hình rắn chắc và linh khí huyền bí khiến nó trở thành bạn đồng hành lý tưởng.','The eleventh astrological':'Bảo Bình là cung thứ mười một, nổi tiếng thông minh và có tầm nhìn xa. Công vật lý +100, Công phép +100, HP +1000','The ninth astrological':'Nhân Mã là cung thứ chín, thẳng thắn, thích phiêu lưu, lạc quan và độc lập. Công vật lý +100, Công phép +100, HP +1000','This ruthless Tauren':'Vì bộ tộc, chiến binh Tauren tàn nhẫn này sẵn sàng tắm máu loài người. Búa của hắn đã nghiền nát hàng vạn bộ xương.','“The red mud':'“Bùn đỏ sẽ không bao giờ nguôi cơn khát!” (Phỏng dịch từ bài ca Tauren về Karnatog)','The physical and the arcane':'Thể chất và phép thuật chỉ làm ta phân tâm. Sức mạnh đích thực đến từ trái tim.'}
source={'Events':'Sự kiện','Event':'Sự kiện','Events.':'Sự kiện','Events, Mystery Shop':'Sự kiện, Cửa Hàng Bí Ẩn','Shop':'Cửa hàng','VIP only.':'Dành riêng cho VIP','Magic Pot':'Bình Ma Thuật','Amethyst':'Tử Tinh','Class War.':'Đấu Trường Đồng Hệ','Holiday Events':'Sự kiện lễ hội','By synthesizing shards exchanged from the Crypt Shop':'Ghép mảnh đổi tại Cửa Hàng Hầm Mộ','By synthesizing shards exchanged in the Guild Shop':'Ghép mảnh đổi tại Cửa Hàng Bang','By synthesizing shards exchanged in the Arena Shop':'Ghép mảnh đổi tại Cửa Hàng Đấu Trường','Forge Ice Fang Card with Mount Spirit to activate':'Dùng Thú Hồn rèn Thẻ Nanh Băng để kích hoạt','Forge Evil Unicorn Card with Mount Spirit to activate':'Dùng Thú Hồn rèn Thẻ Kỳ Lân Hắc Ám để kích hoạt',"Forge Nightshade Card with Mount Spirit from the Warrior's Mark to activate.":'Dùng Thú Hồn từ Dấu Ấn Chiến Binh để rèn Thẻ Dạ Ảnh'}
for cat,r,k,s in records:
 if cat not in fields:continue
 v=next((t for a,t in fixlong.items() if s.startswith(a)),None)
 if cat=='MountTempInfos' and 'Source:' in s:
  suffix=source[s.split('Source:')[-1].strip()]
  if not v:
   base=s.split('Source:')[0].strip()
   v=L.render(s,over,cache).split('Nguồn')[0].split('Source:')[0].strip()
   v=v.replace('ngọn núi','thú cưỡi').replace('Ngọn núi','Thú cưỡi')
  v=v.rstrip('. ')+'. Cách nhận: '+suffix+'.'
 if v and L.accepted(s,v):manual[s]=v
over.update(manual)

manual.update({'Rose Moon':'Trăng Hoa Hồng','Sweet Romance':'Tình Yêu Ngọt Ngào'})
def translate(c,s):
 if s in manual and not s.endswith('(Bounty)') and L.accepted(s,manual[s]):return manual[s]
 if c in ('PawnTempInfos','GameHeroTemp','MapNodeInfos') and re.fullmatch('[A-Za-z]+',s) and not L.manual(s,over):return s
 if s.startswith('<font') and 'Use Kim Cương' in s:return s[:s.index('>')+1]+'Dùng Kim Cương hoặc Kim Cương Khóa một lần để hoàn thành nhiệm vụ.</font><br>Hãy ghé cửa hàng để mua vật phẩm hỗ trợ bạn và quân đội trong chiến đấu.'
 if 'Use the item ' in s and ' Title Chest to activate' in s:
  return 'Dùng Rương Danh Hiệu '+s.split('Use the item ')[1].split(' Title Chest')[0]+' để kích hoạt danh hiệu.'
 if s.startswith('Title Attributes:'):return s.replace('Title Attributes:', 'Thuộc tính danh hiệu:')
 k=re.sub(r'\d+','#',s)
 t=mapping.get(c,{}).get(k) or patterns.get(k) or manual.get(k)
 if t:
  nums=iter(re.findall(r'\d+',s))
  t=re.sub('#',lambda m:next(nums),t)
  if s.endswith('(Bounty)'):t+=' (Thưởng)'
  return t
 if s in manual:return manual[s]
 if not eligible(c,s):return s
 return L.render(s,over,cache)
diff=[];untranslated=set()
for c,r,k,s in records:
 if c not in fields:continue
 t=titles[r.get('TemplateId')] if c=='AppellInfos' and k in ('Title','Perfix') and s==r.get('Title') and r.get('TemplateId') in titles else translate(c,s)
 if t!=s and L.accepted(s,t):
  r.set(k,t);diff.append((c,k,s,t))
 elif s not in manual and re.search('[a-zA-Z]{3}',s):untranslated.add(s)
lang=L.uncompressed(root/L.LANGUAGE)
lines=L.split_lang(lang)
orig=L.split_lang(lang)
fix={'CD Respwn:':'Hồi sinh sau:','Rak: {0}':'Hạng: {0}','VIP Lvl: {0}':'Cấp VIP: {0}','Obetain':'Nhận','Nhanh Purchase':'Mua nhanh','Ostain {0} {1} Astral':'Nhận {0} Tinh Vận {1}','{0} lvl. {1}':'{0} cấp {1}'}
helptext={}
for (key,original),tr in zip(read('help-source.json').items(),(work/'help.txt').read_text('utf-8-sig').splitlines(),strict=True):
 pieces=L.split_text(original)
 repl=iter(tr.split('|'))
 for idx in range(0,len(pieces),2):
  part=pieces[idx]
  if re.search('[a-zA-Z]{2}',part):pieces[idx]=part.replace(part.strip(),next(repl))
 assert next(repl,None)==None
 helptext[key]=''.join(pieces)
 assert L.accepted(original,helptext[key]),(key,L.signature(original)[1],L.signature(helptext[key])[1])
for i,k,s in L.language_values(orig):
 t=fix.get(s,s).replace('Hotkey:', 'Phím tắt:').replace('>Obetain<','>Nhận<').replace('Cloud City','Đảo Mây').replace('Autaric Plains','Đồng Bằng Autaric').replace('Lvl. ','Cấp ')
 t=helptext.get(k,t)
 if t!=s and L.accepted(s,t):lines[i]=k+':'+t;diff.append(('language',k,s,t))
bom=b'\xef\xbb\xbf'
new=(bom if raw.startswith(bom) else b'')+L.ET.tostring(xml,encoding='utf8',xml_declaration=raw.removeprefix(bom).startswith(b'<?xml')).replace(b"encoding='utf8'",b"encoding='utf-8'")
newlang=(bom if lang.startswith(bom) else b'')+''.join(lines).encode()
L.verify(L.root_xml(raw),L.root_xml(new),orig,L.split_lang(newlang))
for p,data in [(L.TEMPLATE,new),(L.LANGUAGE,newlang)]:
 f=out/p;f.parent.mkdir(exist_ok=True,parents=True);f.write_bytes(zlib.compress(data,9))
(out/L.LANGUAGE).with_name('language.txt.descomprimido').write_bytes(newlang)
dump('changes.json',diff);dump('review.json',sorted(untranslated))
print(len(diff),len(untranslated),collections.Counter(x[0] for x in diff))
maps={r.get('Id'):r.get('MapName') for r in xml.find('MapInfos')}
src=Path(L.LANGUAGE.parts[0])/'images/mapName'
dest=out/src
dest.mkdir(exist_ok=True,parents=True)
for id in [p.stem for p in (root/src).glob('*.png')]+['10000']:
 if not maps.get(id):continue
 text=maps[id]
 font=ImageFont.truetype('portal/public/fonts/arialbd.ttf',49)
 while True:
  l,t,r,b=font.getbbox(text)
  if b-t<=52 and r-l<=475:break
  font=font.font_variant(size=font.size-1)
 im=Image.new('RGBA',(r-l+14,64))
 ImageDraw.Draw(im).text((7-l,(64-b+t)//2-t),text,font=font,fill='white',stroke_width=5,stroke_fill='#cb5500')
 im.save(dest/(id+'.png'))
print('Map labels',len(list(dest.glob('*.png'))))

