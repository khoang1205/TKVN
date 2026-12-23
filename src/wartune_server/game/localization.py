"""Chuỗi hiển thị tiếng Việt do máy chủ gửi tới người chơi."""

from __future__ import annotations

import json
import re
from pathlib import Path

from google.protobuf.message import Message

from ..protocol.messages import wartune_pb2 as pb

VI_TEXT: dict[str, str] = json.loads(Path(__file__).with_name("vi.json").read_text(encoding="utf-8"))
VI_ITEM_NAMES: dict[str, str] = json.loads(Path(__file__).with_name("vi_items.json").read_text(encoding="utf-8"))

_REWARDS = {
    "Gold": "vàng",
    "Golds": "vàng",
    "Bound Balens": "Kim cương khóa",
    "Balens": "Kim cương",
    "Hero EXP": "EXP Anh hùng",
    "Guild Contribution": "cống hiến bang hội",
    "Amethyst": "thạch anh tím",
    "Kyanite": "tinh thạch Kyanite",
}
_REWARD_NAMES = re.compile(r"\b(" + "|".join(_REWARDS) + r")(?=\s*x\s*\d|,|$)")
_REWARD_ITEMS = re.compile(r"(^|,\s*)([^,]+?)(\s*x\s*\d+)(?=\s*[,!.]|\s*$)")
_PACK_COUNT = re.compile(r"(.+?)\s*\*\s*(\d+)")
_ITEM_LEVEL = re.compile(r"Lvl\.\s+(\d+)\s+(.+)")
_PURCHASE = re.compile(r"Successfully purchased (.+) x(\d+)\.")
_REWARD_PREFIXES = {
    "Received:": "Đã nhận:",
    "Congrats! You earned:": "Chúc mừng! Bạn đã nhận:",
    "Successfully retrieved ": "Đã nhận thành công: ",
    "Removal successful! You received:": "Tháo thành công! Đã nhận:",
}
_FORMATS = (
    (r"Received ([\d,]+) EXP(?: )?", r"Đã nhận \1 EXP"),
    (
        r"Received ([\d,]+) EXP \(Including ([\d,]+) World EXP, ([\d,]+) Offline EXP\)",
        r"Đã nhận \1 EXP (gồm \2 EXP thế giới và \3 EXP ngoại tuyến)",
    ),
    (r"Points\s+([+-]?[\d,]+)", r"Điểm \1"),
    (r"Your devotion level has increased to (\d+)\.", r"Điểm năng động của bạn đã tăng lên \1."),
    (r"Requires character Level of (\d+)", r"Yêu cầu nhân vật cấp \1."),
    (r"Successfully Recruited ([\d,]+) (.+)", r"Đã chiêu mộ \1 \2."),
    (r"Disband Successful\. You gained ([\d,]+) Daru\.", r"Giải tán thành công. Bạn đã nhận \1 Daru."),
    (r"(.+) successfully upgraded to Lvl\. (\d+)", r"Đã nâng cấp \1 lên cấp \2."),
    (r"(.+) has been upgraded to Lvl\. (\d+)", r"\1 đã được nâng lên cấp \2."),
    (r"Successfully levied ([\d,]+) gold!", r"Đã thu \1 vàng!"),
    (r"Your farm has been upgraded to level (\d+)!", r"Nông trại của bạn đã lên cấp \1!"),
    (
        r"Energized Successfully,Gold \+([\d,]+),Energy \+1,Tree of the Ancients EXP \+1",
        r"Tiếp năng lượng thành công! Vàng +\1, năng lượng +1, EXP Cổ Thụ +1.",
    ),
    (
        r"Gold \+([\d,]+),Tree of the Ancients EXP \+(\d+),Friendliness  \+1",
        r"Vàng +\1, EXP Cổ Thụ +\2, độ thân mật +1.",
    ),
    (r"Successfully unlocked (\d+) inventory row\(s\)\.", r"Đã mở thêm \1 hàng ô trong túi đồ."),
    (r"Multi-player Dungeon attempts increased by (\d+)", r"Tăng \1 lượt vào phụ bản tổ đội."),
    (r"Sale successful! You have received ([\d,]+) gold\.", r"Đã bán thành công và nhận \1 vàng."),
    (r"Entered \[(.+)\] and deducted (\d+) stamina\.", r"Đã vào [\1] và tiêu hao \2 thể lực."),
    (
        r"Entered \[(.+)\]\. You still have (\d+)/(\d+) multi-player dungeon attempts available\.",
        r"Đã vào [\1]. Bạn còn \2/\3 lượt vào phụ bản tổ đội.",
    ),
    (r"World Boss (.+) has spawned!", r"Boss thế giới \1 đã xuất hiện!"),
    (
        r"World Boss (.+) will appear in (\d+) minutes! Get ready for the battle of a lifetime!",
        r"Boss thế giới \1 sẽ xuất hiện sau \2 phút. Hãy chuẩn bị chiến đấu!",
    ),
    (r"World Boss requires level (\d+)\.", r"Cần đạt cấp \1 để đánh Boss thế giới."),
    (r"(.+) is attacking you!", r"\1 đang tấn công bạn!"),
    (
        r"You received: ([\d,]+) Points and ([\d,]+) Honor\., Cross-server PvP points \+([\d,]+)",
        r"Bạn nhận \1 điểm, \2 danh dự và \3 điểm PvP liên máy chủ.",
    ),
    (r"You lost: (\d+) Points\.", r"Bạn đã mất \1 điểm."),
    (r"Minecart dumped; you gained (\d+) Amethyst\.", r"Đã đổ xe mỏ. Bạn nhận \1 thạch anh tím."),
    (
        r"Retrieve Ranking Rewards: Golds x([\d,]+), Daru x([\d,]+)\.",
        r"Đã nhận thưởng xếp hạng: \1 vàng và \2 Daru.",
    ),
    (
        r"Your occupation of (.+) at (.+) has ended: the mine was refreshed\.",
        r"Bạn đã hết thời gian chiếm giữ \1 tại \2. Mỏ đã được làm mới.",
    ),
    (r"(.+) defeated your army and took (.+) at (.+)\.", r"\1 đã đánh bại quân của bạn và chiếm \2 tại \3."),
    (r"(.+) found an Enraged Fish! Click to help\.", r"\1 đã thấy Cá Cuồng Nộ! Bấm để trợ giúp."),
    (r"Received (.+) while fishing!", r"Đã câu được \1!"),
    (
        r"The Divine Altar is over\. (\d+) waves were defeated and you ranked #(\d+)\.",
        r"Thần Đàn đã kết thúc. Đã hạ \1 đợt quái và bạn xếp hạng \2.",
    ),
    (
        r"Guild \[(.+)\] has claimed victory, having earned ([\d,]+) more points than guild \[(.+)\]!",
        r"Bang hội [\1] chiến thắng, hơn bang hội [\3] \2 điểm!",
    ),
    (
        r"(.+) struck the final blow to defeat the World Boss (.+) and has been rewarded with ([\d,]+) Gold!",
        r"\1 đã tung đòn kết liễu Boss thế giới \2 và nhận \3 vàng!",
    ),
    (r"Complete Circuit Quests \((\d+)/(\d+)\) (.+)", r"Hoàn thành nhiệm vụ tuần hoàn (\1/\2) \3"),
    (r"(\d+) cards have been successfully activated\.", r"Đã kích hoạt \1 thẻ."),
    (r"(\d+) cards have been successfully upgraded", r"Đã nâng cấp \1 thẻ."),
    (r"(.+) gained (\d+) points of Card EXP\.", r"\1 nhận được \2 EXP thẻ."),
    (r"([\d,]+) EXP gained through Recovery\.", r"Đã nhận \1 EXP từ tính năng hoàn trả."),
    (r"Your verification code is (.+)\.", r"Mã xác minh của bạn là \1."),
    (r"parâmetro (\w+) inválido", r"Tham số \1 không hợp lệ."),
    (r"(.+) gave you (\d+) days of VIP\.", r"\1 đã tặng bạn \2 ngày VIP."),
    (r"(.+) gave you the King's Contract: (.+)\.", r"\1 đã tặng bạn Khế Ước Vua: \2."),
    (
        r"Your VIP service has been extended (\d+) hours; new expiration date is (\d{4}-\d{2}-\d{2})\.",
        r"VIP đã được gia hạn \1 giờ. Ngày hết hạn mới: \2.",
    ),
)
_PATTERNS = tuple((re.compile(source), target) for source, target in _FORMATS)
_BUILDINGS = {
    "Town Hall": "Phòng Thị Chính",
    "Barracks": "Trại Lính",
    "Cottage": "Nhà Dân",
    "Warehouse": "Kho Chứa",
    "Academy": "Học Viện",
    "Gold Refinery": "Lò Luyện Vàng",
    "Blacksmith": "Tiệm Rèn",
    "Hall of Heroes": "Anh Hùng Điện",
    "Arena": "Đấu Trường",
    "Enter the Alter of Ennoblement": "Đàn Phong Tước",
    "Tanks": "Chiến Xa",
    "Market": "Chợ",
    "Forgotten Catacombs": "Hầm Mộ Lãng Quên",
    "Homestead": "Gia Viên",
    "Farm": "Nông Trại",
    "Bounty Hall": "Sảnh Treo Thưởng",
    "Mystic's Gate": "Cổng Bí Ẩn",
    "Gold Production": "Sản Xuất Vàng",
    "Adv. Gold Production": "Sản Xuất Vàng Cao Cấp",
    "Troop HP": "Máu Quân",
    "Troop PATK": "Công Vật Lý Quân",
    "Troop PDEF": "Thủ Vật Lý Quân",
    "Troop MATK": "Công Phép Quân",
    "Troop MDEF": "Thủ Phép Quân",
    "Hero PATK": "Công Vật Lý Tướng",
    "Hero MATK": "Công Phép Tướng",
    "Hero PDEF": "Thủ Vật Lý Tướng",
    "Hero MDEF": "Thủ Phép Tướng",
    "Hero HP": "Máu Tướng",
    "Troop": "Quân Số",
    "Adv. Troop HP": "Máu Quân Cao Cấp",
    "Adv. Troop PATK": "Công Vật Lý Quân Cao Cấp",
    "Adv. Troop PDEF": "Thủ Vật Lý Quân Cao Cấp",
    "Adv. Troop MATK": "Công Phép Quân Cao Cấp",
    "Adv. Troop MDEF": "Thủ Phép Quân Cao Cấp",
    "Adv. Hero PATK": "Công Vật Lý Tướng Cao Cấp",
    "Adv. Hero MATK": "Công Phép Tướng Cao Cấp",
    "Adv. Hero PDEF": "Thủ Vật Lý Tướng Cao Cấp",
    "Adv. Hero MDEF": "Thủ Phép Tướng Cao Cấp",
    "Adv. Hero HP": "Máu Tướng Cao Cấp",
    "Adv. Hero Troop": "Quân Số Tướng Cao Cấp",
}
_UPGRADE_BUILDING = re.compile(r"^(.+) (?:successfully upgraded|has been upgraded) to Lvl\. (\d+)$")


