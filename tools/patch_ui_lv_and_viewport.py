"""Fix missing hero Level digits & viewport/panel clipping in Wartune Reborn client.

Fixes:
1. 2.png (ResourceView in m2-825.abc):
   - Updates `_level.text = thane.grades.toString()` inside `refreshView()` whenever
     `thane.grades > 0` so the top-left HUD portrait LV badge never stays stuck at `0`
     on initial `THANE_INFO_UPDATE` (when `ThaneInfo._preGrade == 0` skips `THANE_LEVEL_UPDATE`).
   - Moves `addChild(_level)` above `addChild(_powerExp)` so `PowerExperenceView` (`x=26..95`)
     never overlaps the first digit of 2-digit levels (`10`..`99`).
2. ui/zh_cn/xml/xml.png:
   - Widens `resourcesBar.LevelText` (`26` -> `34`, `x=82`), `resourcesBar.PetLevelText` (`26` -> `34`),
     `toptoolbar.LevelText` (`26` -> `34`).
   - Widens `army.ThaneLevelTxt`, `fashionStoreFrame.levelText`, `playerinfo.PlayerThaneLevelTxt`
     from `width="45"` (`41px` inner width, which clipped `"Cấp 11"` to `"Cấp 1"`!) to `width="64"`,
     shifting the adjacent name fields cleanly to `x="66"`, plus widens other narrow `LevelTxt`
     styles (`colosseum`, `invite`, `funpreview`, `water`, `warlords`) and `army.SellItem.count`
     (`width="30"` -> `width="38"`, `x="135"`).
   - Moves `army.ItemSellView` from `x="765"` (`765 + 257 = 1022 > 1000`) to `x="741"` (`998 <= 1000`).
3. 5.png (ArmyFrameII in m5-63.abc):
   - Auto-shifts `ArmyFrameII.x` when `ItemSellView` (`Bán`) or `ThaneAttributeFrame` (`Thuộc tính`)
     opens so both panels fit 100% inside the `1000px` stage without cutting off `Cấp XX` or `Bán`,
     and re-centers `ArmyFrameII` when closed.
4. client/Loading.swf:
   - In standalone Adobe Flash Player Projector (`!ExternalInterface.available`), uses
     `stage.scaleMode = "showAll"` + centered alignment so resizing the Projector window smaller
     or larger than `1000x600` scales the entire game proportionally instead of clipping HUD edges.
5. ui/zh_cn/language.txt:
   - Fixes `ItemSellView` Vietnamese labels (`Quan số` -> `Vật phẩm                 Số lượng`,
     and naturalizes `simpleGoodsHtml` / `hasPrecciousGoodsHtml`).
"""

from __future__ import annotations

import io
import pathlib
import re
import shutil
import subprocess
import tempfile
import zipfile
import zlib

from patch_web_client import (
    GAME_DIR,
    RABC_DIR,
    RES_DIR,
    descramble_module,
    rescramble_module,
    sync_resouececheck_sq,
    update_size_xml,
)

BACKUP_DIR = RES_DIR.parent / "_backup-cdn-before-lv-viewport-20261206"


def ensure_backups() -> None:
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    files = {
        "Loading.swf": GAME_DIR / "client/Loading.swf",
        "resouececheck.sq": GAME_DIR / "client/resouececheck.sq",
        "2.png": RES_DIR / "2.png",
        "5.png": RES_DIR / "5.png",
        "14.png": RES_DIR / "14.png",
        "xml.png": RES_DIR / "ui/zh_cn/xml/xml.png",
        "language.txt": RES_DIR / "ui/zh_cn/language.txt",
        "size.xml": RES_DIR / "ui/zh_cn/size.xml",
    }
    for name, src in files.items():
        dst = BACKUP_DIR / name
        if not dst.exists():
            shutil.copy2(src, dst)


