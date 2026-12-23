"""Testes de regressão para correções de missões (estado, Catacombs, minas, Cloud City, campanhas 0152, Ilha dos Pets)."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy import text

from tests.game.harness import Game, logged_in
from tests.test_end_to_end import TEMPLATES
from wartune_server.domain.models import Item, Pawn, Quest, WildLand
from wartune_server.game import battle as battle_mod
from wartune_server.game import maze as mz
from wartune_server.game import mines, rules
from wartune_server.game.handlers import space as space_mod
from wartune_server.game.session import GameSession
from wartune_server.persistence.database import Database
from wartune_server.protocol.messages import wartune_pb2 as pb
from wartune_server.templates.repository import GameTemplates

pytestmark = pytest.mark.skipif(not TEMPLATES.exists(), reason="precisa de data/templates/tempinfos.xml")


def _session(g: Game) -> GameSession:
    s = g.server.online.get(g.user_id)
    assert s is not None and s.snapshot is not None
    return s


async def test_pawn_upgrade_quest_101_syncs_existing_pawn_level(tmp_path: Path) -> None:
    """Se a tropa já estiver no nível pedido (tipo 10, checkPawnGrades), aceitar e concluir a 101 funciona."""
    async with logged_in(tmp_path, novice=35200) as g:
        s = _session(g)
        snap = s.snapshot
        assert snap is not None
        snap.character.grades = 15
        snap.pawns.append(Pawn(g.user_id, 10103, castle_count=100))  # Lancer nível 3 (101 pede >= 2)
        snap.quests.append(Quest(g.user_id, 101, datetime.now(UTC)))
        await g.server.services.characters.save(snap.character, *snap.pawns, *snap.quests)

        g.client.send(5014, pb.QuestFinishedReqMsg(templateId=101))
        got = await g.until(52)
        done = pb.QuestFinishedRspMsg.FromString(got[-1].body)
        assert done.templateId == 101
        assert rules.quest(snap, 101).completed  # type: ignore[union-attr]


async def test_catacombs_quest_6_syncs_max_index_record(tmp_path: Path) -> None:
    """Tipo 38 (checkMazeRecord): chegar ao andar 2 (maxIndex 2) conclui Q6 tanto ao subir quanto pelo estado."""
    async with logged_in(tmp_path, novice=35200) as g:
        s = _session(g)
        snap = s.snapshot
        assert snap is not None
        snap.character.grades = 25
        now = s.ctx.clock.now()
        tower = mz.Tower(index=2, record=2)
        await g.server.services.characters.save(snap.character, mz.store(snap, tower, now, mz.CATACOMBS))
        snap.quests.append(Quest(g.user_id, 6, now))
        await g.server.services.characters.save(*snap.quests)

        g.client.send(5014, pb.QuestFinishedReqMsg(templateId=6))
        got = await g.until(52)
        assert pb.QuestFinishedRspMsg.FromString(got[-1].body).templateId == 6


async def test_mine_quest_282_and_formation_160_sync(tmp_path: Path) -> None:
    """Minas ocupadas creditam também Q282 (More Gold Mines) e formação já alterada credita Q160."""
    async with logged_in(tmp_path, novice=35200) as g:
        s = _session(g)
        snap = s.snapshot
        assert snap is not None and snap.castle is not None and snap.leader is not None
        now = s.ctx.clock.now()
        snap.castle.map_id = 1
        snap.wild_lands.append(WildLand(g.user_id, 90001, now, map_id=1, pos_x=10, pos_y=10))
        snap.wild_lands.append(WildLand(g.user_id, 90002, now, map_id=1, pos_x=20, pos_y=20))
        q282 = Quest(g.user_id, 282, now)
        q160 = Quest(g.user_id, 160, now)
        snap.quests.extend([q282, q160])
        snap.leader.fight_pos = 3

        moved = mines.sync_mine_quests(snap, s.ctx.templates, now)
        assert q282 in moved and q282.progress == 2

        changed = rules.update_state_quests(snap, s.ctx.templates, [q160])
        assert q160 in changed and q160.progress == 1


async def test_visit_cloud_city_quest_187_completes_on_enter_space(tmp_path: Path) -> None:
    """No nv >= 15 com novice_process 35200 e Q187 aberta, entrar na Cidade do Céu (8688) conclui a Q187."""
    async with logged_in(tmp_path, novice=35200) as g:
        s = _session(g)
        snap = s.snapshot
        assert snap is not None
        snap.character.grades = 15
        snap.character.novice_process = 35200
        q187 = Quest(g.user_id, 187, s.ctx.clock.now())
        snap.quests.append(q187)
        await g.server.services.characters.save(snap.character, q187)

        g.client.send(8688, pb.SimplePropertyMsg())
        await g.until(112)
        assert snap.character.novice_process == 35400
        assert rules.quest_done(snap, s.ctx.templates, q187, s.ctx.clock.now())


async def test_all_active_campaign_quests_exist_after_migration_0152(database: Database) -> None:
    """Após a migração 0152, todas as campanhas do banco têm os soldados (25), chefes (26) e drops (27/28) das missões ativas."""
    t = GameTemplates.parse(TEMPLATES.read_bytes())
    async with database.engine.connect() as conn:
        rows = (await conn.execute(text("SELECT campaign_id, data FROM campaign_contents"))).all()
    camps = {int(cid): json.loads(raw) for cid, raw in rows}
    active = {int(r["TemplateId"]): r for r in t.rows("QuestTemps") if r["StartDate"] <= "2026-12-07 00:00:00" <= r["EndDate"]}

    pawns_by_camp: dict[int, set[int]] = {}
    heroes_by_camp: dict[int, set[int]] = {}
    drops_by_camp: dict[int, set[int]] = {}
    for cid, c in camps.items():
        pawns_by_camp[cid] = {
            int(s["tempId"])
            for b in c.get("battles", {}).values()
            for s in [*b.get("soldiers", []), *(u for w in b.get("reinforce", []) for u in w)]
            if int(s.get("side", 0)) == 2
        }
        heroes_by_camp[cid] = {
            int(h["tempId"])
            for b in c.get("battles", {}).values()
            for h in b.get("heroes", [])
            if int(h.get("side", 0)) == 2
        }
        drops_by_camp[cid] = {int(d[0]) for dl in c.get("drops", {}).values() for d in dl}
        drops_by_camp[cid] |= {int(col[0]) for col in c.get("collect", {}).values()}

    # Necropolis (8101) gera seus andares por maze.content
    nec = mz.content(t, mz.settings(None, mz.NECROPOLIS), mz.NECROPOLIS)
    drops_by_camp[8101] = {int(d[0]) for dl in nec["drops"].values() for d in dl}

    broken_25, broken_26, broken_27_28 = [], [], []
    for cond in t.rows("QuestCondictionInfos"):
        qid = int(cond["TemplateId"])
        if qid not in active:
            continue
        ct, cid = int(cond["CondictionType"]), int(cond["Para3"])
        if ct == 25 and qid != 510:  # Q510 (2130 ausente do XML) é creditada em campaign._dungeon_loot na 1106
            if int(cond["Para1"]) not in pawns_by_camp.get(cid, set()):
                broken_25.append((qid, cid, int(cond["Para1"])))
        elif ct == 26 and cid != 0:  # Q921 (camp 0, The Stranger 20010) é na Ilha dos Pets
            hids = {int(x) for x in cond["Para1"].split(",") if x}
            if not (hids & heroes_by_camp.get(cid, set())):
                broken_26.append((qid, cid, sorted(hids)))
        elif ct in (27, 28) and cid != 0:  # Q920 (camp 0, Sylph Essence) é na Ilha dos Pets
            iid = int(cond["Para1"])
            iro = t.get("ItemTempInfos", iid) or {}
            if iro.get("SonType") == "210" and iid not in drops_by_camp.get(cid, set()):
                broken_27_28.append((qid, cid, iid))

    assert broken_25 == []
    assert broken_26 == []
    assert broken_27_28 == []


async def test_type_28_quest_goods_wanted_and_pet_island_q920_q921(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Itens de missão tipo 28 só caem com a missão aberta; The Stranger (20010) e Iris na Ilha dos Pets concluem Q921 e Q920."""
    monkeypatch.setattr(battle_mod, "FRAME_SECONDS", 0.001)
    async with logged_in(tmp_path, novice=35200) as g:
        s = _session(g)
        snap = s.snapshot
        assert snap is not None and snap.leader is not None
        t = s.ctx.templates
        now = s.ctx.clock.now()

        # Tipo 28: sem missão aberta não cai; com missão aberta cai
        assert not rules.quest_goods_wanted(snap, t, 2100010, 1104)
        assert not rules.quest_goods_wanted(snap, t, 2100031, 8101)
        snap.quests.append(Quest(g.user_id, 460, now))
        snap.quests.append(Quest(g.user_id, 927, now))
        assert rules.quest_goods_wanted(snap, t, 2100010, 1104)
        assert rules.quest_goods_wanted(snap, t, 2100031, 8101)

        # Ilha dos Pets (20001): lutar contra The Stranger (2000149, hero 20010) conclui Q921 e dropa Sylph Essence (Q920)
        snap.character.grades = 55
        snap.leader.grades = 55
        snap.leader.power = snap.leader.intellect = 50000
        snap.leader.physique = 50000
        q920, q921 = Quest(g.user_id, 920, now), Quest(g.user_id, 921, now)
        snap.quests.extend([q920, q921])
        await g.server.services.characters.save(snap.character, snap.leader, q920, q921)

        space_mod.enter_pet_island(s, 20001)
        await g.idle()
        g.client.send(5125, pb.CampaignReqMsg(paraInt1=2000149))
        got = await g.until(157)
        prep = pb.BattlePrepareMsg.FromString(got[-1].body)
        assert prep.heros[0].tempId == 20010 or any(h.tempId == 20010 for h in prep.heros)
        await g.fight(prep)
        await g.idle()

        assert q921.progress >= 1
        assert rules.quest_done(snap, t, q921, now)
        assert rules.goods_count(snap, 2100025) >= 1
        assert rules.quest_done(snap, t, q920, now)


