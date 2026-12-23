"""Audit all quest rows and verify that the Flash CDN uses the same quest rules."""

from __future__ import annotations

import zlib
from collections import Counter
from datetime import UTC, datetime
from graphlib import TopologicalSorter
from pathlib import Path
from xml.etree import ElementTree

import pytest

from tests.test_end_to_end import TEMPLATES
from tools.run_local import locate_assets
from wartune_server.domain.models import Account, Character, GameServer, PlayerSnapshot, Quest
from wartune_server.game.builders.login import QUEST_SITE_LEN
from wartune_server.game.rules import GOODS_CONDITIONS, can_accept
from wartune_server.templates.repository import GameTemplates, Row

pytestmark = pytest.mark.skipif(not TEMPLATES.exists(), reason="Thiếu data/templates/tempinfos.xml")

QUESTS = "QuestTemps"
CONDITIONS = "QuestCondictionInfos"
REWARDS = "QuestGoods"
TEXT_FIELDS = {QUESTS: {"Title", "Detail", "Objective"}, CONDITIONS: {"CondictionTitle"}, REWARDS: set()}
TEST_CLOCK = datetime(2026, 12, 4, tzinfo=UTC)
TEST_DATE = TEST_CLOCK.strftime("%Y-%m-%d %H:%M:%S")
FARM_CHAIN = {859, 860, 861, 862}


@pytest.fixture(scope="module")
def catalog() -> GameTemplates:
    return GameTemplates.parse(TEMPLATES.read_bytes())


@pytest.fixture(scope="module")
def quest_graph(catalog: GameTemplates) -> dict[int, set[int]]:
    return {
        int(row["TemplateId"]): {int(qid) for qid in row["PreQuestId"].split(",") if qid}
        for row in catalog.rows(QUESTS)
    }


@pytest.fixture(scope="module")
def cdn_paths() -> tuple[Path, Path]:
    try:
        return locate_assets()
    except RuntimeError:
        pytest.skip("Thiếu CDN Wartune cạnh dự án hoặc tại WARTUNE_CDN_DIR")


def test_quest_ids_and_dependencies(catalog: GameTemplates, quest_graph: dict[int, set[int]]) -> None:
    counts = Counter(int(row["TemplateId"]) for row in catalog.rows(QUESTS))
    assert counts, "Danh mục nhiệm vụ rỗng"
    assert not {qid: count for qid, count in counts.items() if count > 1}, "ID nhiệm vụ trùng"
    assert not [qid for qid in counts if not 1 <= qid <= 8 * QUEST_SITE_LEN], "ID vượt phạm vi questSite"
    missing = {qid: refs - counts.keys() for qid, refs in quest_graph.items() if refs - counts.keys()}
    assert not missing, f"Nhiệm vụ tiên quyết không tồn tại: {missing}"
    assert len(tuple(TopologicalSorter(quest_graph).static_order())) == len(counts)


def test_all_catalog_entries_reach_server_acceptance_rules(
    catalog: GameTemplates, quest_graph: dict[int, set[int]]
) -> None:
    snap = PlayerSnapshot(
        Account("qa", "", TEST_CLOCK),
        GameServer(1, "QA", "", "127.0.0.1", 0, 0, TEST_CLOCK),
        Character(1, 1, TEST_CLOCK),
    )
    for row in catalog.rows(QUESTS):
        qid = int(row["TemplateId"])
        snap.character.grades = min_grade = int(row["NeedMinLevel"])
        assert min_grade <= int(row["NeedMaxLevel"]), f"Nhiệm vụ {qid} có khoảng cấp không hợp lệ"
        snap.quests[:] = [Quest(1, pre, TEST_CLOCK, completed=True) for pre in sorted(quest_graph[qid])]
        in_window = row["StartDate"] <= TEST_DATE <= row["EndDate"]
        assert can_accept(snap, catalog, row, TEST_CLOCK, in_guild=True) == in_window, (
            f"Nhiệm vụ {qid}: xét sai cửa sổ thời gian khi đã đủ cấp và nhiệm vụ tiên quyết"
        )
        if not in_window:
            continue
        snap.character.grades = min_grade - 1
        assert not can_accept(snap, catalog, row, TEST_CLOCK, in_guild=True), f"Nhiệm vụ {qid} mở khi thiếu cấp"
        snap.character.grades = min_grade
        assert can_accept(snap, catalog, row, TEST_CLOCK, in_guild=False) == (row["IsLeague"] != "true"), (
            f"Nhiệm vụ {qid}: xét sai điều kiện bang hội"
        )
        for pre in snap.quests:
            pre.completed = False
            assert not can_accept(snap, catalog, row, TEST_CLOCK, in_guild=True), (
                f"Nhiệm vụ {qid} mở khi chưa làm xong {pre.template_id}"
            )
            pre.completed = True


def _unavailable_prerequisites(catalog: GameTemplates, quest_graph: dict[int, set[int]]) -> dict[int, set[int]]:
    active = {int(row["TemplateId"]) for row in catalog.rows(QUESTS) if row["StartDate"] <= TEST_DATE <= row["EndDate"]}
    blocked: dict[int, set[int]] = {}
    for qid in TopologicalSorter(quest_graph).static_order():
        if qid not in active:
            blocked[qid] = {qid}
        else:
            blocked[qid] = set().union(*(blocked[pre] for pre in quest_graph[qid]))
    return {qid: blocked[qid] for qid in active if blocked[qid]}


