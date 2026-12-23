"""Enable level-5 clicks on unowned mines while the introductory mine quest is active."""

from __future__ import annotations

import pathlib
import re
import shutil
import subprocess
import tempfile
import zlib

from patch_web_client import RABC_DIR, RES_DIR, descramble_module, rescramble_module, update_size_xml

CLASS_PATH = "map/outercity/view/mapphysics/MapPhysicsField.class.asasm"
CASTLE_CLASS_PATH = "map/outercity/view/mapphysics/MapPhysicsCastle.class.asasm"
CASTLE_GATE = (
    '      getlex              QName(PackageNamespace("yishi.manager"), "ArmyManager")\n'
    '      getproperty         QName(PackageNamespace(""), "instance")\n'
    '      getproperty         QName(PackageNamespace(""), "thane")\n'
    '      getproperty         QName(PackageNamespace(""), "grades")\n'
    "      pushbyte            8\n"
    "      lessthan\n"
)
CASTLE_PATCHED = CASTLE_GATE.replace("      pushbyte            8\n", "      pushbyte            5\n", 1)
GATE = re.compile(
    r'(?P<grade>      getlex +QName\(PackageNamespace\("yishi.manager"\), "ArmyManager"\)\n'
    r'      getproperty +QName\(PackageNamespace\(""\), "instance"\)\n'
    r'      getproperty +QName\(PackageNamespace\(""\), "thane"\)\n'
    r'      getproperty +QName\(PackageNamespace\(""\), "grades"\)\n)'
    r"      pushbyte +6\n      ifnge +(?P<reject>L\d+)\n"
)
LABEL = "L_mine_quest_gate_allowed"


def patch_field_click(source: str) -> str:
    start = source.index('    name "mouseClickHandler"\n')
    end = source.index("     end ; code", start)
    method = source[start:end]
    if all(f'"{name}"' in method for name in ("getTaskByID", "hasTask", "condition1")):
        return source
    gate = GATE.search(method)
    if method.count("     localcount 5\n") != 1 or gate is None or len(GATE.findall(method)) != 1:
        raise RuntimeError("MapPhysicsField.mouseClickHandler uses an unknown level gate")

    reject = gate["reject"]
    early_click = f"""{gate["grade"]}      pushbyte            6
      ifge                {LABEL}
{gate["grade"]}      pushbyte            5
      ifne                {reject}
      getlex              QName(PackageNamespace(""), "info")
      getproperty         QName(PackageNamespace(""), "info")
      getproperty         QName(PackageNamespace(""), "occupyPlayerId")
      iftrue              {reject}

      getlex              QName(PackageNamespace("yishi.manager"), "TaskManage")
      getproperty         QName(PackageNamespace(""), "instance")
      pushbyte            60
      callproperty        QName(PackageNamespace(""), "getTaskByID"), 1
      setlocal            5
      getlocal            5
      iffalse             {reject}
      getlex              QName(PackageNamespace("yishi.manager"), "TaskManage")
      getproperty         QName(PackageNamespace(""), "instance")
      getproperty         QName(PackageNamespace(""), "cate")
      getlocal            5
      callproperty        QName(PackageNamespace(""), "hasTask"), 1
      iffalse             {reject}
      getlocal            5
      getproperty         QName(PackageNamespace(""), "taskInfo")
      setlocal            5
      getlocal            5
      iffalse             {reject}
      getlocal            5
      getproperty         QName(PackageNamespace(""), "condition1")
      pushbyte            2
      ifge                {reject}
{LABEL}:
"""
    method = method[: gate.start()] + early_click + method[gate.end() :]
    return source[:start] + method.replace("     localcount 5\n", "     localcount 6\n", 1) + source[end:]


def patch_castle_click(source: str) -> str:
    start = source.index('    name "mouseClickHandler"\n')
    end = source.index("     end ; code", start)
    method = source[start:end]
    if CASTLE_PATCHED in method:
        return source
    if method.count(CASTLE_GATE) != 1:
        raise RuntimeError("MapPhysicsCastle.mouseClickHandler uses an unknown level gate")
    method = method.replace(CASTLE_GATE, CASTLE_PATCHED, 1)
    return source[:start] + method + source[end:]


def _patch_single_abc(work: pathlib.Path, module: pathlib.Path, symbol: bytes, rel_path: str, fn) -> bool:
    candidates = [
        path
        for path in work.glob("m3-*.abc")
        if symbol in path.read_bytes()
    ]
    matched = []
    for cand in candidates:
        subprocess.run([str(RABC_DIR / "rabcdasm.exe"), str(cand)], check=True)
        target = cand.with_suffix("") / rel_path
        if target.exists():
            matched.append((cand, target))
    if len(matched) != 1:
        raise RuntimeError(f"Could not identify single ABC for {rel_path}")
    abc, field = matched[0]
    source = field.read_text("utf-8")
    patched = fn(source)
    if patched == source:
        return False
    field.write_text(patched, "utf-8", newline="\n")
    main = abc.with_suffix("") / f"{abc.stem}.main.asasm"
    subprocess.run([str(RABC_DIR / "rabcasm.exe"), str(main)], check=True)
    idx = abc.stem.split("-")[1]
    subprocess.run([str(RABC_DIR / "abcreplace.exe"), str(module), idx, str(main.with_suffix(".abc"))], check=True)
    return True


def build_mine_module(original: bytes) -> bytes:
    prefix, junk, swf = descramble_module(original)
    with tempfile.TemporaryDirectory() as temp:
        work = pathlib.Path(temp)
        module = work / "m3.swf"
        module.write_bytes(swf)
        subprocess.run([str(RABC_DIR / "swfdecompress.exe"), str(module)], check=True)
        subprocess.run([str(RABC_DIR / "abcexport.exe"), str(module)], check=True)
        c1 = _patch_single_abc(
            work, module, b"map.outercity.view.mapphysics:MapPhysicsField", CLASS_PATH, patch_field_click
        )
        c2 = _patch_single_abc(
            work, module, b"map.outercity.view.mapphysics:MapPhysicsCastle", CASTLE_CLASS_PATH, patch_castle_click
        )
        if not (c1 or c2):
            return original
        swf = module.read_bytes()
    if swf.startswith(b"FWS"):
        swf = b"CWS" + swf[3:8] + zlib.compress(swf[8:], 6)
    return rescramble_module(prefix, junk, swf)


def main() -> None:
    asset = RES_DIR / "3.png"
    original = asset.read_bytes()
    patched = build_mine_module(original)
    if patched == original:
        return
    backup = RES_DIR.parent / "_backup-cdn-before-gold-mine-click"
    backup.mkdir(exist_ok=True)
    for item in (asset, RES_DIR / "ui/zh_cn/size.xml"):
        dest = backup / item.name
        if not dest.exists():
            shutil.copy2(item, dest)
    temporary = asset.with_suffix(".png.new")
    temporary.write_bytes(patched)
    temporary.replace(asset)
    update_size_xml({"3.png": len(patched)})


if __name__ == "__main__":
    main()
