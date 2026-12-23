"""Sửa quái, boss và vật phẩm rơi trong campaign_contents khớp với điều kiện nhiệm vụ (loại 25, 26, 27, 28).

Các chiến dịch sinh tự động (0099/0101) bị lệch ID quái/boss so với QuestCondictionInfos và thiếu drop
vật phẩm nhiệm vụ (SonType 210, chỉ rơi khi người chơi đang mở nhiệm vụ qua ``rules.quest_goods_wanted``).

Revision ID: 0152
Revises: 0151
Create Date: 2026-12-07 12:38:00.000000
"""

from __future__ import annotations

import json
from typing import Any

import sqlalchemy as sa
from alembic import op

revision = "0152"
down_revision = "0151"
branch_labels = None
depends_on = None

contents = sa.table("campaign_contents", sa.column("campaign_id"), sa.column("data"))

# (old_pawn_id, new_pawn_id, new_pawn_name, old_live, new_live)
PAWN_SWAPS: dict[int, tuple[int, int, str, int, int]] = {
    1202: (2161, 2164, "Umbral Knight", 582000, 606000),
    1204: (2164, 2183, "Umbral Mage", 606000, 768000),
    1305: (2251, 2261, "Cursed Mummy", 1228800, 1244100),
    1306: (2252, 2271, "Soul Worm", 1244100, 1259500),
    1307: (2262, 2282, "Dreamdom Hunter", 1259500, 1290200),
    1308: (2262, 2291, "Dragus Warrior", 1259500, 1290200),
    1401: (2282, 2301, "Field Lancer", 1290200, 1213400),
    1404: (2321, 2332, "Sullen Worg", 1352100, 1367600),
    1405: (2323, 2341, "Bedlam Tauran", 1383100, 1383100),
    1406: (2323, 2352, "Phantom Knight", 1383100, 1398600),
    1504: (2391, 2401, "Demonic Lance", 1722400, 1722400),
    1507: (2421, 2431, "Cursed Warrior", 1864200, 1864200),
    1602: (2441, 2451, "Hades Hunter", 2423460, 2609880),
}

# campaign_id -> (old_boss_id, (tempId, nickName, grade, live, res, defaultSkill))
BOSS_SWAPS: dict[int, tuple[int, tuple[int, str, int, int, str, int]]] = {
    1204: (1171, (1181, "Larnicus", 35, 16450, "boss006", 60141)),
    1206: (7050, (1201, "Andola", 40, 40480, "boss008", 60065)),
    1207: (7050, (1211, "Yaros", 40, 42480, "boss001", 50011)),
    1301: (1201, (1221, "Krankor", 42, 30800, "boss015A", 60165)),
    1303: (1231, (1241, "Karjaya", 46, 38000, "monster025A", 60161)),
    1305: (1241, (1261, "Karnova", 48, 42600, "boss014", 60111)),
    1307: (1251, (1281, "Fayden", 49, 40400, "boss017", 50011)),
    1401: (1282, (1302, "Farinel", 52, 60555, "003", 60111)),
    1403: (71104, (1321, "Mortis", 56, 63393, "monster008B2", 60189)),
    1405: (71106, (1341, "Oubar", 58, 64812, "boss002", 40101)),
    1407: (71108, (1361, "Jilan", 60, 71511, "monster018A", 60131)),
    9012: (3121, (3123, "[Fire] Azakar", 80, 3000000, "boss027", 60429)),
}

# campaign_id -> list of (item_id, count, chance, boss_only)
QUEST_DROPS: dict[int, list[tuple[int, int, float, bool]]] = {
    1007: [(2100006, 2, 1.0, False)],  # Q360 Hexed Armor (x6)
    1101: [(2100008, 3, 1.0, False)],  # Q400 Guardian Helmet (x10)
    1102: [(2100009, 2, 1.0, False)],  # Q420 Daradon's Tail (x10)
    1104: [(2100010, 1, 1.0, False)],  # Q460 Sycorax Feather (x2)
    1106: [(2100013, 8, 1.0, False)],  # Q520 Undead Skeletons (x40)
    1107: [(2100014, 1, 1.0, False)],  # Q570 Hexed Staff (x4)
    1201: [(2100015, 3, 1.0, False)],  # Q610 Worg Tail (x15)
    1202: [(2100016, 3, 1.0, False), (2100019, 1, 1.0, True)],  # Q640 Umbral Bow (x20), Q680 Umbral Soul (x1)
    1203: [(2100018, 4, 1.0, False), (2100020, 1, 1.0, True)],  # Q710 Eternal Skull (x20), Q680 Perene Heart (x1)
    1204: [(2100021, 1, 1.0, True)],  # Q680 Tranquil Tear (x1)
}


