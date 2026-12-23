"""Bootstrap de progresso inicial quando ``WARTUNE_SKIP_TUTORIAL=true``.

Sem o prólogo de Enna Pass (mapas 10001/10002 e chefe externo 8251), jogar o personagem
direto no castelo no nível 1 com 0 de ouro trava a evolução da Prefeitura (``90101 -> 90102``
exige nível 2 e 200 de ouro) e deixa o ``newbie.xml`` preso esperando a missão 50.

Quando ``skip_tutorial`` está ativo, aplicamos de forma idempotente o estado exato de quem
acabou o prólogo e destravou a barra de ferramentas (``novice_process = 50000``):
- Conclui e paga as missões do prólogo ``10, 30, 40, 45, 50`` (22.000 EXP -> nível 5, 2.000 de ouro,
  baú de nível 5 na mochila e armadura inicial equipada).
- Entrega e equipa a arma inicial do baú ``1000202`` de acordo com a classe.
- Inicializa a produção de ouro e a fila de construção ``1`` (``castle.ensure``).
- Abre a primeira missão do castelo: ``51`` ("Upgrade your Town Hall" / "Nâng cấp Phòng Thị Chính của bạn").
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime
from typing import Any

from ..domain.models import BagType, PlayerSnapshot, Quest
from ..templates.repository import GameTemplates
from . import bag, castle, rules

SKIP_TUTORIAL_PROCESS = 35200  # BaseManager: <= 35200 abre CASTLE_SCENE; newbie.xml 35200 libera a MainToolBar até o nv. 15
PROLOGUE_QUESTS = (10, 30, 40, 45, 50)
FIRST_CASTLE_QUEST = 51
STARTER_WEAPONS = (1011002, 1012002, 1013002)  # Warrior, Archer, Mage (baú 1000202)
STARTER_ARMORS = {1041002, 1042002, 1043002}
# newbie.xml: (nível do c1, início do bloco). Cada bloco só começa quando o anterior termina, então quem sobe de
# nível sem fazer o guia (EXP de GM, masmorra pulada) fica preso num bloco antigo e o cliente tranca as funções
# que testam o noviceProcess (gotoStarFrame: > 43000).
LEVEL_TUTORIALS = (
    (17, 36000), (18, 37000), (19, 38000), (20, 39000), (21, 40000), (23, 41000),
    (24, 42000), (25, 43000), (26, 44000), (35, 45000), (50, 46000),
)
AFTER_LEVEL_TUTORIALS = 47000  # 47000+ dependem de missão (c12), não de nível


def level_tutorial_floor(grades: int) -> int:
    """noviceProcess mínimo de quem pulou o tutorial: os blocos de nível já alcançado contam como feitos.

    0 abaixo do primeiro bloco (nv. 17): ali vale o ``SKIP_TUTORIAL_PROCESS``.
    """
    floor = 0
    for level, start in LEVEL_TUTORIALS:
        if grades < level:
            return floor and start
        floor = start
    return AFTER_LEVEL_TUTORIALS


def bootstrap_skip_tutorial(
    snap: PlayerSnapshot,
    templates: GameTemplates,
    now: datetime,
    world_settings: Mapping[str, Any] | None = None,
) -> list[object]:
    """Garante nível, ouro, equipamentos iniciais, fila do castelo e missão 51 ao pular o tutorial."""
    changed: list[object] = []
    c, leader = snap.character, snap.leader

    if c.novice_process < SKIP_TUTORIAL_PROCESS or (c.grades < 15 and c.novice_process > SKIP_TUTORIAL_PROCESS):
        c.novice_process = SKIP_TUTORIAL_PROCESS
        changed.append(c)
    floor = level_tutorial_floor(c.grades)
    if SKIP_TUTORIAL_PROCESS <= c.novice_process < floor:
        c.novice_process = floor
        changed.append(c)

    q50 = rules.quest(snap, 50)
    if q50 is None or not rules.ever_completed(q50):
        weapon_tid = STARTER_WEAPONS[(rules.job_type(c.job) - 1) % len(STARTER_WEAPONS)]
        if not any(i.template_id == weapon_tid for i in snap.items):
            weapon = bag.new_item(snap, templates, weapon_tid)
            if leader is not None and leader.id and bag.at(snap, BagType.HERO, leader.id, 0) is None:
                weapon.bag_type, weapon.object_id, weapon.pos = BagType.HERO, leader.id, 0
            else:
                weapon.pos = rules.free_bag_pos(snap)
            snap.items.append(weapon)
            changed.append(weapon)

        for qid in PROLOGUE_QUESTS:
            q = rules.quest(snap, qid)
            if q is not None and rules.ever_completed(q):
                continue
            if q is None:
                q = Quest(c.id or 0, qid, now)
                snap.quests.append(q)
            rules.finish_progress(snap, templates, q)
            q.completed, q.completed_at = True, now
            row, goods = rules.quest_rewards(snap, templates, qid)
            rules.pay_quest_rewards(snap, templates, row, world_settings)
            for tid, count in goods:
                if any(i.template_id == tid for i in snap.items):
                    continue
                if (
                    tid in STARTER_ARMORS
                    and leader is not None
                    and leader.id
                    and bag.at(snap, BagType.HERO, leader.id, 2) is None
                ):
                    armor = bag.new_item(snap, templates, tid, count=count)
                    armor.bag_type, armor.object_id, armor.pos = BagType.HERO, leader.id, 2
                    snap.items.append(armor)
                    changed.append(armor)
                else:
                    changed.extend(bag.add(snap, templates, tid, count, now))
            changed.append(q)

        changed.append(c)
        if leader is not None:
            changed.append(leader)
        changed.extend(snap.pawns)

        if rules.quest(snap, FIRST_CASTLE_QUEST) is None:
            accepted = rules.accept_quest(snap, templates, FIRST_CASTLE_QUEST, now, False)
            if accepted is not None:
                changed.extend(accepted[1])

    changed.extend(castle.ensure(snap, templates, now))
    changed.extend(rules.update_novice_quests(snap.quests, templates, c.novice_process))
    changed.extend(rules.update_building_quests(snap, templates))
    return list(dict.fromkeys(changed))
