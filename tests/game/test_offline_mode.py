"""Testes do modo offline / 1–2 jogadores (``WARTUNE_ALWAYS_OPEN_EVENTS``, ``WARTUNE_OFFLINE_SOLO``,
``WARTUNE_WORLD_BOSS_HP_PERCENT``)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from tests.game.harness import Game, logged_in
from tests.game.test_guild import _create
from tests.test_end_to_end import TEMPLATES
from wartune_server.domain.models import Item, Quest
from wartune_server.game import arena as A
from wartune_server.game import bag, fam, offline, worldboss
from wartune_server.game import battle as battle_mod
from wartune_server.game import battlefield as bf
from wartune_server.game import guildwar as gw
from wartune_server.game import pet_defend as pd
from wartune_server.game import vehicles as vh
from wartune_server.game.handlers import altar as altar_h
from wartune_server.game.handlers import quiz as quiz_h
from wartune_server.game.handlers import vehicle as vehicle_h
from wartune_server.game.handlers import worldboss as wb_h
from wartune_server.protocol.messages import wartune_pb2 as pb
from wartune_server.services.clock import FakeClock

pytestmark = pytest.mark.skipif(not TEMPLATES.exists(), reason="precisa de data/templates")
OFF_HOUR = datetime(2026, 12, 6, 3, 15, tzinfo=UTC)  # domingo 03:15 UTC: tudo fechado no horário oficial


def _snap(g: Game):  # type: ignore[no-untyped-def]
    s = g.server.online.get(g.user_id)
    assert s is not None and s.snapshot is not None
    return s, s.snapshot


async def test_world_boss_always_open_and_scaled_hp(tmp_path: Path) -> None:
    clock = FakeClock(OFF_HOUR)
    async with logged_in(tmp_path, novice=35200, clock=clock) as g:
        offline.configure(always_open_events=True, solo_mode=True, world_boss_hp_percent=15)
        s, snap = _snap(g)
        snap.character.grades = 30
        await g.server.services.characters.save(snap.character)

        g.client.send(8271)
        got = await g.idle()
        state = pb.WorldBossStateMsg.FromString(next(p.body for p in got if p.code == 4182))
        assert [(i.campaignId, i.state) for i in state.worldBossInfo] == [(5001, 0), (5003, 0)]
        gvg_open = pb.GuildMsg.FromString(next(p.body for p in got if p.code == 4451))
        assert gvg_open.param5 is True

        g.client.send(8258, pb.WorldBossMsg(param1=5001))
        entered = await g.idle()
        assert any(p.code == 125 for p in entered)
        pool = s.ctx.bosses.pools[5001]
        assert pool.fight.total_hp == 300_000  # 15% de 2.000.000
        assert worldboss.spawned(worldboss.boss(s.ctx.templates, 5001), clock.now())  # type: ignore[arg-type]
        assert s.campaign is not None and s.campaign.nodes[500104]["state"] == wb_h.GONE
        wb_h.leave_boss(s)


async def test_battleground_and_amethyst_mine_always_open_and_solo_victory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(bf.random, "choice", lambda sides: sides[-1])  # time 2
    clock = FakeClock(OFF_HOUR)
    async with logged_in(tmp_path, novice=35200, clock=clock) as g:
        offline.configure(always_open_events=True, solo_mode=True)
        s, snap = _snap(g)
        snap.character.grades = 35
        q818 = Quest(g.user_id, 818, clock.now())
        snap.quests.append(q818)
        await g.server.services.characters.save(snap.character, q818)

        # Mina aberta 24h com carrinho avançado
        assert bf.mine_open(clock.now()) and bf.mine_left(clock.now()) > 0

        # Campo de batalha 4005 aberto às 03:15 UTC e já iniciado
        g.client.send(8332, pb.WorldBossMsg(param1=4005))
        got = await g.idle()
        assert any(p.code == 125 for p in got)
        field = s.ctx.warfields.fields[4005, 3]
        assert bf.started(bf.field_row(s.ctx.templates, 4005), clock.now())  # type: ignore[arg-type]

        # Chegar a 300 pontos no modo solo encerra com vitória e avança a Q818
        field.gain(2, 270)
        field.mark(g.user_id).carry = "superior"
        g.client.send(5033, pb.CampaignReqMsg(paraInt1=4005, paraInt2=4005012, paraBool1=True))
        got = await g.idle()
        assert field.settled
        assert any(p.code == 4254 for p in got)
        assert q818.progress == 1


async def test_tank_trials_solo_entry_and_boss_victory(tmp_path: Path) -> None:
    clock = FakeClock(OFF_HOUR)
    async with logged_in(tmp_path, novice=35200, clock=clock) as g:
        offline.configure(always_open_events=True, solo_mode=True)
        s, snap = _snap(g)
        snap.character.grades = 40
        q912, q913 = Quest(g.user_id, 912, clock.now()), Quest(g.user_id, 913, clock.now())
        snap.quests.extend([q912, q913])
        await g.server.services.characters.save(snap.character, q912, q913)

        g.client.send(8608)
        got = await g.until(125)
        assert pb.RoomCreatedMsg.FromString(got[-1].body).room.campaignId == vh.CAMPAIGN
        match = s.ctx.vehicles.match_of(g.user_id)
        assert match is not None and match.solo is True
        assert q912.progress == 1

        # 30s depois o chefe Derleth nasce; derrotar encerra com vitória (Q913)
        clock.advance(31)
        await vehicle_h.tick_all(s.ctx)
        boss = match.boss()
        assert boss is not None
        tank = match.tanks[g.user_id]
        match._hit_node(tank, boss, boss.hp, clock.now())
        assert match.ended(clock.now())
        await vehicle_h.settle(s.ctx, match, clock.now())
        assert q913.progress == 1
        if s.ctx.vehicles.task is not None:
            s.ctx.vehicles.task.cancel()  # type: ignore[attr-defined]


async def test_arena_party_and_cross_queue_match_bots_solo(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(battle_mod, "FRAME_SECONDS", 0.001)
    clock = FakeClock(OFF_HOUR)
    async with logged_in(tmp_path, novice=35200, clock=clock) as g:
        offline.configure(always_open_events=True, solo_mode=True)
        s, snap = _snap(g)
        assert A.match_open(s.ctx.world.settings, clock.now()) is True
        q421 = Quest(g.user_id, 421, clock.now())
        snap.quests.append(q421)
        await g.server.services.characters.save(q421)

        g.client.send(5023, pb.RoomReqMsg(roomType=1, capacity=2))
        await g.idle()
        g.client.send(5039, pb.CampaignReqMsg(paraInt2=0, paraBool1=False))
        prep = pb.BattlePrepareMsg.FromString((await g.until(157))[-1].body)
        assert prep.battleType == 10
        assert any(h.side == 2 for h in prep.heros)
        got = await g.fight(prep) + await g.idle()
        assert q421.progress == 1
        assert bag.count_of(snap, 208001) in (10, 20)
        assert any(p.code == 25 for p in got)

        # Fila cruzada (8779) também emparelha com bot
        g.client.send(8779)
        prep2 = pb.BattlePrepareMsg.FromString((await g.until(157))[-1].body)
        assert prep2.battleType == 10
        await g.fight(prep2)
        await g.idle()


async def test_guild_war_and_altar_solo_and_duo(tmp_path: Path) -> None:
    clock = FakeClock(OFF_HOUR)
    async with logged_in(tmp_path, novice=35200, clock=clock) as g:
        offline.configure(always_open_events=True, solo_mode=True)
        await _create(g, "SoloGuild")
        s, _ = _snap(g)
        guild = s.ctx.guilds.of(g.user_id)[0]  # type: ignore[index]
        assert guild.id is not None

        # Com 1 guilda só, pareia com guilda virtual e abre a guerra fora das 20h
        assert gw.pairs([guild.id]) == {guild.id: (gw.VIRTUAL_ENEMY_ID, gw.RED, 1)}
        # Com 2 guildas, pareiam entre si diretamente
        assert gw.pairs([10, 20]) == {10: (20, gw.RED, 1), 20: (10, gw.BLUE, 1)}

        g.client.send(8471)
        got = await g.idle()
        assert any(p.code == 125 for p in got)
        war = s.ctx.guilds.wars[guild.id]
        assert war.gates_open is True and war.tower_hp == 200_000 and war.win_lead == 20
        war.ticker.cancel()

        # Altar do Demônio aceita guilda nível 1 com vida de onda reduzida (1/5)
        guild.offer = 100_000
        s.campaign = None
        g.client.send(8541, pb.ConsortiaAltarOpenReqMsg(altarType=0))
        got = await g.idle()
        assert any(p.code == 4436 for p in got)
        assert altar_h._wave_hp(s.ctx, 1) == 20_000


async def test_pet_defend_fam_quiz_and_farm_friend_quests_solo(tmp_path: Path) -> None:
    clock = FakeClock(OFF_HOUR + timedelta(minutes=30))  # 03:45 UTC
    async with logged_in(tmp_path, novice=35200, clock=clock) as g:
        offline.configure(always_open_events=True, solo_mode=True)
        s, snap = _snap(g)
        assert pd.window(s.ctx.templates, s.ctx.world.settings, clock.now()) is not None
        assert pd.max_rage(s.ctx.templates) == 20
        assert fam.invaders_up(clock.now()) is True
        quiz_state, _, _ = quiz_h.phase(s.ctx.world.settings["quiz"], OFF_HOUR - timedelta(minutes=10))  # 03:05
        assert quiz_state in (quiz_h.READ, quiz_h.ASK, quiz_h.RESULT)

        # Sem amigos: colher própria fazenda também conta Q861 (Harvest a Friends' Farm) e regar árvore conta Q22
        q860 = Quest(g.user_id, 860, clock.now())
        q861 = Quest(g.user_id, 861, clock.now())
        q22 = Quest(g.user_id, 22, clock.now())
        seeds = Item(g.user_id, 2160001, pos=0, count=2)
        snap.quests.extend([q860, q861, q22])
        snap.items.append(seeds)
        await g.server.services.characters.save(q860, q861, q22, seeds)

        g.client.send(15044, pb.FarmOperReqMsg(friendId=0, opType=1, pos=0, bagPos=0, templateId=2160001))
        await g.until(4387)
        clock.advance(59 * 60)
        g.client.send(15044, pb.FarmOperReqMsg(friendId=g.user_id, opType=4, pos=0))
        await g.until(112)
        assert q860.progress == 1 and q861.progress == 1

        g.client.send(15017, pb.BuildingReqMsg(userId=0))
        await g.until(112)
        assert q22.progress == 1