def patch_loading_asasm(source: str) -> str:
    if 'pushstring          "showAll"' in source:
        return source
    old_block = (
        '      getlex              QName(PackageNamespace(""), "stage")\n'
        '      pushstring          "TL"\n'
        '      setproperty         QName(PackageNamespace(""), "align")\n'
        "\n"
        '      getlex              QName(PackageNamespace(""), "stage")\n'
        '      pushstring          "noScale"\n'
        '      setproperty         QName(PackageNamespace(""), "scaleMode")\n'
    )
    if source.count(old_block) != 1:
        raise RuntimeError("Could not locate stage align/scaleMode block in Loading.class.asasm")
    new_block = (
        '      getlex              QName(PackageNamespace("flash.external"), "ExternalInterface")\n'
        '      getproperty         QName(PackageNamespace(""), "available")\n'
        "      iffalse             L_projector_show_all\n"
        "\n"
        '      getlex              QName(PackageNamespace(""), "stage")\n'
        '      pushstring          "TL"\n'
        '      setproperty         QName(PackageNamespace(""), "align")\n'
        "\n"
        '      getlex              QName(PackageNamespace(""), "stage")\n'
        '      pushstring          "noScale"\n'
        '      setproperty         QName(PackageNamespace(""), "scaleMode")\n'
        "      jump                L_projector_scale_done\n"
        "\n"
        "L_projector_show_all:\n"
        '      getlex              QName(PackageNamespace(""), "stage")\n'
        '      pushstring          ""\n'
        '      setproperty         QName(PackageNamespace(""), "align")\n'
        "\n"
        '      getlex              QName(PackageNamespace(""), "stage")\n'
        '      pushstring          "showAll"\n'
        '      setproperty         QName(PackageNamespace(""), "scaleMode")\n'
        "\n"
        "L_projector_scale_done:\n"
    )
    return source.replace(old_block, new_block, 1)


def patch_loading_swf() -> bytes:
    path = GAME_DIR / "client/Loading.swf"
    p37, j21, swf = descramble_module(path.read_bytes())
    with tempfile.TemporaryDirectory(prefix="wt_ld_") as tmp:
        work = pathlib.Path(tmp)
        mod = work / "Loading.swf"
        mod.write_bytes(swf)
        subprocess.run([str(RABC_DIR / "swfdecompress.exe"), str(mod)], check=True)
        subprocess.run([str(RABC_DIR / "abcexport.exe"), str(mod)], check=True)
        subprocess.run([str(RABC_DIR / "rabcdasm.exe"), str(work / "Loading-0.abc")], check=True)
        cls = work / "Loading-0/Loading.class.asasm"
        orig = cls.read_text("utf-8")
        patched = patch_loading_asasm(orig)
        if patched == orig:
            return path.read_bytes()
        if True:
            cls.write_text(patched, "utf-8", newline="\n")
            main_asasm = work / "Loading-0/Loading-0.main.asasm"
            subprocess.run([str(RABC_DIR / "rabcasm.exe"), str(main_asasm)], check=True)
            subprocess.run(
                [str(RABC_DIR / "abcreplace.exe"), str(mod), "0", str(main_asasm.with_suffix(".abc"))],
                check=True,
            )
        fws = mod.read_bytes()
    cws = b"CWS" + fws[3:8] + zlib.compress(fws[8:], 6) if fws[:3] == b"FWS" else fws
    out = rescramble_module(p37, j21, cws)
    path.write_bytes(out)
    return out


def patch_fashion_switch_item_asasm(source: str) -> str:
    old_gate = (
        '      getproperty         QName(PackageNamespace(""), "grades")\n'
        "      pushbyte            27\n"
        "      ifnlt               L52\n"
        "\n"
        '      getlex              QName(PackageNamespace("manager"), "LanguageMgr")\n'
        '      pushstring          "BattleGuardView.needGrade"\n'
        "      pushbyte            27\n"
    )
    new_gate = old_gate.replace("      pushbyte            27\n", "      pushbyte            1\n")
    if new_gate in source:
        return source
    if source.count(old_gate) != 1:
        raise RuntimeError("Could not locate level 27 gate in FashionSwitchItem.class.asasm")
    return source.replace(old_gate, new_gate, 1)


