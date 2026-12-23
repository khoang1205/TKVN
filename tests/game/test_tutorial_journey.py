"""Run the Enna Pass and first town quests over the real HTTP and game sockets."""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
from google.protobuf.message import Message

from tests.game.harness import Game, logged_in
from tests.test_end_to_end import TEMPLATES
from wartune_server.game import battle as battle_mod
from wartune_server.game.campaign import DONE, NORMAL
from wartune_server.protocol import Packet
from wartune_server.protocol.messages import wartune_pb2 as pb

pytestmark = pytest.mark.skipif(not TEMPLATES.exists(), reason="Thiếu data/templates/tempinfos.xml")


async def _request(game: Game, code: int, reply: int, step: str, message: Message | None = None) -> list[Packet]:
    game.client.send(code, message)
    try:
        async with asyncio.timeout(8):
            return await game.until(reply)
    except TimeoutError:
        pytest.fail(f"{step}: đã gửi {code}, quá hạn chờ gói {reply}", pytrace=False)


def _quest_updates(packets: list[Packet]) -> list[pb.QuestUpdatedRspMsg]:
    return [pb.QuestUpdatedRspMsg.FromString(p.body) for p in packets if p.code == 112]


def _quest_info(packets: list[Packet], quest_id: int) -> pb.QuestInfo:
    matches = [quest for update in _quest_updates(packets) for quest in update.quest if quest.templateId == quest_id]
    assert matches, f"Nhiệm vụ {quest_id}: máy chủ không gửi thông tin trong gói 112"
    return matches[-1]


def _completed(bits: bytes, quest_id: int) -> bool:
    offset, bit = divmod(quest_id - 1, 8)
    return offset < len(bits) and bool(bits[offset] & (1 << bit))


async def _checkpoint(game: Game, checkpoint: int, ready_quests: tuple[int, ...] = ()) -> None:
    packets = await _request(game, 5017, 1, f"Mốc hướng dẫn {checkpoint}", pb.NoviceReqMsgMsg(noviceProcess=checkpoint))
    player = next(pb.PlayerMsg.FromString(p.body) for p in packets if p.code == 3)
    assert player.noviceProcess == checkpoint, f"Mốc {checkpoint}: máy chủ đang lưu {player.noviceProcess}"
    for quest_id in ready_quests:
        assert _quest_info(packets, quest_id).condition_1 == 1, f"Nhiệm vụ {quest_id} chưa sẵn sàng ở mốc {checkpoint}"


async def _accept(game: Game, quest_id: int, progress: int = 0) -> None:
    packets = await _request(game, 5012, 112, f"Nhận nhiệm vụ {quest_id}", pb.QuestAddedMsg(questId=[quest_id]))
    info = _quest_info(packets, quest_id)
    assert not info.isComplete and info.condition_1 == progress, f"Nhiệm vụ {quest_id}: sai trạng thái khi nhận"


async def _turn_in(game: Game, quest_id: int) -> None:
    packets = await _request(game, 5014, 52, f"Nộp nhiệm vụ {quest_id}", pb.QuestFinishedReqMsg(templateId=quest_id))
    assert pb.QuestFinishedRspMsg.FromString(packets[-1].body).templateId == quest_id
    assert _quest_info(packets, quest_id).isComplete
    assert _completed(_quest_updates(packets)[-1].states, quest_id), f"Nhiệm vụ {quest_id}: thiếu bit trong gói 112"
    players = [pb.PlayerMsg.FromString(p.body) for p in packets if p.code == 3]
    assert _completed(players[-1].questSite, quest_id), f"Nhiệm vụ {quest_id}: thiếu bit trong gói 3"


async def _enter_enna(game: Game, map_id: int) -> dict[int, pb.CampaignNodeMsg]:
    packets = await _request(game, 5127, 143, f"Vào bản đồ {map_id}", pb.NoviceReqMsgMsg(type=1))
    room = next(pb.RoomCreatedMsg.FromString(p.body) for p in packets if p.code == 125)
    assert room.room.campaignId == map_id, f"Đợi bản đồ {map_id}, nhận {room.room.campaignId}"
    assert map_id != 10002 or any(p.code == 4124 for p in packets), "Dinah không đi theo sau khi kết nối lại"
    nodes = next(pb.CampaignNodeListMsg.FromString(p.body) for p in packets if p.code == 127)
    return {node.campDataId: node for node in nodes.node}


