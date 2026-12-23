from __future__ import annotations

import pytest

from wartune_server.game.tutorial_skip import SKIP_TUTORIAL_PROCESS, level_tutorial_floor


@pytest.mark.parametrize(
    ("grades", "floor"),
    [
        (5, 0),  # antes do primeiro bloco por nível: fica o SKIP_TUTORIAL_PROCESS
        (16, 0),
        (17, 37000),  # bloco 36000 (nv. 17) conta como feito
        (21, 41000),
        (22, 41000),  # 41000 só começa no nv. 23
        (25, 44000),  # passou do 43000: Chiêm Tinh (gotoStarFrame > 43000) liberado
        (26, 45000),
        (49, 46000),
        (50, 47000),
        (160, 47000),
    ],
)
def test_level_tutorial_floor(grades: int, floor: int) -> None:
    assert level_tutorial_floor(grades) == floor
    assert floor == 0 or floor > SKIP_TUTORIAL_PROCESS
