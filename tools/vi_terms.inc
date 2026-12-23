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