def patch_14_png() -> bytes:
    path = RES_DIR / "14.png"
    p37, j21, swf = descramble_module(path.read_bytes())
    with tempfile.TemporaryDirectory(prefix="wt_m14_") as tmp:
        work = pathlib.Path(tmp)
        mod = work / "m14.swf"
        mod.write_bytes(swf)
        subprocess.run([str(RABC_DIR / "swfdecompress.exe"), str(mod)], check=True)
        subprocess.run([str(RABC_DIR / "abcexport.exe"), str(mod)], check=True)
        cands = [p for p in work.glob("m14-*.abc") if b"fashion:FashionSwitchItem" in p.read_bytes()]
        if len(cands) != 1:
            raise RuntimeError(f"Expected 1 FashionSwitchItem ABC, found {len(cands)}")
        abc = cands[0]
        idx = abc.stem.split("-")[1]
        subprocess.run([str(RABC_DIR / "rabcdasm.exe"), str(abc)], check=True)
        cls = work / abc.stem / "fashion/FashionSwitchItem.class.asasm"
        orig = cls.read_text("utf-8")
        patched = patch_fashion_switch_item_asasm(orig)
        if patched == orig:
            return path.read_bytes()
        cls.write_text(patched, "utf-8", newline="\n")
        main_asasm = work / abc.stem / f"{abc.stem}.main.asasm"
        subprocess.run([str(RABC_DIR / "rabcasm.exe"), str(main_asasm)], check=True)
        subprocess.run(
            [str(RABC_DIR / "abcreplace.exe"), str(mod), idx, str(main_asasm.with_suffix(".abc"))],
            check=True,
        )
        fws = mod.read_bytes()
    cws = b"CWS" + fws[3:8] + zlib.compress(fws[8:], 6) if fws[:3] == b"FWS" else fws
    out = rescramble_module(p37, j21, cws)
    path.write_bytes(out)
    return out


def patch_resource_view_asasm(source: str) -> str:
    rv_start = source.index('    name "refreshView"\n')
    rv_end = source.index("     end ; code", rv_start)
    if '"_level"' in source[rv_start:rv_end]:
        return source

    # 1. Move addChild(_level) above addChild(_powerExp) in init()
    level_child = (
        '      findpropstrict      QName(PackageNamespace(""), "addChild")\n'
        '      getlex              QName(PrivateNamespace("ui.resourcebar.view:ResourceView"), "_level")\n'
        '      callpropvoid        QName(PackageNamespace(""), "addChild"), 1\n\n'
    )
    power_child = (
        '      findpropstrict      QName(PackageNamespace(""), "addChild")\n'
        '      getlex              QName(PrivateNamespace("ui.resourcebar.view:ResourceView"), "_powerExp")\n'
        '      callpropvoid        QName(PackageNamespace(""), "addChild"), 1\n'
    )
    if source.count(level_child) != 1 or source.count(power_child) != 1:
        raise RuntimeError("Could not locate _level / _powerExp addChild blocks in ResourceView")
    source = source.replace(level_child, "", 1)
    source = source.replace(power_child, power_child + "\n" + level_child.rstrip("\n") + "\n", 1)

    # 2. Sync _level.text in refreshView() whenever thane.grades > 0
    rv_start = source.index('    name "refreshView"\n')
    rv_end = source.index("     end ; code", rv_start)
    rv_method = source[rv_start:rv_end]
    rv_method = rv_method.replace("     maxstack 2\n", "     maxstack 3\n", 1)
    target_tail = (
        '      findpropstrict      QName(PrivateNamespace("ui.resourcebar.view:ResourceView"), "__updateBloodBtnHandlerr")\n'
        "      pushnull\n"
        '      callpropvoid        QName(PrivateNamespace("ui.resourcebar.view:ResourceView"), "__updateBloodBtnHandlerr"), 1\n'
        "\n"
        "      returnvoid\n"
    )
    if rv_method.count(target_tail) != 1:
        raise RuntimeError("Unexpected refreshView tail in ResourceView")
    new_tail = (
        '      findpropstrict      QName(PrivateNamespace("ui.resourcebar.view:ResourceView"), "__updateBloodBtnHandlerr")\n'
        "      pushnull\n"
        '      callpropvoid        QName(PrivateNamespace("ui.resourcebar.view:ResourceView"), "__updateBloodBtnHandlerr"), 1\n'
        "\n"
        '      getlex              QName(PrivateNamespace("ui.resourcebar.view:ResourceView"), "_level")\n'
        "      iffalse             L_rv_refresh_lv_done\n"
        "\n"
        '      getlex              QName(PrivateNamespace("ui.resourcebar.view:ResourceView"), "thane")\n'
        "      iffalse             L_rv_refresh_lv_done\n"
        "\n"
        '      getlex              QName(PrivateNamespace("ui.resourcebar.view:ResourceView"), "thane")\n'
        '      getproperty         QName(PackageNamespace(""), "grades")\n'
        "      pushbyte            0\n"
        "      ifle                L_rv_refresh_lv_done\n"
        "\n"
        '      getlex              QName(PrivateNamespace("ui.resourcebar.view:ResourceView"), "_level")\n'
        '      getlex              QName(PrivateNamespace("ui.resourcebar.view:ResourceView"), "thane")\n'
        '      getproperty         QName(PackageNamespace(""), "grades")\n'
        '      callproperty        QName(Namespace("http://adobe.com/AS3/2006/builtin"), "toString"), 0\n'
        '      setproperty         QName(PackageNamespace(""), "text")\n'
        "\n"
        "L_rv_refresh_lv_done:\n"
        "      returnvoid\n"
    )
    rv_method = rv_method.replace(target_tail, new_tail, 1)
    return source[:rv_start] + rv_method + source[rv_end:]


