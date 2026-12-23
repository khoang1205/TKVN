"""Việt hóa dữ liệu Wartune bằng mô hình dịch chạy cục bộ."""

from __future__ import annotations

import argparse
import json
import re
import sys
import zlib
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable
from pathlib import Path
from xml.etree import ElementTree as ET

TEMPLATE = Path("s134-bmclas-sq.7road.net/xml/tempinfos.xml")
LANGUAGE = Path("res134-bmclas-sq.7road.net/ui/zh_cn/language.txt")
XML_FIELDS = {
    "QuestTemps": {"Title", "Detail", "Objective"},
    "QuestCondictionInfos": {"CondictionTitle"},
    "ItemTempInfos": {"TemplateName", "Description"},
    "SkillTempInfos": {"TemplateName", "Description"},
    "PetTempInfos": {"TemplateName", "Description"},
    "RuneTempInfos": {"TemplateName", "Description"},
    "VehicleSkillTempInfos": {"TemplateName", "Description"},
    "SkillBufferTempInfos": {"BufferName"},
    "CampaignBufferTemps": {"TemplateName", "Description"},
    "VehicleBuffTempInfos": {"Name", "Description"},
}
LINE = re.compile(r"^([^\s:#][^:]*):(.*)$")
MALFORMED_LINE = re.compile(r"^(castle\.view\.CastleNPCView\.dialogDicDinluo2)(The Tree of Ancients.*)$")
HARD = re.compile(
    r"""(<(?:/?[a-zA-Z][\w:-]*|!--)(?:[^<>"']|"[^"]*"|'[^']*')*>"""
    r"""|\\[nrtT\\]|[\n\r\t|\[\]【】]|&(?:#\d+|#x[0-9a-fA-F]+|[a-zA-Z]+);)"""
)
VALUE = (
    r"\{[^{}\r\n]{1,60}\}|%%|%(?:\d+\$)?[-+.\d]*[sdif](?![A-Za-z])|%|\$\d+"
    r"|[+-]?\d+(?:[.,:/~-]\d+)*%?"
)
TERMS = {
    "Bound Balens": "Kim Cương Khóa", "Balens": "Kim Cương", "Balen": "Kim Cương",
    "Daru": "Daru", "Kyanite": "Tinh Thạch Kyanite", "Sylphs": "Tinh Linh", "Sylph": "Tinh Linh",
    "PATK": "Công Vật Lý", "MATK": "Công Phép", "PDEF": "Thủ Vật Lý", "MDEF": "Thủ Phép",
    "HP": "HP", "EXP": "EXP", "VIP": "VIP", "PvP": "PvP", "PvE": "PvE",
    "DPS": "DPS", "NPC": "NPC", "Wartune": "Wartune",
    "Block Rate": "Tỷ Lệ Đỡ Đòn", "Crit DMG": "Sát Thương Chí Mạng",
    "Crit Hit": "Chí Mạng", "Holy Seal": "Thánh Ấn",
    "Amazon Queen": "Nữ Vương Amazon", "Goddess of Prosperity": "Nữ Thần Thịnh Vượng",
}
TERM = r"(?<!\w)(?:" + "|".join(map(re.escape, TERMS)) + r")(?!\w)"
PROTECT = re.compile(f"({VALUE}|{TERM})", re.IGNORECASE)
VALUES = re.compile(VALUE, re.IGNORECASE)
SENTINEL = re.compile(r"(?<!\d)(?:\[\s*)?(970\d{3})(?:\s*\])?(?!\d)")
TECHNICAL = re.compile(
    r"(?:https?://\S+|www\.\S+|[\w./\\-]+\.(?:swf|xml|txt|png|jpg|flv|gif|mp3)|[a-z]{2}_[A-Z]{2}|#(?:[a-f0-9]{3,8}))",
    re.IGNORECASE,
)
LETTER = re.compile(r"[a-zA-Z\u3400-\u9fff]")
CJK = re.compile(r"[\u3400-\u9fff]")
TERMS_BY_CASE = {name.casefold(): value for name, value in TERMS.items()}
UI = {
    "OK": "Đồng ý", "Cancel": "Hủy", "Close": "Đóng", "Confirm": "Xác nhận",
    "Note": "Thông báo", "Yes": "Có", "No": "Không", "Accept": "Chấp nhận",
    "Reject": "Từ chối", "Previous": "Trước", "Next": "Tiếp", "Back": "Quay lại",
    "Continue": "Tiếp tục", "Skip": "Bỏ qua", "Exit": "Thoát", "Leave": "Rời đi",
    "Login": "Đăng nhập", "Log In": "Đăng nhập", "Logout": "Đăng xuất",
    "Loading": "Đang tải", "Unable to Load": "Không tải được",
    "Password": "Mật khẩu", "Register": "Đăng ký", "Server": "Máy chủ",
    "Level": "Cấp", "Lvl.": "Cấp", "Lvl": "Cấp", "Lv.": "Cấp",
    "Hero": "Anh Hùng", "Character": "Nhân Vật", "Inventory": "Túi Đồ",
    "Bag": "Túi Đồ", "Guild": "Bang Hội", "Friends": "Bạn Bè", "Friend": "Bạn Bè",
    "Shop": "Cửa Hàng", "Mail": "Thư", "Battle": "Chiến Đấu",
    "Victory": "Chiến thắng", "Defeat": "Thất bại", "Reward": "Phần Thưởng",
    "Rewards": "Phần Thưởng", "Gold": "Vàng", "Rage": "Nộ", "Energy": "Năng Lượng",
    "Stamina": "Thể Lực", "Skill": "Kỹ Năng", "Skills": "Kỹ Năng", "Daily": "Hằng ngày",
    "Pet": "Tinh Linh", "Pets": "Tinh Linh", "Sleeps": "Ngủ",
    "Year": "Năm", "Month": "Tháng", "Day": "Ngày", "Day(s)": "Ngày",
    "FAQ/Help": "Hỏi Đáp / Trợ Giúp", "Inadequate gold reserves.": "Không đủ vàng.",
    "Warrior": "Chiến Binh", "Knight": "Kỵ Sĩ", "Archer": "Cung Thủ", "Mage": "Pháp Sư",
    "Sudden Attack": "Tấn Công Bất Ngờ", "Reverse Attack": "Phản Công",
    "Burning Strike": "Đòn Rực Lửa", "Rage Rune": "Phù Văn Nộ", "Mortar": "Pháo Cối",
    "Venus Crystal": "Tinh Thạch Sao Kim", "King's Crest": "Huy Hiệu Nhà Vua",
    "Gaia": "Gaia", "Iris": "Iris", "Pan": "Pan", "Eve": "Eve", "Apollo": "Apollo", "Hades": "Hades",
    "Medusa": "Medusa", "Zeus": "Zeus", "Hercules": "Hercules", "Poseidon": "Poseidon",
    "Ares": "Ares", "Hecate": "Hecate", "Venus": "Venus", "Cerberus": "Cerberus",
    "Triton": "Triton", "Athena": "Athena", "Amazon Queen": "Nữ Vương Amazon",
    "Goddess of Prosperity": "Nữ Thần Thịnh Vượng", "Holy Seal": "Thánh Ấn",
    "Deal": "Gây", "Deals": "Gây", "to": "đến", "from": "từ",
    "Item": "Vật Phẩm", "Items": "Vật Phẩm", "Critical": "Chí Mạng",
    "Brutality Rune": "Phù Văn Cuồng Bạo", "Guardian Rune": "Phù Văn Hộ Vệ",
    "Purge Rune": "Phù Văn Xua Tan", "Purification Rune": "Phù Văn Thanh Tẩy",
    "Chaos Rune": "Phù Văn Hỗn Loạn", "Amnesia Rune": "Phù Văn Lãng Quên",
    "Blood Rune": "Phù Văn Máu", "Healing Rune": "Phù Văn Trị Liệu",
    "Mire Rune": "Phù Văn Sa Lầy", "Gold Chest": "Rương Vàng",
    "囧": "Thường", "开通VIP": "Kích hoạt VIP",
    "1. 开通VIP": "1. Kích hoạt VIP", "1.开通VIP": "1. Kích hoạt VIP",
    "1级开放": "Mở ở cấp 1",
    "您当前处于防沉迷状态，不能出售物品": "Bạn đang bị giới hạn thời gian chơi nên chưa thể bán vật phẩm.",
    "向多玩发送升级数据发成异常": "Gửi dữ liệu lên cấp thất bại.",
}
PROJECT = Path(__file__).resolve().parents[1]
GLOSSARY = json.loads(Path(__file__).with_name("localize_cdn_glossary.json").read_text(encoding="utf-8"))
PATTERNS = {key.casefold(): value for key, value in GLOSSARY["patterns"].items()}
LEVEL_NAME = re.compile(r"^(?:Lvl?\.|Level) (\d+(?:[-–]\d+)?) (.+)$", re.IGNORECASE)
STAT_LABEL = re.compile(rf"^([A-Za-z ]+?) ?({VALUE})$", re.IGNORECASE)
STAT_ABBREVIATIONS = {"atk", "patk", "matk", "pdef", "mdef", "hp", "max hp", "def", "exp"}
ITEM_SUFFIXES = {
    "Chest Shards": "Mảnh Rương", "Chest Shard": "Mảnh Rương", "Chest": "Rương",
    "Short Bow": "Cung Ngắn", "Long Bow": "Cung Dài", "Crossbow": "Nỏ",
    "Long Sword": "Trường Kiếm", "Broad Sword": "Đại Kiếm", "Broadsword": "Đại Kiếm",
    "Great Sword": "Đại Kiếm", "Greatsword": "Đại Kiếm", "Sword": "Kiếm",
    "Battle Axe": "Chiến Phủ", "Boots": "Ủng", "Gloves": "Găng Tay",
    "Pendant": "Mặt Dây Chuyền", "Necklace": "Dây Chuyền", "Brooch": "Trâm Cài",
    "Jewel": "Trang Sức", "Ring": "Nhẫn", "Armor": "Giáp", "Robe": "Áo Choàng",
    "Helmet": "Mũ Giáp", "Hood": "Mũ Trùm", "Hat": "Mũ", "Cap": "Mũ",
    "Wings": "Cánh", "Outfit": "Trang Phục", "Crest": "Huy Hiệu",
    "Talisman": "Bùa", "Glyph": "Ấn Văn", "Card": "Thẻ", "Shard": "Mảnh",
}
ITEM_SUFFIX = re.compile(r"^(.+?) (" + "|".join(ITEM_SUFFIXES) + r")$")
SEED = re.compile(r"^(\[L\d+\]) (?:(Superior|Ultimate|Elite) )?(Gold|Daru|Kyanite|Leveler’s) Seed$")
ITEM_YEAR = re.compile(r"^(.+) (\d{4})$")
SEED_QUALITY = {"Superior": "Cao Cấp", "Ultimate": "Tối Thượng", "Elite": "Tinh Anh"}
SEED_TYPE = {"Gold": "Vàng", "Daru": "Daru", "Kyanite": "Kyanite", "Leveler’s": "Thăng Cấp"}