async def test_farm_quest_859_accept_and_progress_without_expired_140(tmp_path: Path) -> None:
    """No nv 11 sem a 140 concluída, Q859 aceita, conta plantio (59), entrega e libera Q860."""
    async with logged_in(tmp_path, novice=35200) as g:
        s = _session(g)
        snap = s.snapshot
        assert snap is not None
        snap.character.grades = 11
        snap.character.total_gp = dict(rules.grade_steps(s.ctx.templates))[11]
        seeds = Item(g.user_id, 2160001, pos=0, count=2)
        snap.items.append(seeds)
        await g.server.services.characters.save(snap.character, seeds)

        g.client.send(5012, pb.QuestAddedMsg(questId=[859]))
        await g.until(112)
        assert rules.quest(snap, 859) is not None

        g.client.send(15044, pb.FarmOperReqMsg(friendId=0, opType=1, pos=0, bagPos=0, templateId=2160001))
        await g.until(112)
        q859 = rules.quest(snap, 859)
        assert q859 is not None and q859.progress == 1

        g.client.send(5014, pb.QuestFinishedReqMsg(templateId=859))
        got = await g.until(52)
        assert pb.QuestFinishedRspMsg.FromString(got[-1].body).templateId == 859
        assert q859.completed

        g.client.send(5012, pb.QuestAddedMsg(questId=[860]))
        await g.until(112)
        assert rules.quest(snap, 860) is not None


