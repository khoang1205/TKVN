"""Limite diário configurável das masmorras (``WARTUNE_DUNGEON_DAILY_LIMIT``, ex.: 100)."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest

from tests.game.harness import logged_in
from tests.game.test_shop import me
from tests.test_end_to_end import TEMPLATES
from wartune_server.domain import gameday
from wartune_server.domain.models import Item
from wartune_server.game import maze, rules, torres
from wartune_server.game.handlers import minijogo as mj
from wartune_server.game.handlers import singlepass as sp
from wartune_server.game.handlers.login import player_info
from wartune_server.protocol.messages import wartune_pb2 as pb
from wartune_server.services.clock import FakeClock

pytestmark = pytest.mark.skipif(not TEMPLATES.exists(), reason="precisa de data/templates")
CRUSADE = 2032101
STAMINA_POTION = 2030502  # Stamina Potion (+50 stamina)


async def test_multi_dungeon_limit_100_and_midday_bump(tmp_path: Path) -> None:
    clock = FakeClock(datetime(2026, 6, 1, 12, tzinfo=UTC))
    async with logged_in(tmp_path, novice=19000, clock=clock) as g:
        s = g.server.online.get(g.user_id)
        assert s is not None
        snap = me(g)
        assert rules.copies_base(s.ctx.templates) == 1
        assert (player_info(s, snap).campaignCount, player_info(s, snap).campaignMaxcount) == (1, 1)

        # Simula quem já gastou a entrada única de hoje antes de o limite subir para 100
        snap.character.multi_copy_day = gameday.today(clock.now())
        snap.character.multi_copy_count = 0
        snap.character.multi_copy_max = 1

        rules.set_dungeon_daily_limit(100)
        assert rules.copies_base(s.ctx.templates) == 100
        info = player_info(s, snap)
        assert (info.campaignCount, info.campaignMaxcount) == (99, 100)
        assert info.trialMaxCount == 100

        # The Empire Crusade continua somando +1 sobre o limite novo
        item = Item(g.user_id, CRUSADE, pos=0, count=1)
        snap.items.append(item)
        await g.server.services.characters.save(item)
        g.client.send(5006, pb.ItemUseMsg(pos=0, count=1, bagType=1))
        got = await g.until(3)
        copies = pb.MultiCampaignEnterCountMsg.FromString(next(p.body for p in got if p.code == 4240))
        assert (copies.campaignCount, copies.campaignMaxcount) == (100, 101)
        assert (player_info(s, snap).campaignCount, player_info(s, snap).campaignMaxcount) == (100, 101)

        # No dia seguinte volta para 100/100
        clock.advance(24 * 3600)
        next_day = player_info(s, snap)
        assert (next_day.campaignCount, next_day.campaignMaxcount) == (100, 100)


async def test_maze_catacombs_and_necropolis_allow_100_entries(tmp_path: Path) -> None:
    clock = FakeClock(datetime(2026, 6, 1, 12, tzinfo=UTC))
    async with logged_in(tmp_path, novice=19000, clock=clock) as g:
        s = g.server.online.get(g.user_id)
        assert s is not None
        rules.set_dungeon_daily_limit(100)

        for kind in (maze.CATACOMBS, maze.NECROPOLIS):
            cfg = maze.settings(s.ctx.world.settings, kind)
            assert cfg["free_enter"] == 100
            assert cfg["max_enter"] == 100

        g.client.send(8297, pb.TowerInfoReqMsg(index=0))
        info = pb.TowerInfoMsg.FromString((await g.until(4205))[-1].body)
        assert (info.freeEnterCount, info.maxEnterCount, info.enterCount) == (100, 100, 0)

        # 1ª entrada -> sai -> reseta -> 2ª entrada no mesmo dia deve ser aceita
        g.client.send(8296, pb.EnterTowerInfoMsg(campaignId=maze.CAMPAIGN, chooseIndex=1))
        await g.until(4205)
        await g.idle()
        g.client.send(5025, pb.RoomExitMsg())
        await g.until(22)
        g.client.send(8299, pb.TowerInfoReqMsg(index=0))
        await g.until(4205)

        g.client.send(8296, pb.EnterTowerInfoMsg(campaignId=maze.CAMPAIGN, chooseIndex=1))
        got = await g.until(4205)
        infos = [pb.TowerInfoMsg.FromString(p.body) for p in got if p.code == 4205]
        assert infos[-1].enterCount == 2
        assert infos[-1].maxEnterCount == 100


async def test_torres_spire_and_king_tower_100_entries(tmp_path: Path) -> None:
    clock = FakeClock(datetime(2026, 6, 1, 12, tzinfo=UTC))
    async with logged_in(tmp_path, novice=19000, clock=clock) as g:
        snap = me(g)
        now = clock.now()
        rules.set_dungeon_daily_limit(100)
        assert torres.max_per_day() == 100

        spire_row = {"SonTypes": str(torres.SPIRE)}
        for i in range(100):
            ok, rows = torres.enter(snap, spire_row, now)
            assert ok and rows, f"falhou na entrada {i + 1} da Spire"
        assert torres.used(snap, torres.SPIRE, now) == 100
        assert torres.enter(snap, spire_row, now) == (False, [])

        king_row = {"SonTypes": str(torres.KING), "DifficultyGrade": "1"}
        for i in range(99):
            ok, _ = torres.enter(snap, king_row, now)
            assert ok, f"falhou na entrada {i + 1} da King Tower"
            # Enquanto ainda sobra entrada, o cliente recebe 0 para não travar no maxKingCount=1
            assert torres.king_msg(snap, now).enterCount == 0

        ok, _ = torres.enter(snap, king_row, now)
        assert ok
        assert torres.used(snap, torres.KING, now) == 100
        assert torres.king_msg(snap, now).enterCount == 1
        assert torres.enter(snap, king_row, now) == (False, [])


async def test_sky_trails_limit_100_and_stamina_potion_uncapped(tmp_path: Path) -> None:
    clock = FakeClock(datetime(2026, 6, 1, 12, tzinfo=UTC))
    async with logged_in(tmp_path, novice=19000, clock=clock) as g:
        s = g.server.online.get(g.user_id)
        assert s is not None
        snap = me(g)
        rules.set_dungeon_daily_limit(100)

        assert sp._limits(s.ctx.templates) == (10, 100)
        # Simula 15 lutas feitas hoje: cliente recebe 0 (< 10) e não pede o item 3140001
        d = sp._data(s)
        d["count"] = 15
        await g.server.services.characters.save(mj.store(snap, sp.KEY, d, clock.now()))
        assert sp._msg(s, d).count == 0
        d["count"] = 95
        assert sp._msg(s, d).count == 5
        d["count"] = 100
        assert sp._msg(s, d).count == 10

        # Poção de estamina sem trava de 300/dia mesmo com exp_rate=1
        snap.character.weary = 0
        snap.character.weary_potions = 300
        pot = Item(g.user_id, STAMINA_POTION, pos=0, count=2)
        snap.items.append(pot)
        await g.server.services.characters.save(snap.character, pot)
        g.client.send(5006, pb.ItemUseMsg(pos=0, count=1, bagType=1))
        await g.until(3)
        assert snap.character.weary > 0