async def _arrive(game: Game, node_id: int, reply: int) -> list[Packet]:
    return await _request(game, 5125, reply, f"Đến điểm {node_id}", pb.CampaignReqMsg(paraInt1=node_id, paraBool1=True))


async def _continue_plot(game: Game, packets: list[Packet], node_id: int, reply: int) -> list[Packet]:
    plot = pb.PlotMsg.FromString(packets[-1].body)
    params = dict(arg.split(":", 1) for arg in plot.info[-1].param.split("|"))
    assert int(params["nodeId"]) == node_id and params["command"] == "2", f"Thoại {node_id}: sai lệnh tiếp theo"
    message = pb.CallBackReqMsg(mapId=int(params["mapId"]), nodeId=node_id, cmd=2)
    return await _request(game, 5032, reply, f"Hết thoại ở điểm {node_id}", message)


def _node_states(packets: list[Packet]) -> dict[int, int]:
    updates = [pb.CampaignNodeUpdateMsg.FromString(p.body) for p in packets if p.code == 128]
    return {node.nodeId: node.nodeState for node in updates}


async def _win(game: Game, packets: list[Packet], node_id: int) -> list[Packet]:
    prepare = pb.BattlePrepareMsg.FromString(packets[-1].body)
    try:
        async with asyncio.timeout(12):
            won = await game.fight(prepare)
    except TimeoutError:
        pytest.fail(f"Trận {node_id}: quá hạn chờ gói kết quả 4103", pytrace=False)
    report = next(pb.BattleReportMsg.FromString(p.body) for p in won if p.code == 4103)
    assert report.battleResult == 1, f"Trận {node_id}: kết quả {report.battleResult}, cần thắng để tiếp tục"
    return won