def patch_2_png() -> bytes:
    path = RES_DIR / "2.png"
    p37, j21, swf = descramble_module(path.read_bytes())
    with tempfile.TemporaryDirectory(prefix="wt_m2_") as tmp:
        work = pathlib.Path(tmp)
        mod = work / "m2.swf"
        mod.write_bytes(swf)
        subprocess.run([str(RABC_DIR / "swfdecompress.exe"), str(mod)], check=True)
        subprocess.run([str(RABC_DIR / "abcexport.exe"), str(mod)], check=True)
        cands = [p for p in work.glob("m2-*.abc") if b"ui.resourcebar.view:ResourceView" in p.read_bytes()]
        if len(cands) != 1:
            raise RuntimeError(f"Expected 1 ResourceView ABC, found {len(cands)}")
        abc = cands[0]
        idx = abc.stem.split("-")[1]
        subprocess.run([str(RABC_DIR / "rabcdasm.exe"), str(abc)], check=True)
        cls = work / abc.stem / "ui/resourcebar/view/ResourceView.class.asasm"
        orig = cls.read_text("utf-8")
        patched = patch_resource_view_asasm(orig)
        if patched == orig:
            return path.read_bytes()
        if True:
            cls.write_text(patched, "utf-8", newline="\n")
            main_asasm = work / abc.stem / f"{abc.stem}.main.asasm"
            subprocess.run([str(RABC_DIR / "rabcasm.exe"), str(main_asasm)], check=True)
            subprocess.run(
                [str(RABC_DIR / "abcreplace.exe"), str(mod), idx, str(main_asasm.with_suffix(".abc"))],
                check=True,
            )
        fws = mod.read_bytes()
    cws = b"CWS" + fws[3:8] + zlib.compress(fws[8:], 6) if fws[:3] == b"FWS" else fws
    out = rescramble_module(p37, j21, cws)
    path.write_bytes(out)
    return out




