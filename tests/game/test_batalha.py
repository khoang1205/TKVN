"""Fórmulas da batalha contra os números da captura oficial (tutorial_en) e o ciclo dos buffers."""

from __future__ import annotations

import asyncio
import functools
import random
import time
from pathlib import Path
from typing import Any

import pytest
from google.protobuf.message import Message

from wartune_server.game import battle as bt
from wartune_server.game.builders.login import HeroStats
from wartune_server.protocol.messages import wartune_pb2 as pb
from wartune_server.services.clock import FakeClock
from wartune_server.templates.repository import GameTemplates

TEMPLATES = Path("data/templates/tempinfos.xml")


@pytest.mark.parametrize(
    ("patk", "pdef", "matk", "mdef", "fh", "parry", "live", "conat", "fc"),
    [  # (visto) tutorial_en, 150: #3, #305, #374, #638, #3204, #3226
        (4, 5, 20, 9, 10, 10, 200, 100, 199),
        (4, 13, 44, 23, 10, 10, 260, 120, 278),
        (4, 13, 76, 25, 10, 10, 260, 120, 313),
        (4, 36, 112, 73, 10, 10, 350, 152, 472),
        (4, 52, 159, 121, 19, 10, 500, 192, 664),
        (4, 52, 200, 134, 10, 10, 500, 192, 712),
    ],
)
def test_poder_de_combate_bate_com_o_150(
    patk: int, pdef: int, matk: int, mdef: int, fh: int, parry: int, live: int, conat: int, fc: int
) -> None:
    total = {"PhyAttack": patk, "PhyDefence": pdef, "MagicAttack": matk, "MagicDefence": mdef, "ForceHit": fh}
    total |= {"Parry": parry, "Live": live, "ConatArmy": conat}
    assert HeroStats({}, total).fighting_capacity == fc


@pytest.mark.parametrize(
    ("attack", "defence", "p1", "p2", "expected", "seen"),
    [  # golpe antes do sorteio; ``seen`` = o 153 da captura
        (20, 0, 102, 15, 25, (25,)),  # maga nível 1, Lightning Bolt (#189)
        (20, 0, 100, 0, 10, (10, 9)),  # golpe básico 30000 (#152, #191)
        (155, 49, 100, 0, 53, (53, 48)),  # maga nível 8 contra o 10102 (MDef 49) (#1676, #1937)
        (64, 66, 100, 0, 6, (5, 6)),  # Lancer contra o 10102 (Def 66): o piso de 10% (#1673, #1679)
        (84, 44, 150, 0, 30, (28, 30, 29)),  # 10102 skill 11 (150%) na maga (PDef 44) (#1670, #1671, #1698)
        (0, 0, 0, -50, -50, (-53, -51)),  # cura 40183 da Dinah (#555, #563)
    ],
)
def test_dano_bate_com_o_153(attack: int, defence: int, p1: int, p2: int, expected: int, seen: tuple[int, ...]) -> None:
    value = bt.damage(attack, defence, p1, p2)
    assert int(value) == expected
    assert all(abs(s - value) <= abs(value) * bt.FORMULA["spread"] + 1 for s in seen)


@functools.cache
def _templates() -> GameTemplates:
    return GameTemplates.parse(TEMPLATES.read_bytes())


def _battle(**extra: Any) -> tuple[bt.Battle, list[tuple[int, Message]]]:
    sent: list[tuple[int, Message]] = []
    spec: dict[str, Any] = {
        "battleType": 6,
        "mapTempId": 1021,
        "attackModel": 2,
        "soldiers": [{"livingId": 5, "tempId": 2011, "type": 1, "side": 2, "pos": 2, "initHp": 400, "hp": 400}],
        "heroes": [{"livingId": 4, "tempId": 1011, "side": 2, "pos": 5, "maxHp": 750, "hp": 750}],
        "player": {"livingId": 3, "pos": 4},
    } | extra
    msg = pb.HeroMsg(livingId=3, userId=1, tempId=3, side=1, pos=4, maxHp=410, hp=410, sp=0)
    msg.skillId.extend([30711, 30811, 30111])
    stats = {"PhyAttack": 4, "PhyDefence": 40, "MagicAttack": 124, "MagicDefence": 91, "ForceHit": 10, "Parry": 10}
    player = bt.PlayerHero(msg, stats, 30000)

    async def end(*_: Any) -> None: ...

    b = bt.Battle(spec, player, _templates(), FakeClock(), lambda c, m: sent.append((c, m)), end, rng=random.Random(1))
    return b, sent