@pytest.mark.parametrize("route", ["normal", "bear-recovery", "second-map-recovery"])
async def test_new_character_reaches_first_town_quest(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, route: str
) -> None:
    missed_bear_checkpoints = route != "normal"
    missed_second_map_checkpoints = route == "second-map-recovery"
    monkeypatch.setattr(battle_mod, "FRAME_SECONDS", 0.001)
    async with logged_in(tmp_path, novice=None, language="vi") as game:
        initial = [pb.PlayerMsg.FromString(p.body) for p in game.login_packets if p.code == 3]
        assert initial[-1].noviceProcess == 0
        assert _quest_info(game.login_packets, 10).condition_1 == 0

        await _checkpoint(game, 11000)
        first = await _enter_enna(game, 10001)
        await _checkpoint(game, 11300)
        won = await _win(game, await _arrive(game, 1000103, 157), 1000103)
        assert _node_states(won).get(first[1000103].nodeId) == DONE
        await _checkpoint(game, 11400)
        await _checkpoint(game, 11600)
        won = await _win(game, await _arrive(game, 1000104, 157), 1000104)
        assert _node_states(won).get(first[1000104].nodeId) == DONE
        await _checkpoint(game, 12000, (10,))
        if not missed_bear_checkpoints:
            await _turn_in(game, 10)
            await _accept(game, 30)
            await _checkpoint(game, 12500)
            await _checkpoint(game, 13000)

        plot = await _arrive(game, 1000110, 138)
        plot = await _continue_plot(game, plot, 1000110, 138)
        await _continue_plot(game, plot, 1000110, 128)
        plot = await _arrive(game, 1000106, 138)
        won = await _win(game, await _continue_plot(game, plot, 1000106, 157), 1000106)
        assert _node_states(won).get(first[1000106].nodeId) == DONE
        if missed_bear_checkpoints:
            assert _node_states(won).get(first[1000108].nodeId) == NORMAL
        if route == "bear-recovery":
            game = await game.connect()
            resumed_nodes = await _enter_enna(game, 10001)
            assert resumed_nodes[1000108].state == NORMAL
        if not missed_bear_checkpoints:
            await _checkpoint(game, 13500, (30,))
            await _turn_in(game, 30)
            await _checkpoint(game, 14000)
            opened = await game.until(128)
            assert _node_states(opened).get(first[1000108].nodeId) == NORMAL
            await _checkpoint(game, 15300)
            await _request(game, 5032, 4124, "Dinah đi theo", pb.CallBackReqMsg(mapId=10001, nodeId=1000106, cmd=2))
            await _checkpoint(game, 15500)

        portal = await _arrive(game, 1000108, 131)
        room = next(pb.RoomCreatedMsg.FromString(p.body) for p in portal if p.code == 125)
        assert room.room.campaignId == 10002 and any(p.code == 4124 for p in portal)
        assert [pb.QuestFinishedRspMsg.FromString(p.body).templateId for p in portal if p.code == 52] == (
            [10, 30] if missed_bear_checkpoints else []
        )
        second = next(pb.CampaignNodeListMsg.FromString(p.body) for p in portal if p.code == 127)
        nodes = {node.campDataId: node for node in second.node}

        await _accept(game, 40)
        if missed_second_map_checkpoints:
            for stale in (12500, 13000):
                await _request(game, 5017, 1, f"Mốc cũ {stale}", pb.NoviceReqMsgMsg(noviceProcess=stale))
        else:
            await _checkpoint(game, 16000)
        chest = await _arrive(game, 1000202, 128)
        weapon = next(pb.ItemMovedListMsg.FromString(p.body).moved[0].item for p in chest if p.code == 115)
        assert weapon.templateId == 1013002
        login_army = next(pb.ArmyArmyMsg.FromString(p.body) for p in game.login_packets if p.code == 150)
        if not missed_second_map_checkpoints:
            await _checkpoint(game, 16500)
        equip = pb.ItemReqMsg(
            beginBagType=1, beginPos=weapon.pos, endBagType=4, endObjId=login_army.simpleHeroInfo.heroId, endPos=0
        )
        await _request(game, 5005, 115, "Trang bị vũ khí trong rương", equip)
        equipped = pb.ItemMovedListMsg.FromString((await game.until(115))[-1].body).moved
        assert any(item.item.templateId == weapon.templateId and item.item.bagType == 4 for item in equipped)
        if not missed_second_map_checkpoints:
            await _checkpoint(game, 16700)
            await _checkpoint(game, 17000)
        won = await _win(game, await _arrive(game, 1000203, 157), 1000203)
        assert _node_states(won).get(nodes[1000203].nodeId) == DONE
        if not missed_second_map_checkpoints:
            await _checkpoint(game, 17500, (40,))
            await _checkpoint(game, 18000)
        await _arrive(game, 1000208, 128)
        plot = await _arrive(game, 1000205, 138)
        won = await _win(game, await _continue_plot(game, plot, 1000205, 157), 1000205)
        assert _node_states(won).get(nodes[1000206].nodeId) == NORMAL
        if missed_second_map_checkpoints:
            exit_packets = await _arrive(game, 1000206, 134)
            assert _quest_info(exit_packets, 40).condition_1 == 1
            game.client.send(8747, pb.SimplePropertyMsg(param7=True))
            game = await game.connect()
            resumed = [pb.PlayerMsg.FromString(p.body) for p in game.login_packets if p.code == 3]
            assert resumed[-1].noviceProcess == 18500, "Đã thắng cả hai trận nhưng mất mốc 18500 khi kết nối lại"
            assert _quest_info(game.login_packets, 40).condition_1 == 1
            resumed_nodes = await _enter_enna(game, 10002)
            assert resumed_nodes[1000205].state == DONE and resumed_nodes[1000206].state == NORMAL
        else:
            await _checkpoint(game, 18500)
        await _turn_in(game, 40)
        await _accept(game, 45, progress=1)
        await _turn_in(game, 45)
        await _accept(game, 50)
        await _checkpoint(game, 18600)
        await _arrive(game, 1000206, 134)

        await _request(game, 9525, 4938, "Hiện boss ngoài thành", pb.MapBossQuestMsg(mapId=1))
        grid = await _request(game, 8201, 169, "Hiện thành", pb.PhysicUpdateReqMsg(reqGrid="0_0", mapId=1))
        assert any(
            castle.occupyPlayerId == game.user_id
            for p in grid
            if p.code == 4129
            for castle in pb.PhysicListUpdateMsg.FromString(p.body).baseCastle
        )
        await _win(game, await _request(game, 8251, 157, "Đánh boss ngoài thành"), 8251)
        await _checkpoint(game, 19000)
        await _request(game, 8747, 4382, "Vào thành sau trận boss", pb.SimplePropertyMsg(param7=True))
        buildings = await _request(game, 8281, 104, "Khởi tạo công trình và hàng xây dựng")
        queue = pb.OrderInfoMsg.FromString(buildings[-1].body)
        assert queue.orderType == 1 and queue.remainTime == 0
        hall = next(
            building
            for p in buildings
            if p.code == 4130
            for building in pb.BuildingInfoListMsg.FromString(p.body).building
            if building.sonType == 901
        )
        await _checkpoint(game, 20000)
        upgraded = await _request(
            game, 8203, 4130, "Nâng Tòa Thị Chính", pb.BuildingOptionReqMsg(buildingId=hall.buildingId)
        )
        assert any(
            b.buildingId == hall.buildingId and b.templateId == 90102
            for b in pb.BuildingInfoListMsg.FromString(upgraded[-1].body).building
        )
        await _turn_in(game, 50)
        before = await game.server.services.characters.snapshot(game.user_id)
        game.client.send(5014, pb.QuestFinishedReqMsg(templateId=50))
        await _accept(game, 51, progress=2)
        after = await game.server.services.characters.snapshot(game.user_id)
        assert (before.character.total_gp, before.character.gold) == (after.character.total_gp, after.character.gold)
        await _turn_in(game, 51)
        await _accept(game, 52)

        game = await game.connect()
        updates = _quest_updates(game.login_packets)
        for quest_id in (10, 30, 40, 45, 50, 51):
            assert _completed(updates[-1].states, quest_id), f"Nhiệm vụ {quest_id} mất sau khi kết nối lại"
        assert not _quest_info(game.login_packets, 52).isComplete