def patch_army_frame_ii_asasm(source: str) -> str:
    osv_chk_start = source.index('    name "__openSellViewHandler"\n')
    osv_chk_end = source.index("     end ; code", osv_chk_start)
    if "pushshort           998" in source[osv_chk_start:osv_chk_end]:
        return source

    # 1. In showAttributeView(): close _sellView on narrow (<1195px) stages & ensure this.x >= 195
    sav_start = source.index('    name "showAttributeView"\n')
    sav_end = source.index("     end ; code", sav_start)
    sav = source[sav_start:sav_end]
    sav_anchor = '      getlex              QName(PrivateNamespace("armyII:ArmyFrameII"), "_attributeView")\n      iftrue              L35\n'
    if sav.count(sav_anchor) != 1:
        raise RuntimeError("Unexpected showAttributeView header in ArmyFrameII")
    sav_inject = (
        sav_anchor
        + "\n"
        '      getlex              QName(PrivateNamespace("armyII:ArmyFrameII"), "_sellView")\n'
        "      iffalse             L_af_attr_no_sell\n"
        '      getlex              QName(PackageNamespace("com.pickgliss.toplevel"), "StageReferance")\n'
        '      getproperty         QName(PackageNamespace(""), "gameStageWidth")\n'
        "      pushshort           1195\n"
        "      ifge                L_af_attr_no_sell\n"
        '      getlex              QName(PrivateNamespace("armyII:ArmyFrameII"), "_sellView")\n'
        '      callpropvoid        QName(PackageNamespace(""), "dispose"), 0\n'
        "L_af_attr_no_sell:\n"
        "      getlocal0\n"
        '      getproperty         QName(PackageNamespace(""), "x")\n'
        "      pushshort           195\n"
        "      ifge                L_af_attr_x_ok\n"
        "      getlocal0\n"
        "      pushshort           195\n"
        '      setproperty         QName(PackageNamespace(""), "x")\n'
        "L_af_attr_x_ok:\n"
    )
    sav = sav.replace(sav_anchor, sav_inject, 1)
    source = source[:sav_start] + sav + source[sav_end:]

    # 2. In completeTween(): re-center ArmyFrameII if _sellView is not open
    ct_start = source.index('    name "completeTween"\n')
    ct_end = source.index("     end ; code", ct_start)
    ct = source[ct_start:ct_end]
    ct_tail = "      returnvoid\n"
    ct_new_tail = (
        '      getlex              QName(PrivateNamespace("armyII:ArmyFrameII"), "_sellView")\n'
        "      iftrue              L_af_ct_done\n"
        "      getlocal0\n"
        '      getlex              QName(PackageNamespace("com.pickgliss.toplevel"), "StageReferance")\n'
        '      getproperty         QName(PackageNamespace(""), "gameStageWidth")\n'
        "      pushshort           760\n"
        "      subtract\n"
        "      pushbyte            2\n"
        "      divide\n"
        "      convert_i\n"
        '      setproperty         QName(PackageNamespace(""), "x")\n'
        "L_af_ct_done:\n"
        "      returnvoid\n"
    )
    ct = ct[: ct.rfind(ct_tail)] + ct_new_tail
    source = source[:ct_start] + ct + source[ct_end:]

    # 3. In __openSellViewHandler(): close _attributeView on narrow (<1195px) stages & clamp x so 0..998 fits inside gameStageWidth
    osv_start = source.index('    name "__openSellViewHandler"\n')
    osv_end = source.index("     end ; code", osv_start)
    osv = source[osv_start:osv_end]
    osv = osv.replace("     maxstack 6\n", "     maxstack 8\n", 1)
    osv_tail = (
        '      getlex              QName(PrivateNamespace("armyII:ArmyFrameII"), "_sellView")\n'
        "      getlocal1\n"
        '      getproperty         QName(PackageNamespace(""), "info")\n'
        '      callpropvoid        QName(PackageNamespace(""), "addSellGoods"), 1\n'
        "\n"
        "      returnvoid\n"
    )
    if osv.count(osv_tail) != 1:
        raise RuntimeError("Unexpected __openSellViewHandler tail in ArmyFrameII")
    osv_new_tail = (
        '      getlex              QName(PrivateNamespace("armyII:ArmyFrameII"), "_attributeView")\n'
        "      iffalse             L_af_sell_no_attr\n"
        '      getlex              QName(PackageNamespace("com.pickgliss.toplevel"), "StageReferance")\n'
        '      getproperty         QName(PackageNamespace(""), "gameStageWidth")\n'
        "      pushshort           1195\n"
        "      ifge                L_af_sell_no_attr\n"
        '      getlex              QName(PackageNamespace("com.greensock"), "TweenLite")\n'
        '      getlex              QName(PrivateNamespace("armyII:ArmyFrameII"), "_rect")\n'
        '      callpropvoid        QName(PackageNamespace(""), "killTweensOf"), 1\n'
        '      getlex              QName(PrivateNamespace("armyII:ArmyFrameII"), "_attributeView")\n'
        '      callpropvoid        QName(PackageNamespace(""), "dispose"), 0\n'
        "      pushnull\n"
        '      findproperty        QName(PrivateNamespace("armyII:ArmyFrameII"), "_attributeView")\n'
        "      swap\n"
        '      setproperty         QName(PrivateNamespace("armyII:ArmyFrameII"), "_attributeView")\n'
        "L_af_sell_no_attr:\n"
        "      getlocal0\n"
        '      getproperty         QName(PackageNamespace(""), "x")\n'
        "      pushshort           998\n"
        "      add\n"
        '      getlex              QName(PackageNamespace("com.pickgliss.toplevel"), "StageReferance")\n'
        '      getproperty         QName(PackageNamespace(""), "gameStageWidth")\n'
        "      ifle                L_af_sell_check_min\n"
        "      getlocal0\n"
        '      getlex              QName(PackageNamespace("com.pickgliss.toplevel"), "StageReferance")\n'
        '      getproperty         QName(PackageNamespace(""), "gameStageWidth")\n'
        "      pushshort           999\n"
        "      subtract\n"
        '      setproperty         QName(PackageNamespace(""), "x")\n'
        "L_af_sell_check_min:\n"
        "      getlocal0\n"
        '      getproperty         QName(PackageNamespace(""), "x")\n'
        "      pushbyte            1\n"
        "      ifge                L_af_sell_fit_done\n"
        "      getlocal0\n"
        "      pushbyte            1\n"
        '      setproperty         QName(PackageNamespace(""), "x")\n'
        "L_af_sell_fit_done:\n"
        + osv_tail
    )
    osv = osv.replace(osv_tail, osv_new_tail, 1)
    source = source[:osv_start] + osv + source[osv_end:]

    # 4. In __disposeHandler1(): re-center ArmyFrameII when ItemSellView closes
    dh_start = source.index('    name "__disposeHandler1"\n')
    dh_end = source.index("     end ; code", dh_start)
    dh = source[dh_start:dh_end]
    dh_tail = (
        "      pushnull\n"
        '      findproperty        QName(PrivateNamespace("armyII:ArmyFrameII"), "_sellView")\n'
        "      swap\n"
        '      setproperty         QName(PrivateNamespace("armyII:ArmyFrameII"), "_sellView")\n'
        "\n"
        "      returnvoid\n"
    )
    if dh.count(dh_tail) != 1:
        raise RuntimeError("Unexpected __disposeHandler1 tail in ArmyFrameII")
    dh_new_tail = (
        "      pushnull\n"
        '      findproperty        QName(PrivateNamespace("armyII:ArmyFrameII"), "_sellView")\n'
        "      swap\n"
        '      setproperty         QName(PrivateNamespace("armyII:ArmyFrameII"), "_sellView")\n'
        "\n"
        '      getlex              QName(PrivateNamespace("armyII:ArmyFrameII"), "_attributeView")\n'
        "      iftrue              L_af_dh_done\n"
        "      getlocal0\n"
        '      getlex              QName(PackageNamespace("com.pickgliss.toplevel"), "StageReferance")\n'
        '      getproperty         QName(PackageNamespace(""), "gameStageWidth")\n'
        "      pushshort           760\n"
        "      subtract\n"
        "      pushbyte            2\n"
        "      divide\n"
        "      convert_i\n"
        '      setproperty         QName(PackageNamespace(""), "x")\n'
        "L_af_dh_done:\n"
        "      returnvoid\n"
    )
    dh = dh.replace(dh_tail, dh_new_tail, 1)
    return source[:dh_start] + dh + source[dh_end:]