def _unit(b: bt.Battle, living_id: int) -> bt.Unit:
    return next(u for u in b.units if u.living_id == living_id)


needs_templates = pytest.mark.skipif(not TEMPLATES.exists(), reason="precisa de data/templates")


@needs_templates
def test_passiva_vira_buffer_no_157_e_da_furia_por_golpe() -> None:
    b, sent = _battle()
    hero = next(h for h in b.prepare_msg().heros if h.livingId == 3)
    buf = hero.buffers[0]  # (visto) #1466
    got = (buf.bufferId, buf.templateId, buf.curTurn, buf.seeType, buf.exeWay, buf.pressedNum)
    assert got == (1, 30111, -1, 1, 0, 1)
    assert 30111 not in [c.templatedId for c in b.prepare_msg().coolDown]
    assert not b._affordable(30111)

    b._act(_unit(b, 3), 30000)  # golpe básico: Cost 2 + 1 de fúria pelo dano (visto #1334: sp 3)
    msg = sent[-1][1]
    assert isinstance(msg, pb.AttackOrderMsg)
    assert (msg.sp, msg.spAdded) == (3, 2)
    rage = next(x for x in msg.buffers if x.templateId == 30111)
    assert (rage.curTurn, rage.exeWay, rage.maxTurn) == (-2, 3, -1)
    assert [(d.damageType, d.damageValue, d.leftValue) for d in rage.damage] == [(9, 1, 3)]


@needs_templates
def test_sangramento_do_chomp_segue_a_captura() -> None:
    """60023 (Chomp do Wulfgar): entra com 2 turnos, sangra 25 em cada ação da maga e sai (visto #1484-#1493)."""
    b, sent = _battle()
    hero, wolf = _unit(b, 3), _unit(b, 4)
    b._act(wolf, 60023)
    bleed = next(x for x in sent[-1][1].buffers if x.templateId == 60023)  # type: ignore[attr-defined]
    assert (bleed.sourceId, bleed.targetId, bleed.curTurn, bleed.maxTurn, bleed.seeType) == (4, 3, 2, 2, 0)

    before = hero.hp
    b._act(hero, 30000)
    bleed = next(x for x in sent[-1][1].buffers if x.templateId == 60023)  # type: ignore[attr-defined]
    assert (bleed.curTurn, bleed.seeType, bleed.exeWay) == (1, 1, 1)
    assert [(d.damageType, d.damageValue, d.leftValue) for d in bleed.damage] == [(6, 25, before - 25)]

    b._act(hero, 30000)
    bleed = next(x for x in sent[-1][1].buffers if x.templateId == 60023)  # type: ignore[attr-defined]
    assert (bleed.curTurn, bleed.seeType) == (0, 2)
    assert not any(x.row["Id"] == "60023" for x in b.buffs)


@needs_templates
def test_atordoamento_tira_a_vez_e_respeita_o_reject_type() -> None:
    b, _ = _battle()
    hero, wolf, worg = _unit(b, 3), _unit(b, 4), _unit(b, 5)
    assert b._apply(hero, wolf, 41) is None  # Wulfgar: RejectType 19,100,38,39 (imune a atordoamento)
    stun = b._apply(hero, worg, 41)  # "Stunned - Movement inhibited", 1 turno
    assert stun is not None and b._has(worg, bt.NO_ACTION)
    b._turn_buffs(worg)  # a vez perdida conta o turno
    assert not b._has(worg, bt.NO_ACTION) and stun.see == 2


@needs_templates
async def test_sem_ordem_o_heroi_da_o_golpe_basico_na_vez_dele() -> None:
    """(visto) tutorial_en #152, #271, #274: sem 10008 o herói golpeia com o 30000 na vez dele; a ordem que
    chega antes vale, e a que não dá mais (fúria) vira golpe básico (#279 -> #281)."""
    b, _ = _battle()
    b._t0 = time.monotonic()
    assert await b._player_skill(b.frame + 2) == 30000

    hero = _unit(b, 3)
    hero.sp = 100
    b.order(3, 30711)
    assert await b._player_skill(b.frame + 2) == 30711

    b.order(3, 30811)
    hero.sp = 0  # gastou a fúria antes da vez
    assert await b._player_skill(b.frame + 2) == 30000