_DATED_EVENT = re.compile(r"(\d{1,2})/(\d{1,2})\s+(.+)")


def localize_item_name(name: str) -> str:
    normalized = " ".join(name.split())
    if (translated := VI_ITEM_NAMES.get(normalized)) is not None:
        return translated
    if (pack := _PACK_COUNT.fullmatch(normalized)) and (translated := VI_ITEM_NAMES.get(pack[1])):
        return f"{translated} ×{pack[2]}"
    if (level := _ITEM_LEVEL.fullmatch(normalized)) and (translated := VI_ITEM_NAMES.get(level[2])):
        return f"{translated} cấp {level[1]}"
    return name


def _localize_reward_items(payload: str) -> str:
    payload = payload.replace("Balens khóa", "Kim cương khóa")
    payload = _REWARD_NAMES.sub(lambda match: _REWARDS[match[1]], payload)
    payload = _REWARD_ITEMS.sub(lambda match: f"{match[1]}{localize_item_name(match[2])}{match[3]}", payload)
    return localize_item_name(payload)


def localize_text(text: str, language: str = "vi") -> str:
    if language != "vi":
        return text
    if (translated := VI_TEXT.get(text.strip())) is not None:
        return translated
    if (dated := _DATED_EVENT.fullmatch(text.strip())) and (title := VI_TEXT.get(dated[3])):
        return f"{int(dated[2]):02d}/{int(dated[1]):02d} {title}"
    if purchase := _PURCHASE.fullmatch(text):
        return f"Đã mua thành công {localize_item_name(purchase[1])} ×{purchase[2]}."
    if up := _UPGRADE_BUILDING.fullmatch(text.strip()):
        bname = _BUILDINGS.get(up[1], up[1])
        if "successfully upgraded" in text:
            return f"Đã nâng cấp {bname} lên cấp {up[2]}."
        return f"{bname} đã được nâng lên cấp {up[2]}."
    for english, vietnamese in _REWARD_PREFIXES.items():
        if text.startswith(english):
            payload = text[len(english):].lstrip()
            return vietnamese.rstrip() + " " + _localize_reward_items(payload)
    for pattern, target in _PATTERNS:
        if match := pattern.fullmatch(text):
            return match.expand(target)
    return text