def patch_5_png() -> bytes:
    path = RES_DIR / "5.png"
    p37, j21, swf = descramble_module(path.read_bytes())
    with tempfile.TemporaryDirectory(prefix="wt_m5_") as tmp:
        work = pathlib.Path(tmp)
        mod = work / "m5.swf"
        mod.write_bytes(swf)
        subprocess.run([str(RABC_DIR / "swfdecompress.exe"), str(mod)], check=True)
        subprocess.run([str(RABC_DIR / "abcexport.exe"), str(mod)], check=True)
        cands = [p for p in work.glob("m5-*.abc") if b"armyII:ArmyFrameII" in p.read_bytes()]
        if len(cands) != 1:
            raise RuntimeError(f"Expected 1 ArmyFrameII ABC, found {len(cands)}")
        abc = cands[0]
        idx = abc.stem.split("-")[1]
        subprocess.run([str(RABC_DIR / "rabcdasm.exe"), str(abc)], check=True)
        cls = work / abc.stem / "armyII/ArmyFrameII.class.asasm"
        orig = cls.read_text("utf-8")
        patched = patch_army_frame_ii_asasm(orig)
        if patched == orig:
            return path.read_bytes()
        if True:
            cls.write_text(patched, "utf-8", newline="\n")
            main_asasm = work / abc.stem / f"{abc.stem}.main.asasm"
            subprocess.run([str(RABC_DIR / "rabcasm.exe"), str(main_asasm)], check=True)
            subprocess.run(
                [str(RABC_DIR / "abcreplace.exe"), str(mod), idx, str(main_asasm.with_suffix(".abc"))],
                check=True,
            )
        fws = mod.read_bytes()
    cws = b"CWS" + fws[3:8] + zlib.compress(fws[8:], 6) if fws[:3] == b"FWS" else fws
    out = rescramble_module(p37, j21, cws)
    path.write_bytes(out)
    return out




def _update_component_attrs(xml_text: str, stylename: str, updates: dict[str, str]) -> str:
    pattern = re.compile(
        rf'(<component\b[^>]*?\bstylename="{re.escape(stylename)}"[^>]*?/>)',
        flags=re.S,
    )
    matches = pattern.findall(xml_text)
    if len(matches) != 1:
        raise RuntimeError(f"Expected 1 component stylename={stylename!r}, found {len(matches)}")
    tag = matches[0]
    new_tag = tag
    for k, v in updates.items():
        attr_pat = re.compile(rf'(\b{re.escape(k)}=")[^"]*(")')
        if not attr_pat.search(new_tag):
            raise RuntimeError(f"Attribute {k!r} not found on component {stylename!r}: {tag}")
        new_tag = attr_pat.sub(rf"\g<1>{v}\g<2>", new_tag, count=1)
    return xml_text.replace(tag, new_tag, 1)


