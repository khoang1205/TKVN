"""Configurações opcionais de modo offline / 1–2 jogadores (``WARTUNE_*``).

Mantém o padrão oficial quando desligado (todos os testes e capturas permanecem intactos).
Quando ligado via ``.env``, libera horários fixos de eventos, emparelhamento solo/duo e
escala de vida do Chefe do Mundo para servidores locais.
"""

from __future__ import annotations

_always_open_events: bool = False
_solo_mode: bool = False
_world_boss_hp_percent: int = 100

WORLD_BOSS_HP_FLOOR = 50_000  # mantém a missão 762 (50.000 de dano no chefe) sempre alcançável


def configure(
    *,
    always_open_events: bool = False,
    solo_mode: bool = False,
    world_boss_hp_percent: int = 100,
) -> None:
    global _always_open_events, _solo_mode, _world_boss_hp_percent
    _always_open_events = bool(always_open_events)
    _solo_mode = bool(solo_mode)
    _world_boss_hp_percent = max(1, min(1000, int(world_boss_hp_percent)))


def reset() -> None:
    configure()


def always_open_events() -> bool:
    return _always_open_events


def solo_mode() -> bool:
    return _solo_mode


def world_boss_hp_percent() -> int:
    return _world_boss_hp_percent


def scale_world_boss_hp(hp: int, *, floor: int = WORLD_BOSS_HP_FLOOR) -> int:
    """Escala a vida do chefe do mundo em ``world_boss_hp_percent``% (100 = oficial)."""
    if _world_boss_hp_percent == 100:
        return hp
    scaled = hp * _world_boss_hp_percent // 100
    if _world_boss_hp_percent < 100:
        return max(min(hp, floor), scaled)
    return max(1, scaled)