def _copy_with_localized_fields(message: Message, *fields: str) -> Message:
    values = {field: localize_text(getattr(message, field)) for field in fields if message.HasField(field)}
    if all(value == getattr(message, field) for field, value in values.items()):
        return message
    copy = type(message)()
    copy.CopyFrom(message)
    for field, value in values.items():
        setattr(copy, field, value)
    return copy


def _localize_shop_offers(message: pb.ShopMainRspMsg) -> pb.ShopMainRspMsg:
    changes = {}
    for index, offer in enumerate(message.discountInfo):
        translated = localize_item_name(offer.names)
        if translated != offer.names:
            changes[index] = translated
    if not changes:
        return message
    copy = pb.ShopMainRspMsg()
    copy.CopyFrom(message)
    for index, name in changes.items():
        copy.discountInfo[index].names = name
    return copy


def localize_message(code: int, message: Message) -> Message:
    """Dịch các trường hiển thị đã biết, giữ giá trị của gói dùng chung cho các phiên."""
    if isinstance(message, pb.ChatChannelMsg):
        is_system_chat = code == 83 and message.channel in (3, 10, 12) and message.otherId <= 0 and not message.name
        if (code == 111 and message.channel == 7) or is_system_chat:
            return _copy_with_localized_fields(message, "encodeMsg")
    elif isinstance(message, pb.NPCChatMsg):
        return _copy_with_localized_fields(message, "content")
    elif isinstance(message, pb.CampaignConfirmMsg):
        return _copy_with_localized_fields(message, "title", "body")
    elif isinstance(message, pb.CampaignNotifyMsg):
        return _copy_with_localized_fields(message, "body")
    elif isinstance(message, pb.TowerDiedMsg):
        return _copy_with_localized_fields(message, "title")
    elif isinstance(message, pb.GatewayMsg):
        return _copy_with_localized_fields(message, "notifyMsg")
    elif isinstance(message, pb.ShopMainRspMsg):
        return _localize_shop_offers(message)
    return message