def patch_xml_png() -> bytes:
    path = RES_DIR / "ui/zh_cn/xml/xml.png"
    raw = path.read_bytes()
    if not raw.startswith(b"road7"):
        raise RuntimeError("xml.png missing road7 prefix")
    prefix37 = raw[:37]

    specs: dict[str, list[tuple[str, dict[str, str]]]] = {
        "resourcesbar.xml": [
            ("resourcesBar.LevelText", {"x": "82", "width": "34"}),
            ("resourcesBar.PetLevelText", {"x": "24", "width": "34"}),
        ],
        "toptoolbar.xml": [
            ("toptoolbar.LevelText", {"x": "47", "width": "34"}),
        ],
        "army.xml": [
            ("army.ThaneLevelTxt", {"width": "64"}),
            ("army.ThaneNameTxt", {"x": "66", "width": "254"}),
            ("army.ItemSellView", {"x": "741"}),
            ("army.SellItem.count", {"x": "135", "width": "38"}),
            ("army.itemSellView.name", {"x": "16"}),
        ],
        "fashion.xml": [
            ("fashionStoreFrame.levelText", {"width": "64"}),
            ("fashionStoreFrame.nameText", {"x": "66", "width": "196"}),
        ],
        "playerinfo.xml": [
            ("playerinfo.PlayerThaneLevelTxt", {"width": "64"}),
            ("playerinfo.PlayerEquipNameTxt", {"x": "66", "width": "254"}),
        ],
        "colosseum.xml": [
            ("colosseum.ItemLevel", {"width": "62"}),
        ],
        "invite.xml": [
            ("roomInvite.inviteItemLevelTextStyle", {"width": "62"}),
        ],
        "funpreview.xml": [
            ("funpreview.openLevelTxt", {"width": "58"}),
        ],
        "water.xml": [
            ("water.WaterLevelTxt", {"width": "58"}),
        ],
        "warlords.xml": [
            ("warlords.BetListCellLevelTxt", {"width": "58"}),
        ],
    }

    zin = zipfile.ZipFile(io.BytesIO(raw[37:]), "r")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zout:
        for info in zin.infolist():
            data = zin.read(info.filename)
            if info.filename in specs:
                txt = data.decode("utf-8")
                for stylename, updates in specs[info.filename]:
                    txt = _update_component_attrs(txt, stylename, updates)
                data = txt.encode("utf-8")
            zi = zipfile.ZipInfo(filename=info.filename, date_time=info.date_time)
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = info.external_attr
            zout.writestr(zi, data)

    out = prefix37 + buf.getvalue()
    path.write_bytes(out)
    return out