@needs_templates
def test_so_a_luta_roteirizada_segura_o_lado_do_jogador_em_1_de_vida() -> None:
    """Tutorial (``undying``): nenhuma unidade do jogador a 0 (#144-#540); fora dele morre (#1466, #1657)."""
    b, _ = _battle()
    hero = _unit(b, 3)
    assert b._floor_hp(hero, 9999) == 9999
    b, _ = _battle(undying=True)
    hero = _unit(b, 3)
    assert b._floor_hp(hero, 9999) == hero.hp - 1


@needs_templates
def test_tropas_mortas_saem_e_a_reserva_repoe() -> None:
    """tutorial_en #1466: 162 Lancers (Live 323) com 238 de vida no fim -> 88 mortos; a reserva 738 -> 650."""
    from types import SimpleNamespace

    from wartune_server.domain.models import Pawn
    from wartune_server.game import outer_city as oc

    pawn = Pawn(1, 10101, castle_count=738, army_count=162)
    snap: Any = SimpleNamespace(pawns=[pawn], buildings=[])  # lose_troops só lê as tropas e as tecnologias
    templates = _templates()
    assert oc.lose_troops(snap, templates, (523, 523)) is None  # sem dano, sem perda
    hit = oc.lose_troops(snap, templates, (238, 523))
    assert hit == (pawn, 88) and pawn.army_count == 74
    oc.refill(*hit)
    assert (pawn.army_count, pawn.castle_count) == (162, 650)
    pawn.castle_count = 50  # reserva curta: o exército fica menor
    hit = oc.lose_troops(snap, templates, (0, 523))
    assert hit == (pawn, 162)
    oc.refill(*hit)
    assert (pawn.army_count, pawn.castle_count) == (50, 0)


def _pet_battle(awake: int) -> tuple[bt.Battle, list[tuple[int, Message]], list[int]]:
    """Herói 3 com o Pan (104101) em batalha, como peri_uyanis #50."""
    sent: list[tuple[int, Message]] = []
    saved: list[int] = []
    spec: dict[str, Any] = {
        "battleType": 6,
        "mapTempId": 1021,
        "attackModel": 2,
        "soldiers": [{"livingId": 5, "tempId": 2011, "type": 1, "side": 2, "pos": 2, "initHp": 9000, "hp": 9000}],
        "heroes": [{"livingId": 4, "tempId": 1011, "side": 2, "pos": 5, "maxHp": 9000, "hp": 9000}],
        "player": {"livingId": 3, "pos": 4},
    }
    msg = pb.HeroMsg(livingId=3, userId=1, tempId=3, side=1, pos=4, maxHp=410, hp=410, sp=0, awake=awake)
    msg.skillId.extend([30711, 30811])
    msg.changeSkillId.extend([735101, 731001, 733101])
    change = [735101, 731001, 733101, 731201]
    pet = {"tempId": 104101, "side": 1, "pos": 0, "maxHp": 7173, "initHp": 7173, "hp": 7173, "userId": 1}
    pet |= {"skillId": [728101, 729101, 730101, *change], "follow": [729101, 730101], "change": change}
    stats = {"PhyAttack": 4, "PhyDefence": 40, "MagicAttack": 124, "MagicDefence": 91, "ForceHit": 10, "Parry": 10}
    player = bt.PlayerHero(msg, stats, 30000, pet=pet, on_awake=saved.append)

    async def end(*_: Any) -> None: ...

    b = bt.Battle(spec, player, _templates(), FakeClock(), lambda c, m: sent.append((c, m)), end, rng=random.Random(1))
    return b, sent, saved


def _awakes(sent: list[tuple[int, Message]]) -> list[int]:
    return [m.awake[0].awake for c, m in sent if c == bt.S_AWAKE]  # type: ignore[attr-defined]