async def test_sky_trail_quest_932_advances_on_victory_only(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Q932 (tipo 93): aceita no nv 60, derrota no Sky Trails não conta, vitória conta, envia 112 e conclui."""
    outcome = {"won": False}

    async def fake_fight(battle: battle_mod.Battle) -> bool:
        for unit in battle.units:
            if unit.side == 2:
                unit.hp = 0 if outcome["won"] else unit.max_hp // 2
        return outcome["won"]

    monkeypatch.setattr(battle_mod, "FRAME_SECONDS", 0.001)
    monkeypatch.setattr(battle_mod.Battle, "_fight", fake_fight)

    async with logged_in(tmp_path, novice=35200) as g:
        s = _session(g)
        snap = s.snapshot
        assert snap is not None
        snap.character.grades = 60
        await g.server.services.characters.save(snap.character)

        g.client.send(5012, pb.QuestAddedMsg(questId=[932]))
        await g.until(112)
        q932 = rules.quest(snap, 932)
        assert q932 is not None and q932.progress == 0

        # Derrota não avança a Q932
        g.client.send(8755, pb.PlayerChallengeMsg(type=0, tarUserId=1, payType=0))
        prep = pb.BattlePrepareMsg.FromString((await g.until(157))[-1].body)
        await g.fight(prep)
        await g.idle()
        assert q932.progress == 0

        # Vitória avança a Q932, envia 112 e permite entrega (5014)
        outcome["won"] = True
        g.client.send(8755, pb.PlayerChallengeMsg(type=0, tarUserId=1, payType=0))
        prep = pb.BattlePrepareMsg.FromString((await g.until(157))[-1].body)
        got = await g.fight(prep) + await g.idle()
        assert any(p.code == 112 for p in got)
        assert q932.progress == 1

        g.client.send(5014, pb.QuestFinishedReqMsg(templateId=932))
        done = await g.until(52)
        assert pb.QuestFinishedRspMsg.FromString(done[-1].body).templateId == 932
        assert q932.completed