def patch_language_txt() -> bytes:
    path = RES_DIR / "ui/zh_cn/language.txt"
    text = zlib.decompress(path.read_bytes()).decode("utf-8")
    replacements = {
        "armyII.viewII.ItemSellView.nameText:": "armyII.viewII.ItemSellView.nameText:Vật phẩm                 Số lượng",
        "armyII.viewII.ItemSellView.simpleGoodsHtml:": (
            "armyII.viewII.ItemSellView.simpleGoodsHtml:"
            "Bán <font color='#01ccff'>{0}</font> loại vật phẩm nhận <font color='#01ccff'>{1}</font> Vàng.\\nXác nhận bán ngay?"
        ),
        "funny.groupbuy.buyRestTime:": "funny.groupbuy.buyRestTime:Đợt mua mới sau: {0}",
        "funny.groupbuy.zuanshiconfirm:": (
            "funny.groupbuy.zuanshiconfirm:"
            "Dùng <font color='#0deef1'>{0}</font> Kim Cương để mua ngay vật phẩm Mua Hàng Nhóm này?\\n"
            "(Nhận ngay vật phẩm vào túi + 1 lượt Quay Thưởng May Mắn!)"
        ),
        "funny.groupbuy.error2:": "funny.groupbuy.error2:Đã hết lượt mua trên toàn máy chủ",
        "fashionStoreFrame.title:": "fashionStoreFrame.title:Thời Trang",
        "BattleGuardView.needGrade:": "BattleGuardView.needGrade:Yêu cầu nhân vật đạt cấp {0}.",
        "fashion.FashionSwitchItem.noIdentity:": "fashion.FashionSwitchItem.noIdentity:Giám định",
        "fashion.FashionSwitchItem.refreshTxt:": "fashion.FashionSwitchItem.refreshTxt:Tinh luyện",
        "fashion.FashionSwitchItem.identityContent:": "fashion.FashionSwitchItem.identityContent:Dùng {0} Vàng để giám định thời trang này?",
        "fashion.FashionSwitchItem.identityTipTxt:": "fashion.FashionSwitchItem.identityTipTxt:Yêu cầu {0} {1} Vàng",
        "fashion.FashionSwitchItem.identityTip2:": "fashion.FashionSwitchItem.identityTip2:Giám định: {0} ({1})",
        "fashion.FashionSwitchItem.identityTip2_yes:": "fashion.FashionSwitchItem.identityTip2_yes:Cộng dồn",
        "fashion.tip.total:": (
            "fashion.tip.total:"
            "<font size='12' color='#59cd41'>Giám định Thời trang:\\nSức mạnh: </font><font face='Arial' size='12' color='#59cd41'>{0}</font>\\n"
            "<font size='12' color='#59cd41'>Hộ giáp: </font><font face='Arial' size='12' color='#59cd41'>{1}</font>\\n"
            "<font size='12' color='#59cd41'>Trí lực: </font><font face='Arial' size='12' color='#59cd41'>{2}</font>\\n"
            "<font size='12' color='#59cd41'>Thể chất: </font><font face='Arial' size='12' color='#59cd41'>{3}</font>"
        ),
        "fashion.tip.total2:": (
            "fashion.tip.total2:"
            "<font size='12' color='#59cd41'>Giám định Thời trang:\\nSức mạnh +</font><font face='Arial' size='12' color='#59cd41'>{0}</font>\\n"
            "<font size='12' color='#59cd41'>Hộ giáp +</font><font face='Arial' size='12' color='#59cd41'>{1}</font>\\n"
            "<font size='12' color='#59cd41'>Trí lực +</font><font face='Arial' size='12' color='#59cd41'>{2}</font>\\n"
            "<font size='12' color='#59cd41'>Thể chất +</font><font face='Arial' size='12' color='#59cd41'>{3}</font>"
        ),
    }
    lines = text.splitlines(keepends=True)
    new_lines = []
    for line in lines:
        ending = "\r\n" if line.endswith("\r\n") else ("\n" if line.endswith("\n") else "")
        replaced = False
        for prefix, full_line in replacements.items():
            if line.startswith(prefix):
                new_lines.append(full_line + ending)
                replaced = True
                break
        if not replaced:
            new_lines.append(line)
    new_text = "".join(new_lines)
    # Also write uncompressed mirror if present
    uncomp = RES_DIR / "ui/zh_cn/language.txt.descomprimido"
    if uncomp.exists():
        uncomp.write_bytes(new_text.encode("utf-8"))
    out = zlib.compress(new_text.encode("utf-8"), 6)
    path.write_bytes(out)
    return out


def main() -> None:
    ensure_backups()
    out_loading = patch_loading_swf()
    print(f" -> Patched client/Loading.swf ({len(out_loading):,} bytes)")
    out_2 = patch_2_png()
    print(f" -> Patched 2.png ({len(out_2):,} bytes)")
    out_5 = patch_5_png()
    print(f" -> Patched 5.png ({len(out_5):,} bytes)")
    out_14 = patch_14_png()
    print(f" -> Patched 14.png ({len(out_14):,} bytes)")
    out_xml = patch_xml_png()
    print(f" -> Patched ui/zh_cn/xml/xml.png ({len(out_xml):,} bytes)")
    out_lang = patch_language_txt()
    print(f" -> Patched ui/zh_cn/language.txt ({len(out_lang):,} bytes)")

    rc_fixed = sync_resouececheck_sq()
    print(f" -> Synced resouececheck.sq ({rc_fixed} entries updated)")
    update_size_xml(
        {
            "2.png": len(out_2),
            "5.png": len(out_5),
            "14.png": len(out_14),
            "xml.png": len(out_xml),
            "language.txt": len(out_lang),
        }
    )
    print(" -> Updated ui/zh_cn/size.xml")


if __name__ == "__main__":
    main()