def uncompressed(path: Path) -> bytes:
    return zlib.decompress(path.read_bytes())


def root_xml(data: bytes) -> ET.Element:
    tree = ET.TreeBuilder(insert_comments=True, insert_pis=True)
    return ET.fromstring(data, parser=ET.XMLParser(target=tree))


def selected(root: ET.Element):
    for category in root:
        fields = XML_FIELDS.get(category.tag, ())
        for row in category:
            for field in fields:
                if value := row.get(field):
                    yield category.tag, row, field, value


def split_lang(data: bytes) -> list[str]:
    return re.split(r"(\r\n|\n|\r)", data.decode("utf-8-sig"))


def language_values(lines: list[str]):
    for index in range(0, len(lines), 2):
        if match := LINE.fullmatch(lines[index]) or MALFORMED_LINE.fullmatch(lines[index]):
            yield index, match[1], match[2]


def should_translate(text: str) -> bool:
    return bool(LETTER.search(PROTECT.sub("", text))) and not TECHNICAL.fullmatch(text)


def split_text(text: str) -> list[str]:
    return HARD.split(text)


def parts(text: str):
    for part in split_text(text)[::2]:
        core = part.strip()
        if core:
            yield core


def signature(text: str) -> tuple[list[str], Counter[str]]:
    return split_text(text)[1::2], Counter(VALUES.findall(text))


