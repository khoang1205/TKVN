"""Tela preta: luta nova antes de o cliente voltar ao mapa, e masmorra retomada depois de fechar o jogo."""

from __future__ import annotations

from pathlib import Path

from wartune_server.game.handlers import campaign as hc
from wartune_server.game.campaign import FIGHTING, NORMAL, CampaignMap
from wartune_server.protocol.messages import wartune_pb2 as pb


from .test_heroi_exercito import codes
from .test_masmorra_1001 import enter, logged_in


async def test_luta_espera_o_cliente_voltar_ao_mapa(tmp_path: Path, monkeypatch) -> None:
    async with logged_in(tmp_path, novice=25500) as g:
        await enter(g)
        s = g.server.online.get(g.user_id)
        camp = next(int(k) for k in s.campaign.nodes if s.campaign.battle(int(k)))
        g.client.send(5035, pb.LoginStateMsg(state=hc.IN_BATTLE))
        await g.idle()
        s.battle_ended_at = hc.time.monotonic()
        hc._start_battle(s, camp)
        assert s.battle is None and s.pending_battle is not None
        g.client.send(5035, pb.LoginStateMsg(state=hc.BACK_TO_MAP))
        assert 157 in codes(await g.idle())
        assert s.battle is not None


def test_suspender_masmorra_devolve_o_no_ao_estado_atacavel() -> None:
    c = CampaignMap(1, {5: {"state": FIGHTING}}, (0, 0), dungeon=True, fighting=5)
    c.suspend()
    assert c.fighting == 0 and c.nodes[5]["state"] == NORMAL


async def test_login_depois_da_queda_volta_para_a_masmorra(tmp_path: Path) -> None:
    async with logged_in(tmp_path, novice=25500) as g:
        await enter(g)
        s = g.server.online.get(g.user_id)
        original = s.campaign
        s.ctx.suspended[g.user_id] = original.suspend()
        s.campaign = None
        hc.resume_dungeon(s)
        assert s.campaign is original
        assert codes(await g.idle()) == [125, 140, 21, 127, 130]