def _swap_pawn(data: dict[str, Any], old_id: int, new_id: int, new_name: str, old_live: int, new_live: int) -> None:
    ratio = new_live / max(1, old_live)
    for battle in data.get("battles", {}).values():
        for soldier in battle.get("soldiers", []):
            if int(soldier.get("side", 0)) == 2 and int(soldier.get("tempId", 0)) == old_id:
                soldier["tempId"] = new_id
                hp = max(1, round(int(soldier.get("hp", 1)) * ratio))
                soldier["hp"] = soldier["initHp"] = hp
        for wave in battle.get("reinforce", []):
            for soldier in wave:
                if int(soldier.get("side", 0)) == 2 and int(soldier.get("tempId", 0)) == old_id:
                    soldier["tempId"] = new_id
    for entry in data.get("maps", {}).values():
        for node in entry.get("nodes", []):
            if int(node.get("sonType", 0)) == old_id:
                node["sonType"] = new_id
                node["nodeName"] = new_name
        if "army" in entry and "soldier" in entry["army"]:
            entry["army"]["soldier"] = [new_id if int(s) == old_id else s for s in entry["army"]["soldier"]]


def _swap_boss(data: dict[str, Any], old_id: int, boss: tuple[int, str, int, int, str, int]) -> None:
    new_id, nick, grade, live, res, skill = boss
    for battle in data.get("battles", {}).values():
        for hero in battle.get("heroes", []):
            if int(hero.get("side", 0)) == 2 and int(hero.get("tempId", 0)) == old_id:
                hero["tempId"] = new_id
                hero["nickName"] = nick
                hero["grade"] = grade
                hero["res"] = res
                hero["maxHp"] = hero["initHp"] = hero["hp"] = live
                hero["skillId"] = [skill] * max(1, len(hero.get("skillId") or [1]))
    for entry in data.get("maps", {}).values():
        for node in entry.get("nodes", []):
            if int(node.get("heroTempId", -1)) == old_id:
                prefix = "[Elite] " if str(node.get("nodeName", "")).startswith("[Elite] ") else ""
                node["heroTempId"] = new_id
                node["nodeName"] = prefix + nick
        if "army" in entry and "hero" in entry["army"]:
            entry["army"]["hero"] = [new_id if int(h) == old_id else h for h in entry["army"]["hero"]]


def _add_drops(data: dict[str, Any], specs: list[tuple[int, int, float, bool]]) -> None:
    drops = data.setdefault("drops", {})
    battles = data.get("battles", {})
    for entry in data.get("maps", {}).values():
        for node in entry.get("nodes", []):
            key = str(node["campDataId"])
            mt = int(node.get("masterType", 0))
            if key not in battles or mt not in (41, 42):
                continue
            bucket = drops.setdefault(key, [])
            existing = {int(d[0]) for d in bucket}
            for item_id, count, chance, boss_only in specs:
                if boss_only and mt != 41:
                    continue
                if item_id not in existing:
                    bucket.append([item_id, count, chance])
                    existing.add(item_id)


def upgrade() -> None:
    conn = op.get_bind()
    affected = sorted(PAWN_SWAPS.keys() | BOSS_SWAPS.keys() | QUEST_DROPS.keys())
    stmt = sa.select(contents.c.campaign_id, contents.c.data).where(contents.c.campaign_id.in_(affected))
    rows = conn.execute(stmt).all()
    for cid, raw in rows:
        data = json.loads(raw)
        if cid in PAWN_SWAPS:
            _swap_pawn(data, *PAWN_SWAPS[cid])
        if cid in BOSS_SWAPS:
            _swap_boss(data, *BOSS_SWAPS[cid])
        if cid in QUEST_DROPS:
            _add_drops(data, QUEST_DROPS[cid])
        conn.execute(
            contents.update().where(contents.c.campaign_id == cid).values(data=json.dumps(data, ensure_ascii=False))
        )


def downgrade() -> None:
    conn = op.get_bind()
    affected = sorted(QUEST_DROPS.keys())
    stmt = sa.select(contents.c.campaign_id, contents.c.data).where(contents.c.campaign_id.in_(affected))
    rows = conn.execute(stmt).all()
    for cid, raw in rows:
        data = json.loads(raw)
        drop_ids = {item_id for item_id, *_ in QUEST_DROPS[cid]}
        for key in list(data.get("drops", {})):
            data["drops"][key] = [d for d in data["drops"][key] if int(d[0]) not in drop_ids]
            if not data["drops"][key]:
                del data["drops"][key]
        conn.execute(
            contents.update().where(contents.c.campaign_id == cid).values(data=json.dumps(data, ensure_ascii=False))
        )