def accepted(source: str, target: str) -> bool:
    return bool(target.strip()) and "\ufffd" not in target and signature(source) == signature(target)


def load_overrides(extra: Path | None) -> dict[str, str]:
    result = {**TERMS, **UI}
    for path in [
        PROJECT / "src/wartune_server/game/vi.json",
        PROJECT / "src/wartune_server/game/vi_items.json",
    ]:
        if path and path.is_file():
            result.update(json.loads(path.read_text(encoding="utf-8-sig")))
    result.update(GLOSSARY["exact"])
    if extra:
        result.update(json.loads(extra.read_text(encoding="utf-8-sig")))
    return {**{name.casefold(): value for name, value in result.items()}, **result}


def manual(text: str, overrides: dict[str, str]) -> str | None:
    value = overrides.get(text, overrides.get(text.casefold()))
    if value is None and (pattern := PATTERNS.get(VALUES.sub("{}", text).casefold())):
        value = pattern.format(*VALUES.findall(text))
    if value is None and (level := LEVEL_NAME.fullmatch(text)) and (label := overrides.get(level[2].casefold())):
        value = f"{label} Cấp {level[1]}"
    if value is None and (stat := STAT_LABEL.fullmatch(text)):
        label = stat[1].casefold()
        if (label in STAT_ABBREVIATIONS or stat[2].startswith(("+", "-"))) and (name := overrides.get(label)):
            value = f"{name} {stat[2]}"
    if value is None or not accepted(text, value):
        return None
    return value


