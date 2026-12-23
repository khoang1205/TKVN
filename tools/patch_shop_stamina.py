"""Add Stamina Potions to ShopTempInfos (Area 5 & 6) and fix Vietnamese names in CDN tempinfos.xml."""

from __future__ import annotations

from pathlib import Path
import re
import zlib

from wartune_server.templates.repository import GameTemplates

SRV_TPL = Path(r"D:\GAME\wartune-reborn-emulator\data\templates\tempinfos.xml")
CDN_TPL = Path(r"D:\GAME\Wartune Reborn CDN (English v1.20261101)\s134-bmclas-sq.7road.net\xml\tempinfos.xml")

NEW_SHOP_ROWS = """    <ShopTempInfo Id="202871" ShopType="1" Area="5" ItemId="2030503" Point="0" GiftToken="50" Gold="0" ConsortiaOffer="0" Honor="0" NeedGrades="0" MazeCoin="0" MazeLayers="0" MazeLayers2="0" NeedConsortiaLevels="0" NeedMinVip="0" VIP0Count="-1" VIP1Count="-1" VIP2Count="-1" VIP3Count="-1" VIP4Count="-1" VIP5Count="-1" VIP6Count="-1" FirstPrice="0" Discount="0" Price="0" Sort="0" IsHot="true" Labels="1" ValidDate="0" NeedGeste="0" Rands="0" Score="0" LordsScore="0" NeedItem="0" MineScore="0" NeedMinGrade="0" NeedMaxGrade="0" CrossGuildScore="0" />
    <ShopTempInfo Id="202872" ShopType="1" Area="5" ItemId="2030502" Point="0" GiftToken="20" Gold="0" ConsortiaOffer="0" Honor="0" NeedGrades="0" MazeCoin="0" MazeLayers="0" MazeLayers2="0" NeedConsortiaLevels="0" NeedMinVip="0" VIP0Count="-1" VIP1Count="-1" VIP2Count="-1" VIP3Count="-1" VIP4Count="-1" VIP5Count="-1" VIP6Count="-1" FirstPrice="0" Discount="0" Price="0" Sort="0" IsHot="true" Labels="1" ValidDate="0" NeedGeste="0" Rands="0" Score="0" LordsScore="0" NeedItem="0" MineScore="0" NeedMinGrade="0" NeedMaxGrade="0" CrossGuildScore="0" />
    <ShopTempInfo Id="202873" ShopType="1" Area="6" ItemId="2030503" Point="0" GiftToken="50" Gold="0" ConsortiaOffer="0" Honor="0" NeedGrades="0" MazeCoin="0" MazeLayers="0" MazeLayers2="0" NeedConsortiaLevels="0" NeedMinVip="0" VIP0Count="-1" VIP1Count="-1" VIP2Count="-1" VIP3Count="-1" VIP4Count="-1" VIP5Count="-1" VIP6Count="-1" FirstPrice="0" Discount="0" Price="0" Sort="0" IsHot="true" Labels="1" ValidDate="0" NeedGeste="0" Rands="0" Score="0" LordsScore="0" NeedItem="0" MineScore="0" NeedMinGrade="0" NeedMaxGrade="0" CrossGuildScore="0" />
    <ShopTempInfo Id="202874" ShopType="1" Area="6" ItemId="2030502" Point="0" GiftToken="20" Gold="0" ConsortiaOffer="0" Honor="0" NeedGrades="0" MazeCoin="0" MazeLayers="0" MazeLayers2="0" NeedConsortiaLevels="0" NeedMinVip="0" VIP0Count="-1" VIP1Count="-1" VIP2Count="-1" VIP3Count="-1" VIP4Count="-1" VIP5Count="-1" VIP6Count="-1" FirstPrice="0" Discount="0" Price="0" Sort="0" IsHot="true" Labels="1" ValidDate="0" NeedGeste="0" Rands="0" Score="0" LordsScore="0" NeedItem="0" MineScore="0" NeedMinGrade="0" NeedMaxGrade="0" CrossGuildScore="0" />
"""

VI_STAMINA = {
    "2030500": ("Bình Thể Lực Nhỏ", "Sử dụng hồi 5 điểm Thể Lực."),
    "2030501": ("Bình Thể Lực Vừa", "Sử dụng hồi 10 điểm Thể Lực."),
    "2030502": ("Bình Thể Lực Lớn", "Sử dụng hồi 20 điểm Thể Lực."),
    "2030503": ("Bình Thể Lực Siêu Cấp", "Sử dụng hồi 50 điểm Thể Lực."),
}


def patch_file(path: Path, localize_vi: bool) -> None:
    raw = path.read_bytes()
    is_zlib = raw[:1] == b"\x78"
    txt = (zlib.decompress(raw) if is_zlib else raw).decode("utf-8")

    if localize_vi:
        for tid, (vi_name, vi_desc) in VI_STAMINA.items():
            pattern = re.compile(rf'(<ItemTempInfo\b[^>]*\bTemplateId="{tid}"[^>]*/>)')

            def _repl(m: re.Match[str], nm: str = vi_name, ds: str = vi_desc) -> str:
                tag = m.group(1)
                tag = re.sub(r'\bTemplateName="[^"]*"', f'TemplateName="{nm}"', tag)
                tag = re.sub(r'\bDescription="[^"]*"', f'Description="{ds}"', tag)
                return tag

            txt, n = pattern.subn(_repl, txt, count=1)
            assert n == 1, f"Did not find ItemTempInfo {tid} in {path}"

    if 'Id="202871"' not in txt:
        assert "  </ShopTempInfos>" in txt
        txt = txt.replace("  </ShopTempInfos>", NEW_SHOP_ROWS + "  </ShopTempInfos>", 1)

    out_bytes = zlib.compress(txt.encode("utf-8"), 6) if is_zlib else txt.encode("utf-8")
    tpl = GameTemplates.parse(out_bytes)
    assert tpl.get("ShopTempInfos", 202871, key="Id") is not None
    assert tpl.get("ShopTempInfos", 202873, key="Id") is not None
    path.write_bytes(out_bytes)
    print(f"Patched {path} ({len(out_bytes)} bytes), ShopTempInfos={len(tpl.rows('ShopTempInfos'))}")


if __name__ == "__main__":
    patch_file(SRV_TPL, localize_vi=False)
    patch_file(CDN_TPL, localize_vi=True)