@needs_templates
def test_mascote_entra_na_luta_e_o_despertar_sobe_250() -> None:
    b, sent, saved = _pet_battle(0)
    prep = b.prepare_msg()
    hero = next(h for h in prep.heros if h.livingId == 3)
    assert (hero.livingId2, [p.livingId for p in prep.pets], prep.pets[0].livingId2) == (6, [6], 3)
    assert _unit(b, 6).skills == [729101, 730101]  # as passivas e as do modo mascote não entram na rotação
    b._act(_unit(b, 3), 30000)
    b._act(_unit(b, 4), _unit(b, 4).default_skill)
    b._act(_unit(b, 5), _unit(b, 5).default_skill)
    assert _awakes(sent) == [250, 500]  # golpe levado: um 4600 só até a próxima ação do herói
    assert saved == [250, 500]
    attack = next(m for c, m in sent if c == bt.S_ATTACK)
    assert attack.awake == 0  # type: ignore[attr-defined]  (o 153 leva o valor de antes)


@needs_templates
def test_transforma_com_3000_gasta_150_e_desfaz_no_zero() -> None:
    b, sent, _ = _pet_battle(3000)
    hero = _unit(b, 3)
    b.order(3, bt.UNMORPH)
    assert sent[-1][1].result == 1  # type: ignore[attr-defined]  (não está transformado)
    b.order(3, bt.MORPH)
    assert sent[-1][1].result == 0  # type: ignore[attr-defined]
    b._act(hero, bt.MORPH)
    assert b.morphed and hero.skills == [735101, 731001, 733101]
    assert any(x.row["Id"] == "731201" and x.active for x in b.buffs)
    b._act(_unit(b, 4), _unit(b, 4).default_skill)  # transformado, golpe levado não dá
    b._act(hero, 731001)
    assert _awakes(sent) == [2850, 2700]  # (visto peri_uyanis #59, #69)
    b.awake = 0
    assert asyncio.run(b._player_skill(0)) == bt.UNMORPH
    b._act(hero, bt.UNMORPH)
    assert not b.morphed and hero.skills == [30711, 30811]
    assert not any(x.row["Id"] == "731201" and x.active for x in b.buffs)


def _archer_battle(
    skills: list[int],
    *,
    soldiers: list[dict[str, Any]] | None = None,
    heroes: list[dict[str, Any]] | None = None,
    patk: int = 400,
    force_hit: int = 100,
    seed: int = 1,
) -> tuple[bt.Battle, list[tuple[int, Message]]]:
    sent: list[tuple[int, Message]] = []
    spec: dict[str, Any] = {
        "battleType": 6,
        "mapTempId": 1021,
        "attackModel": 2,
        "soldiers": soldiers
        if soldiers is not None
        else [
            {"livingId": 5, "tempId": 2011, "type": 1, "side": 2, "pos": 1, "initHp": 2000, "hp": 2000},
            {"livingId": 6, "tempId": 2011, "type": 1, "side": 2, "pos": 3, "initHp": 2000, "hp": 2000},
        ],
        "heroes": heroes if heroes is not None else [],
        "player": {"livingId": 3, "pos": 4},
    }
    msg = pb.HeroMsg(livingId=3, userId=1, tempId=2, side=1, pos=4, maxHp=1000, hp=1000, sp=100)
    msg.skillId.extend(skills)
    stats = {"PhyAttack": patk, "PhyDefence": 50, "MagicAttack": 4, "MagicDefence": 50, "ForceHit": force_hit, "Parry": 10}
    player = bt.PlayerHero(msg, stats, 20000)

    async def end(*_: Any) -> None: ...

    b = bt.Battle(spec, player, _templates(), FakeClock(), lambda c, m: sent.append((c, m)), end, rng=random.Random(seed))
    b.formula |= {"spread": 0.0, "block_base": 1.0}
    return b, sent