def mask(text: str) -> tuple[str, dict[str, str]]:
    replacements: dict[str, str] = {}

    def save(match: re.Match[str]) -> str:
        key = str(970000 + len(replacements))
        original = match[0]
        replacements[key] = TERMS_BY_CASE.get(original.casefold(), original)
        return f"[{key}]"

    return PROTECT.sub(save, text), replacements


def restore(source: str, target: str, replacements: dict[str, str]) -> str | None:
    matches = Counter(SENTINEL.findall(target))
    if matches != Counter({key: 1 for key in replacements}):
        return None
    value = SENTINEL.sub(lambda m: replacements[m[1]], target)
    return value if accepted(source, value) else None


def translate_marian(model: Path, tokenizer_path: Path, threads: int):
    from transformers import MarianTokenizer

    tokenizer = MarianTokenizer.from_pretrained(str(tokenizer_path), local_files_only=True)
    translator = cpu_translator(str(model), threads)
    prefix = ">>vie<< " if ">>vie<<" in tokenizer.get_vocab() else ""

    def run(texts: list[str]) -> list[str]:
        ids = tokenizer([prefix + text for text in texts], add_special_tokens=True, verbose=False).input_ids
        tokens = [tokenizer.convert_ids_to_tokens(x) for x in ids]
        result = translator.translate_batch(
            tokens, beam_size=1, max_batch_size=384, batch_type="tokens",
            max_decoding_length=512, max_input_length=512, repetition_penalty=1.08,
        )
        return [
            tokenizer.decode(tokenizer.convert_tokens_to_ids(x.hypotheses[0]), skip_special_tokens=True).strip()
            for x in result
        ]

    return run


def cpu_translator(model: str, threads: int):
    import ctranslate2

    return ctranslate2.Translator(
        model, device="cpu", compute_type="int8", inter_threads=max(1, threads // 2), intra_threads=2,
    )


def translate_nllb(model: Path, threads: int):
    import sentencepiece

    tokenizer = sentencepiece.SentencePieceProcessor(model_file=str(model / "sentencepiece.bpe.model"))
    translator = cpu_translator(str(model), threads)

    def run(texts: list[str]) -> list[str]:
        tokens = [["zho_Hans", *words, "</s>"] for words in tokenizer.encode(texts, out_type=str)]
        result = translator.translate_batch(
            tokens, target_prefix=[["vie_Latn"] for _ in tokens],
            beam_size=1, max_batch_size=384, batch_type="tokens",
            max_decoding_length=512, max_input_length=512, repetition_penalty=1.09,
        )
        return [tokenizer.decode(row.hypotheses[0][1:]).strip() for row in result]

    return run


def batches(values: Iterable[str], size: int = 192):
    ordered = sorted(values, key=lambda s: (len(s), s))
    for offset in range(0, len(ordered), size):
        yield ordered[offset:offset + size]


def save_cache(path: Path, values: dict[str, str]) -> None:
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(values, ensure_ascii=False), encoding="utf-8")
    temp.replace(path)


