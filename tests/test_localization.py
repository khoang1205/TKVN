import json
from pathlib import Path

from wartune_server.game import arena
from wartune_server.game.events import EventCatalog
from wartune_server.game.handlers.events import active_info
from wartune_server.game.handlers.pet_defend import OPENED, OVER, SUBSIDED
from wartune_server.game.handlers.space import _pet_island_map
from wartune_server.game.localization import localize_message, localize_text
from wartune_server.protocol.messages import wartune_pb2 as pb
from wartune_server.templates.repository import GameTemplates


def test_localizes_system_packets_without_mutating_them() -> None:
    alert = pb.ChatChannelMsg(channel=7, encodeMsg="Received: 50,000 Gold, Skeleton Key x2")
    translated = localize_message(111, alert)
    assert translated == pb.ChatChannelMsg(channel=7, encodeMsg="Đã nhận: 50,000 vàng, Chìa Khóa Xương x2")
    assert alert.encodeMsg == "Received: 50,000 Gold, Skeleton Key x2"

    dialogue = pb.CampaignConfirmMsg(title="Note", body="Are you sure you want to defend?", mapId=3644)
    assert localize_message(29, dialogue) == pb.CampaignConfirmMsg(
        title="Thông báo", body="Bạn có muốn tham gia phòng thủ?", mapId=3644
    )


def test_leaves_player_messages_and_english_mode_intact() -> None:
    player_message = pb.ChatChannelMsg(channel=10, name="Player", otherId=23, encodeMsg="Inventory Full")
    assert localize_message(83, player_message) is player_message
    assert localize_text("Inventory Full", "en") == "Inventory Full"


def test_localizes_bundled_event_copy() -> None:
    path = Path(__file__).resolve().parents[1] / "data" / "events.json"
    entries = EventCatalog.load(path).actives
    assert entries
    for activity in entries:
        original = active_info(activity)
        translated = active_info(activity, "vi")
        assert translated.activeId == original.activeId
        assert translated.packages == original.packages
        for field in ("title", "detail", "conditionDetail"):
            text = getattr(original, field)
            if text.strip() not in {"", "-"}:
                assert getattr(translated, field) != text, text


def test_localizes_bundled_shop_names_without_changing_offer_data() -> None:
    root = Path(__file__).resolve().parents[1]
    path = root / "src/wartune_server/persistence/migrations/versions/0053_ofertas_da_loja.json"
    catalog = json.loads(path.read_text(encoding="utf-8"))
    original = pb.ShopMainRspMsg(flag=catalog["flag"])
    for offer in catalog["offers"]:
        original.discountInfo.add(**offer)
    original_bytes = original.SerializeToString()

    translated = localize_message(4238, original)
    assert isinstance(translated, pb.ShopMainRspMsg)
    assert translated.flag == original.flag
    assert original.SerializeToString() == original_bytes
    for source, target in zip(original.discountInfo, translated.discountInfo, strict=True):
        assert target.names != source.names, source.names
        expected = pb.MainDiscountInfo()
        expected.CopyFrom(source)
        expected.names = target.names
        assert target == expected


def test_localizes_known_items_in_receipts_and_reward_messages() -> None:
    assert localize_text("Successfully purchased Crystal Shard*300 x2.") == (
        "Đã mua thành công Mảnh Tinh Thạch ×300 ×2."
    )
    assert localize_text("Received: Lvl. 5 Luck Stone x5, Unknown Item x1") == (
        "Đã nhận: Đá May Mắn cấp 5 x5, Unknown Item x1"
    )
    assert localize_text("Received: Lvl. 1 PDEF Boost") == "Đã nhận: Tăng Phòng Thủ Vật Lý cấp 1"


def test_pet_island_sends_vietnamese_names_and_dialogue() -> None:
    original = _pet_island_map(20001, "en").node_list()
    translated = _pet_island_map(20001, "vi").node_list()
    nodes = {node.nodeName: node for node in translated.node}
    assert "Cổng Huyền Bí – Tầng 2" in nodes
    assert "[Nước] Tinh Linh Nổi Loạn Tinh Anh" in nodes
    assert nodes["Người Lạ Mặt"].param3.startswith("Tìm hiểu Thức Tỉnh Tinh Linh|")
    assert nodes["Alice"].param3.startswith("Đổi Tinh Linh|Bạn trẻ tinh mắt đấy!")
    assert nodes["Cổng Huyền Bí"].param5 == "Rời Đảo Tinh Linh"
    for source, target in zip(original.node, translated.node, strict=True):
        expected = pb.CampaignNodeMsg()
        expected.CopyFrom(source)
        expected.nodeName = target.nodeName
        if source.masterType == 61:
            assert source.param3.count("|") == target.param3.count("|")
            expected.param3, expected.param5 = target.param3, target.param5
        assert target == expected
    assert _pet_island_map(20001, "en").node_list() == original


def test_localizes_live_sylph_defense_notices_and_pet_materials() -> None:
    for source, part in zip((OPENED, SUBSIDED, OVER), ("đã mở", "lắng xuống", "đã kết thúc"), strict=True):
        packet = pb.ChatChannelMsg(channel=12, encodeMsg=source, otherId=-1, isCenterTip=True)
        copy = localize_message(83, packet)
        assert isinstance(copy, pb.ChatChannelMsg)
        assert part in copy.encodeMsg and copy.isCenterTip
    assert localize_text("Received: Adv. Sepulcrum x2, Heritage Stone x1") == (
        "Đã nhận: Đá Tinh Linh Cao Cấp x2, Đá Kế Thừa x1"
    )


def test_translates_template_pet_name_without_touching_battle_stats() -> None:
    row = {"TemplateId": "101102", "TemplateName": "Amazon Queen", "ChangeSkills": "704001", "PetType": "101"}
    templates = GameTemplates({"PetTempInfos": [row]})
    original = arena.pet_unit(101102, 50, 2, 1, 1, 1, 12, 23, templates)
    translated = arena.pet_unit(101102, 50, 2, 1, 1, 1, 12, 23, templates, language="vi")
    assert original["nickName"] == "Amazon Queen"
    assert translated == {**original, "nickName": "Nữ Hoàng Amazon"}
    robot = arena.Robot(1300001400, 50)
    assert arena.pet_robot_info(robot, templates, language="vi").petInfo[0].petName == "Nữ Hoàng Amazon"