def test_no_new_active_quests_depend_on_closed_quests(catalog: GameTemplates, quest_graph: dict[int, set[int]]) -> None:
    assert not _unavailable_prerequisites(catalog, quest_graph)


def test_farm_quest_has_available_prerequisites(catalog: GameTemplates, quest_graph: dict[int, set[int]]) -> None:
    assert not FARM_CHAIN & _unavailable_prerequisites(catalog, quest_graph).keys()


def test_condition_and_reward_rows(catalog: GameTemplates, quest_graph: dict[int, set[int]]) -> None:
    conditions = Counter(int(row["TemplateId"]) for row in catalog.rows(CONDITIONS))
    assert not quest_graph.keys() - conditions.keys(), "Nhiệm vụ thiếu điều kiện"
    assert not conditions.keys() - quest_graph.keys() - {622}, "Dòng điều kiện trỏ đến nhiệm vụ không tồn tại"
    assert not {qid: count for qid, count in conditions.items() if count > 4}, "Giao thức chỉ có bốn ô điều kiện"

    invalid_rewards = [
        (row["TemplateId"], row["RewardItemID"])
        for row in catalog.rows(REWARDS)
        if int(row["TemplateId"]) not in quest_graph
        or not catalog.get("ItemTempInfos", row["RewardItemID"])
        or int(row["RewardItemCount"]) <= 0
    ]
    assert not invalid_rewards, f"Phần thưởng không hợp lệ (nhiệm vụ, vật phẩm): {invalid_rewards}"


def test_quest_objective_references(catalog: GameTemplates) -> None:
    references = {
        2: ("BuildingTempInfos", "SonType"),
        7: ("MapPhysicsTempInfos", "SonType"),
        14: ("Campaigns", "CampaignId"),
        25: ("PawnTempInfos", "TemplateId"),
        26: ("GameHeroTemp", "TemplateId"),
        38: ("MapInfos", "Id"),
        **{kind: ("ItemTempInfos", "TemplateId") for kind in GOODS_CONDITIONS},
    }
    missing = []
    for row in catalog.rows(CONDITIONS):
        qid, kind = int(row["TemplateId"]), int(row["CondictionType"])
        if kind == 85:
            map_id, node_id = row["Para4"].split(",")
            if not any(catalog.find("MapNodeInfos", MapId=map_id, Id=node_id)):
                missing.append((qid, kind, row["Para4"]))
        if kind in references:
            category, field = references[kind]
            for value in row["Para1"].split(","):
                if value != "0" and not catalog.get(category, value, key=field):
                    missing.append((qid, kind, value))
    # The original 510 points to missing enemy 2130. Keep checking the remaining references.
    assert not set(missing) - {(510, 25, "2130")}, f"Mục tiêu không tồn tại (nhiệm vụ, loại, ID): {missing}"


def _gameplay_rows(catalog: GameTemplates, category: str) -> dict[str, list[dict[str, str]]]:
    by_quest: dict[str, list[dict[str, str]]] = {}
    for row in catalog.rows(category):
        by_quest.setdefault(row["TemplateId"], []).append(
            {key: value for key, value in row.items() if key not in TEXT_FIELDS[category]}
        )
    return by_quest


def test_cdn_quest_rules_match_server(catalog: GameTemplates, cdn_paths: tuple[Path, Path]) -> None:
    game, _ = cdn_paths
    client = GameTemplates.parse((game / "xml/tempinfos.xml").read_bytes())
    for category in TEXT_FIELDS:
        expected, actual = _gameplay_rows(catalog, category), _gameplay_rows(client, category)
        mismatch = sorted(qid for qid in expected.keys() | actual.keys() if actual.get(qid) != expected.get(qid))
        assert not mismatch, f"{category}: máy chủ và CDN khác dữ liệu nhiệm vụ {', '.join(mismatch)}"


def test_cdn_enna_and_town_guide_checkpoints(cdn_paths: tuple[Path, Path]) -> None:
    _, resources = cdn_paths
    data = (resources / "ui/zh_cn/newbie.xml").read_bytes()
    root = ElementTree.fromstring(zlib.decompress(data) if data.startswith(b"\x78") else data)
    nodes: dict[int, Row] = {int(node.attrib["nodeId"]): node.attrib for node in root.findall("node")}
    saves = {int(node["saveId"]): node for node in nodes.values() if node.get("saveId")}
    for checkpoint, objective in {
        11400: 1000103,
        12000: 1000104,
        13500: 1000106,
        17500: 1000203,
        18500: 1000205,
    }.items():
        assert saves[checkpoint]["conditionParams"] == f"{objective},8", f"Mốc {checkpoint} sai điểm chiến đấu"
    assert {11000, 14000, 15300, 15500, 16000, 16500, 16700, 17000, 18000, 18600, 19000, 20000} <= saves.keys()
    assert (nodes[18507]["conditions"], nodes[18507]["conditionParams"]) == ("c4", "40")
    assert (nodes[18509]["conditions"], nodes[18509]["conditionParams"]) == ("c12", "45")
    assert nodes[20080]["conditionParams"] == "50|3,50"
    assert nodes[20093]["conditionParams"] == "51|3,51"