def translate_parts(
    source: set[str], overrides: dict[str, str], run: Callable[[list[str]], list[str]], path: Path,
    cache: dict[str, str],
) -> list[str]:
    pending: dict[str, list[tuple[str, dict[str, str]]]] = defaultdict(list)
    for text in source:
        if text not in cache and should_translate(text) and manual(text, overrides) is None:
            masked, tokens = mask(text)
            pending[masked].append((text, tokens))
    missing: list[str] = []
    print(f"{len(source)} đoạn riêng; {len(pending)} mẫu cần dịch, {len(cache)} đoạn đã lưu.", flush=True)
    completed = 0
    for batch_number, batch in enumerate(batches(pending)):
        for masked, result in zip(batch, run(batch), strict=True):
            for text, tokens in pending[masked]:
                if value := restore(text, result, tokens):
                    cache[text] = value
                else:
                    missing.append(text)
        completed += len(batch)
        if batch_number % 3 == 0 or completed == len(pending):
            save_cache(path, cache)
            print(f"Đã xử lý {completed}/{len(pending)}; cần lượt bảo toàn biến: {len(missing)}.", flush=True)
    if missing:
        print(f"Kiểm tra bản dịch giữ nguyên biến cho {len(missing)} đoạn.", flush=True)
    retry: list[str] = []
    for batch in batches(missing):
        for text, result in zip(batch, run(batch), strict=True):
            if accepted(text, result) and result != text and not CJK.search(result):
                cache[text] = result
            else:
                retry.append(text)
    bare = {
        core
        for text in retry
        for fragment in PROTECT.split(text)[::2]
        if (core := fragment.strip()) and should_translate(core)
        and core not in cache and manual(core, overrides) is None
    }
    for batch in batches(bare):
        for text, result in zip(batch, run(batch), strict=True):
            if accepted(text, result):
                cache[text] = result
    for text in retry:
        slices = PROTECT.split(text)
        for index in range(0, len(slices), 2):
            slices[index] = padded(slices[index], overrides, cache)
        for index in range(1, len(slices), 2):
            slices[index] = TERMS_BY_CASE.get(slices[index].casefold(), slices[index])
            if CJK.search(text):
                if index > 1 and slices[index - 1] and slices[index - 1][-1].isalpha():
                    slices[index] = " " + slices[index]
                if index + 1 < len(slices) and slices[index + 1] and slices[index + 1][0].isalpha():
                    slices[index] += " "
        rebuilt = "".join(slices)
        if accepted(text, rebuilt):
            cache[text] = rebuilt
    save_cache(path, cache)
    return [text for text in missing if text not in cache]


def padded(part: str, overrides: dict[str, str], cache: dict[str, str]) -> str:
    core = part.strip()
    if not core:
        return part
    translated = manual(core, overrides)
    if translated is None:
        translated = cache.get(core, core).strip()
    if translated == core:
        return part
    return part[:len(part) - len(part.lstrip())] + translated + part[len(part.rstrip()):]


def render(value: str, overrides: dict[str, str], translations: dict[str, str]) -> str:
    exact = manual(value, overrides)
    if exact is not None:
        return exact
    chunks = split_text(value)
    for index in range(0, len(chunks), 2):
        source = chunks[index]
        target = padded(source, overrides, translations)
        if target != source:
            target = polish(source, target)
        chunks[index] = target
    target = "".join(chunks)
    if target != value and not accepted(value, target):
        return value
    return target


def item_name(value: str, overrides: dict[str, str], translations: dict[str, str]) -> str:
    exact = manual(value, overrides)
    if exact is not None:
        return exact
    if seed := SEED.fullmatch(value):
        tier = " " + SEED_QUALITY[seed[2]] if seed[2] else ""
        return f"{seed[1]} Hạt Giống {SEED_TYPE[seed[3]]}{tier}"
    label = value.removesuffix(" [Legend]")
    legend = " [Truyền Thuyết]" if label != value else ""
    if year := ITEM_YEAR.fullmatch(label):
        stem, suffix = year.groups()
        return f"{item_name(stem, overrides, translations)} {suffix}{legend}"
    label, _, hand = label.rpartition(" ") if label.endswith((" L", " R")) else (label, "", "")
    hand_label = {"L": " (Trái)", "R": " (Phải)"}.get(hand, "")
    if match := ITEM_SUFFIX.fullmatch(label):
        stem, suffix = match.groups()
        translated_stem = manual(stem, overrides)
        if (
            translated_stem or suffix.startswith("Chest") or legend
            or render(label, overrides, translations) == label
        ):
            stem = translated_stem or translations.get(stem, stem)
            target = f"{ITEM_SUFFIXES[suffix]} {stem}{hand_label}{legend}"
            if accepted(value, target):
                return target
    return render(value, overrides, translations)