@needs_templates
def test_archer_multishot_fires_two_arrows_and_crits() -> None:
    """Skill 2 do Arqueiro (Multi-shot 20811 / QTE 20812): dispara 2 flechas com crítico garantido (+100%)."""
    # 2 inimigos -> 1 flecha em cada, ambas críticas, cada uma com 45% + 25 completo
    b, sent = _archer_battle([20711, 20811])
    b._act(_unit(b, 3), 20811)
    atk = sent[-1][1]
    assert isinstance(atk, pb.AttackOrderMsg)
    assert len(atk.damages) == 2
    assert [(d.livingId, d.order, d.extraData) for d in atk.damages] == [(5, 0, 1), (6, 0, 1)]
    assert all(d.damageValue > 100 for d in atk.damages)

    # 1 inimigo vivo -> 2 flechas sequenciais no mesmo alvo (order 0 e order 1 para ShootActionSkill.createCopyFrameData)
    b1, sent1 = _archer_battle([20711, 20811], soldiers=[{"livingId": 5, "tempId": 2011, "type": 1, "side": 2, "pos": 1, "initHp": 2000, "hp": 2000}])
    b1._act(_unit(b1, 3), 20811)
    atk1 = sent1[-1][1]
    assert isinstance(atk1, pb.AttackOrderMsg)
    assert [(d.livingId, d.order, d.extraData) for d in atk1.damages] == [(5, 0, 1), (5, 1, 1)]

    # Variante QTE (20812 Multi-shot - C) herda crítico +100% e dispara 2 flechas
    b1._act(_unit(b1, 3), 20812)
    atk_qte = sent1[-1][1]
    assert isinstance(atk_qte, pb.AttackOrderMsg)
    assert [(d.livingId, d.order, d.extraData) for d in atk_qte.damages] == [(5, 0, 1), (5, 1, 1)]
    assert atk_qte.damages[0].damageValue > atk1.damages[0].damageValue


@needs_templates
def test_archer_growth_and_armor_defence_formula() -> None:
    """Arqueiro ganha +3 Força por nível (não Armadura) e 1 Armadura (Agility) soma +4 PDEF e +4 MDEF."""
    from wartune_server.domain.models import Hero
    from wartune_server.game import rules

    assert rules.GROWTH[2]["power"] == 3 and rules.GROWTH[2]["agility"] == 1
    tpl = _templates().hero(2)
    archer = Hero(1, 2, "Arqueiro", grades=10, power=32, agility=10, intellect=1, captain=190, physique=14)
    base = HeroStats.of(archer, tpl)
    assert base.total["PhyAttack"] == 4 * 32
    assert base.total["PhyDefence"] == 32 + 4 * 10
    assert base.total["MagicDefence"] == 1 + 4 * 10

    with_armor = HeroStats.of(archer, tpl, bonuses=[{"Agility": "25"}])
    assert with_armor.total["PhyDefence"] - base.total["PhyDefence"] == 100
    assert with_armor.total["MagicDefence"] - base.total["MagicDefence"] == 100


@needs_templates
def test_archer_acumen_lifesteal_poison_armor_piercer_and_death_star() -> None:
    """Passiva Acumen (20111), Bloodthirsty Strike (20311), Poison Arrow (21311), Armor Piercer (21511), Death Star (21111)."""
    # Acumen (+3 fúria por crítico) dispara 2x no Multi-shot (+6 fúria além do custo -10)
    b, sent = _archer_battle([20111, 20811, 20311, 21311, 21511, 21111, 20611])
    hero = _unit(b, 3)
    b._act(hero, 20811)
    assert hero.sp == 100 - 10 + 6  # 2 críticos x 3 fúria

    # Bloodthirsty Strike (20311): cura 50% do dano causado
    hero.hp = 500
    b._act(hero, 20311)
    assert hero.hp > 500

    # Poison Arrow (21311): aplica DoT baseado no PATK (tipo 35) que dá dano no turno do inimigo
    foe = _unit(b, 5)
    b._act(hero, 21311)
    hp_before = foe.hp
    b._turn_buffs(foe)
    assert foe.hp < hp_before

    # Armor Piercer (21511): mira a fileira de trás (pos 3 -> livingId 6) e empilha -100 PDEF
    rear = _unit(b, 6)
    pdef_before = b._stat(rear, "PhyDefence")
    b._act(hero, 21511)
    b._act(hero, 21511)
    assert b._stat(rear, "PhyDefence") == pdef_before - 200
    pierce = next(x for x in b.buffs if x.target == 6 and x.row["Id"] == "21511")
    assert pierce.pressed == 2

    # Scatter Shot (20611): 0 dano de HP e dissipa buff positivo do inimigo
    b._apply(rear, rear, 11411)  # buff positivo (AttackData 1)
    hp_rear = rear.hp
    b._act(hero, 20611)
    assert rear.hp == hp_rear
    assert not any(x.target == 6 and x.row["Id"] == "11411" and x.active for x in b.buffs)

    # Delphic Death Star (21111, AO 16): acerta 2 a 4 inimigos
    b.formula["target_random"] = 1.0
    b._act(hero, 21111)
    death_atk = sent[-1][1]
    assert isinstance(death_atk, pb.AttackOrderMsg)
    assert len({d.livingId for d in death_atk.damages}) == 2