async def test_second_map_exit_does_not_restore_checkpoint_if_bear_was_skipped(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(battle_mod, "FRAME_SECONDS", 0.001)
    async with logged_in(tmp_path, novice=16700, language="vi") as game:
        nodes = await _enter_enna(game, 10002)
        assert nodes[1000203].state == NORMAL
        plot = await _arrive(game, 1000205, 138)
        won = await _win(game, await _continue_plot(game, plot, 1000205, 157), 1000205)
        assert _node_states(won).get(nodes[1000206].nodeId) == NORMAL
        await _arrive(game, 1000206, 134)
        saved = await game.server.services.characters.snapshot(game.user_id)
        assert saved.character.novice_process == 16700, "Không được đánh dấu qua bản đồ khi chưa thắng gấu"


async def test_http_checkpoint_updates_active_quests_before_relogin(tmp_path: Path) -> None:
    async with logged_in(tmp_path, novice=None, language="vi") as game:
        assert _quest_info(game.login_packets, 10).condition_1 == 0
        form = {"op": 1, "userid": game.user_id, "noviceprocess": 12000, "key": game.key}
        async with game.http.post("/updateplayernovice", data=form) as response:
            assert await response.text() == "12000"
        saved = await game.server.services.characters.snapshot(game.user_id)
        quest = next(q for q in saved.quests if q.template_id == 10)
        assert quest.progress == 1, "Mốc 12000 đã lưu nhưng nhiệm vụ 10 chưa ghi đủ điều kiện"
        await _turn_in(game, 10)


async def test_login_restores_quest_progress_for_old_characters(tmp_path: Path) -> None:
    async with logged_in(tmp_path, novice=None, language="vi") as game:
        service = game.server.services.characters
        await game.server.online.kick(game.user_id)
        old = await service.snapshot(game.user_id)
        old.character.novice_process = 20000
        await service.save(old.character)

        game = await game.connect()
        quest = _quest_info(game.login_packets, 10)
        assert (quest.isComplete, quest.condition_1) == (False, 1)
        await _turn_in(game, 10)
        await _accept(game, 30, progress=1)