def polish(source: str, target: str) -> str:
    if re.search(r"damage|dmg|伤害", source, re.IGNORECASE):
        target = re.sub(r"\b(?:thiệt hại|tổn thương|hạ hại|hấn thương)\b", "sát thương", target, flags=re.I)
    if re.match(r"\s*Deals?\b", source, re.IGNORECASE):
        target = re.sub(r"^(\s*)(?:Thỏa thuận|Giao dịch|Xử lý)\b", r"\1Gây", target, flags=re.I)
    if re.search(r"\b(?:dispelled|dispel)\b|驱散", source, re.IGNORECASE):
        target = re.sub(r"\b(?:phân tán|xua tan)\b", "giải trừ", target, flags=re.I)
    if re.search(r"\b(?:turns?|rounds?)\b|回合", source, re.IGNORECASE):
        target = re.sub(r"\b(?:lần rẽ|lần chuyển|lần lượt tiếp theo)\b", "lượt", target, flags=re.I)
    if re.search(r"\b(?:cooldown|cool down)\b", source, re.IGNORECASE):
        target = re.sub(r"\bthời gian làm mát\b", "thời gian hồi chiêu", target, flags=re.I)
    return target


def verify(xml_src: ET.Element, xml_new: ET.Element, lang_src: list[str], lang_new: list[str]) -> None:
    def compare(source: ET.Element, target: ET.Element, category: str = "") -> None:
        if (
            source.tag != target.tag or source.text != target.text
            or source.tail != target.tail or len(source) != len(target)
        ):
            raise ValueError(f"Thay đổi cấu trúc XML tại {source.tag!r}")
        if source.attrib.keys() != target.attrib.keys():
            raise ValueError(f"Thay đổi trường XML tại {source.tag!r}")
        for name, value in source.attrib.items():
            if value != target.get(name) and (
                name not in XML_FIELDS.get(category, ()) or not accepted(value, target.attrib[name])
            ):
                raise ValueError(f"Thay đổi dữ liệu không hợp lệ tại {category}.{name}")
        for before, after in zip(source, target, strict=True):
            compare(before, after, before.tag if source is xml_src else category)

    compare(xml_src, xml_new)
    if len(lang_src) != len(lang_new):
        raise ValueError("Số dòng giao diện bị thay đổi.")
    for old, new in zip(lang_src, lang_new, strict=True):
        if old == new:
            continue
        a, b = LINE.fullmatch(old) or MALFORMED_LINE.fullmatch(old), LINE.fullmatch(new)
        if not a or not b or a[1] != b[1] or not accepted(a[2], b[2]):
            raise ValueError(f"Thay đổi khóa hoặc định dạng của dòng giao diện: {old[:100]!r}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("inventory", "translate", "build", "verify"))
    parser.add_argument("cdn", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--model", type=Path)
    parser.add_argument("--tokenizer", type=Path)
    parser.add_argument("--chinese-model", type=Path)
    parser.add_argument("--source", choices=("en", "zh", "all"), default="all")
    parser.add_argument("--overrides", type=Path)
    parser.add_argument("--threads", type=int, default=8)
    args = parser.parse_args()
    original_xml = uncompressed(args.cdn / TEMPLATE)
    original_lang = uncompressed(args.cdn / LANGUAGE)
    xml = root_xml(original_xml)
    lines = split_lang(original_lang)
    if args.action == "verify":
        output_lang = uncompressed(args.output / LANGUAGE)
        verify(xml, root_xml(uncompressed(args.output / TEMPLATE)), lines, split_lang(output_lang))
        if original_lang.startswith(b"\xef\xbb\xbf") != output_lang.startswith(b"\xef\xbb\xbf"):
            raise ValueError("Thay đổi BOM của language.txt.")
        if (args.output / LANGUAGE).with_name("language.txt.descomprimido").read_bytes() != output_lang:
            raise ValueError("language.txt và bản giải nén khác nhau.")
        print("Đạt kiểm tra cấu trúc, mã, khóa giao diện và các biến chèn.")
        return
    records = list(selected(xml))
    labels = list(language_values(lines))
    texts = {value for _, _, _, value in records} | {value for _, _, value in labels}
    overrides = load_overrides(args.overrides)
    shortlist = {part for text in texts if manual(text, overrides) is None for part in parts(text)}
    if args.action == "inventory":
        print(json.dumps({
            "selected_fields": dict(Counter(category for category, _, _, _ in records)),
            "ui_keys": len(labels), "unique_strings": len(texts), "unique_parts": len(shortlist),
            "other_language_parts": sorted(s for s in shortlist if CJK.search(s) and manual(s, overrides) is None),
        }, ensure_ascii=False, indent=2))
        return
    args.output.mkdir(parents=True, exist_ok=True)
    sources = {"en": {s for s in shortlist if not CJK.search(s)}, "zh": {s for s in shortlist if CJK.search(s)}}
    translated: dict[str, str] = {}
    rejected: list[str] = []
    for language, source in sources.items():
        path = args.output / f"translation-cache-{language}.json"
        cache = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
        if args.source in ("all", language):
            if language == "en" and args.model and args.tokenizer:
                run = translate_marian(args.model, args.tokenizer, args.threads)
                rejected.extend(translate_parts(source, overrides, run, path, cache))
            if language == "zh" and args.chinese_model:
                run = translate_nllb(args.chinese_model, args.threads)
                rejected.extend(translate_parts(source, overrides, run, path, cache))
        if args.action == "build" and not cache:
            parser.error(f"Thiếu dữ liệu dịch {language} trong {path}.")
        translated.update(cache)
    if args.action == "translate":
        return
    changed: Counter[str] = Counter()
    unresolved: Counter[str] = Counter()
    chinese_remaining: Counter[str] = Counter()

    def checked(value: str, category: str, field: str = "") -> str:
        if category == "ItemTempInfos" and field == "TemplateName":
            result = item_name(value, overrides, translated)
        else:
            result = render(value, overrides, translated)
        if CJK.search(result):
            chinese_remaining[result] += 1
        if value != result:
            changed[category] += 1
        elif any(should_translate(s) and manual(s, overrides) is None for s in parts(value)):
            unresolved[value] += 1
        return result

    for category, row, field, value in records:
        row.set(field, checked(value, category, field))
    for index, key, value in labels:
        lines[index] = f"{key}:{checked(value, 'interface')}"
    bom = b"\xef\xbb\xbf"
    xml_bom = bom if original_xml.startswith(bom) else b""
    new_xml = xml_bom + ET.tostring(
        xml, encoding="utf-8", xml_declaration=original_xml.removeprefix(bom).startswith(b"<?xml"),
    )
    new_lang = (bom if original_lang.startswith(bom) else b"") + "".join(lines).encode("utf-8")
    verify(root_xml(original_xml), root_xml(new_xml), split_lang(original_lang), split_lang(new_lang))
    for relative, plain in ((TEMPLATE, new_xml), (LANGUAGE, new_lang)):
        destination = args.output / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(zlib.compress(plain, 9))
    (args.output / LANGUAGE).with_name("language.txt.descomprimido").write_bytes(new_lang)
    report = {
        "changed_fields": dict(changed),
        "original_fields": dict(Counter(category for category, _, _, _ in records)),
        "interface_keys": len(labels),
        "untranslated_candidates": dict(unresolved),
        "chinese_remaining": dict(chinese_remaining),
        "unresolved_parts": rejected,
    }
    report_text = json.dumps(report, ensure_ascii=False, indent=2)
    (args.output / "translation-report.json").write_text(report_text, encoding="utf-8")
    counts = {k: v for k, v in report.items() if k.endswith("fields") or k == "interface_keys"}
    print(json.dumps(counts, ensure_ascii=False))
    print(f"Còn {len(unresolved)} giá trị không đổi, bao gồm tên riêng và ký hiệu.", flush=True)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    main()