@needs_templates
def test_mage_heals_ally_buffs_and_warrior_self_buffs() -> None:
    """Restoration/Blessed Light curam aliados; Apollo's Shield/Suntoria/Purification não batem em inimigos; 11111 dá fúria ao próprio."""
    sent: list[tuple[int, Message]] = []
    spec: dict[str, Any] = {
        "battleType": 6,
        "mapTempId": 1021,
        "attackModel": 2,
        "soldiers": [
            {"livingId": 1, "tempId": 10101, "type": 1, "side": 1, "pos": 1, "initHp": 500, "hp": 200},
            {"livingId": 5, "tempId": 2011, "type": 1, "side": 2, "pos": 1, "initHp": 1000, "hp": 1000},
        ],
        "heroes": [],
        "player": {"livingId": 3, "pos": 6},
    }
    msg = pb.HeroMsg(livingId=3, userId=1, tempId=3, side=1, pos=6, maxHp=800, hp=600, sp=100)
    msg.skillId.extend([30411, 31211, 31311, 31411, 30611, 11411, 10411, 11111])
    stats = {"PhyAttack": 200, "PhyDefence": 100, "MagicAttack": 300, "MagicDefence": 100, "ForceHit": 10, "Parry": 10}
    player = bt.PlayerHero(msg, stats, 30000)

    async def end(*_: Any) -> None: ...

    b = bt.Battle(spec, player, _templates(), FakeClock(), lambda c, m: sent.append((c, m)), end, rng=random.Random(1))
    b.formula |= {"spread": 0.0}
    hero, ally, foe = _unit(b, 3), _unit(b, 1), _unit(b, 5)
    # Passivas com SkillPropertyTempInfos + BufferIds (10411 Divine Blessing, 30411 Healing Empowerment) somam stats
    assert hero.stats["PhyDefence"] == 110 and hero.stats["MagicDefence"] == 110 and hero.max_hp == 880

    # Restoration (31211): cura o aliado com menor % de HP (ally: 200/500 = 40%) sem tocar no inimigo
    b._act(hero, 31211)
    assert ally.hp > 200 and foe.hp == 1000

    # Blessed Light (31411): cura todos os aliados (ally e hero)
    hero.hp = 500
    ally_hp = ally.hp
    b._act(hero, 31411)
    assert hero.hp > 500 and ally.hp > ally_hp and foe.hp == 1000

    # Apollo's Shield (11411) e Suntoria (31311): aplicam nos aliados, 0 dano no inimigo
    b._act(hero, 11411)
    assert foe.hp == 1000
    assert any(x.target == 1 and x.row["Id"] == "11411" and x.active for x in b.buffs)
    assert not any(x.target == 5 and x.row["Id"] == "11411" for x in b.buffs)

    # Enhanced Delphic Destroyer (11111): se disparar o +30 de fúria (11301), vai para o próprio herói, não para o inimigo
    b.rng.random = lambda: 0.0  # type: ignore[method-assign]
    hero.sp = 100
    foe_sp = foe.sp
    b._act(hero, 11111)
    assert hero.sp == 30 and foe.sp == foe_sp


@needs_templates
async def test_sem_10007_a_luta_comeca_no_prazo(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(bt, "LOAD_TIMEOUT", 0.1)
    b, sent = _battle()
    b.start()
    await asyncio.sleep(0.4)
    b.cancel()
    assert bt.S_START in [code for code, _ in sent]


@needs_templates
async def test_erro_na_simulacao_encerra_a_luta_como_derrota(monkeypatch: pytest.MonkeyPatch) -> None:
    b, sent = _battle()
    results: list[bool] = []

    async def boom() -> bool:
        raise RuntimeError("boom")

    async def end(_: bt.Battle, won: bool) -> None:
        results.append(won)

    monkeypatch.setattr(b, "_fight", boom)
    monkeypatch.setattr(b, "_on_end", end)
    b.load_over()
    b.start()
    assert b._task is not None
    await b._task
    assert results == [False]
    assert sent[-1][0] == bt.S_OVER
