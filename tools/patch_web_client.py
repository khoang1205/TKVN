"""Surgical ABC bytecode optimizer & Ruffle web compatibility patcher for Wartune Reborn CDN.

Fixes:
1. 2.png (Core module):
   - TempleteManager: Replaces all 71 recursive E4X `..Tag` (`getdescendants`) scans over the 25MB
     tempinfos.xml tree with direct 2-level container lookups (`root.ContainerTag.Tag`).
   - ClassFactory.createInstanceII: Caches parsed field descriptors `[name, type, ...]` per Class in a
     static Dictionary instead of running `describeTypeXml..*.(name() == ...)` (`getdescendants` + `pushwith`)
     18,000+ times during login.
   - TemplateCate & all 42 *Cate classes: Removes debug `trace(param1.toString())`, adds O(1) Dictionary
     attribute indexing `findByAttr`, upgrades hot `getTemplateByID` methods (`GoodsTemplateCate`,
     `BuildTemplateCate`, `BufferTemplateCate`, `PawnTemplateCate`) to O(1) lookup, and eliminates all 53
     heap-heavy `pushwith`/`popscope` E4X filter scopes.
   - TemplateResolveQueue & StartupResourcesLoader: Fixes forward `for each` + `splice` mutation bug and
     raises batch step from 50 to 400 so startup completes in ~1-2 seconds in Ruffle WASM.
2. 5.png (Army / Hero Bag & Equip module):
   - Starts from clean backup before debug title hacks and safely initializes/falls back MovieClip child
     containers (`pos`, `new_power`, `old_power`) in `EquipView` and `ArmyFrameII` to prevent `TypeError #1010`
     in Ruffle when opening the Bag / Character panel.
3. Updates `res134-bmclas-sq.7road.net/ui/zh_cn/size.xml` with exact new file sizes.
"""

from __future__ import annotations

import pathlib
import re
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET
import zlib

PROJECT = pathlib.Path(__file__).resolve().parents[1]
CDN_ROOT = PROJECT.parent / "Wartune Reborn CDN (English v1.20261101)"
RES_DIR = CDN_ROOT / "res134-bmclas-sq.7road.net"
GAME_DIR = CDN_ROOT / "s134-bmclas-sq.7road.net"
RABC_DIR = PROJECT / ".wartune-tools" / "rabcdasm"
BACKUP_DIR = CDN_ROOT / "_backup-cdn-before-web-fast-patch"


def descramble_module(raw: bytes) -> tuple[bytes, bytes, bytes]:
    """Returns (prefix37, junk21, cws_bytes)."""
    prefix37 = raw[:37] if raw.startswith(b"road7") else b""
    body = raw[37:] if prefix37 else raw
    if body[:3] in (b"CWS", b"FWS", b"ZWS"):
        return prefix37, b"", body
    junk21 = body[:21]
    cws = b"CWS" + body[-121:] + body[21:-121]
    # Verify valid zlib SWF body
    zlib.decompress(cws[8:])
    return prefix37, junk21, cws


def rescramble_module(prefix37: bytes, junk21: bytes, cws: bytes) -> bytes:
    assert cws[:3] == b"CWS", f"Expected CWS SWF, got {cws[:3]!r}"
    if not junk21:
        return prefix37 + cws
    scrambled = junk21 + cws[124:] + cws[3:124]
    return prefix37 + scrambled


def build_tempinfos_tag_map() -> dict[str, tuple[str, ...]]:
    raw_xml = zlib.decompress((GAME_DIR / "xml/tempinfos.xml").read_bytes())
    root = ET.fromstring(raw_xml)
    mapping: dict[str, tuple[str, ...]] = {
        "VehicleProficiencyTempInfo": ("ChristmasItems", "VehicleProficiencyTempInfo"),
    }
    for container in root:
        for child in container:
            mapping[child.tag] = (container.tag, child.tag)
            for gchild in child:
                mapping[gchild.tag] = (container.tag, child.tag, gchild.tag)
    return mapping


def bump_maxstack(code_block: str, delta: int = 3) -> str:
    return re.sub(
        r"(maxstack\s+)(\d+)",
        lambda m: f"{m.group(1)}{int(m.group(2)) + delta}",
        code_block,
        count=1,
    )


def local_get_instr(reg: int) -> str:
    return f"getlocal{reg}" if reg in (0, 1, 2, 3) else f"getlocal            {reg}"


def patch_templete_manager(asasm_path: pathlib.Path, tag_map: dict[str, tuple[str, ...]]) -> int:
    txt = asasm_path.read_text("utf-8")
    replaced = 0

    def repl(m: re.Match[str]) -> str:
        nonlocal replaced
        indent, child_tag, ns_list = m.group(1), m.group(2), m.group(3)
        chain = tag_map.get(child_tag)
        if not chain:
            return m.group(0)
        replaced += 1
        return "\n".join(f'{indent}getproperty         Multiname("{step}", {ns_list})' for step in chain)

    new_txt = re.sub(
        r'^(\s*)getdescendants\s+Multiname\("([^"]+)",\s*(\[[^\]]+\])\)$',
        repl,
        txt,
        flags=re.M,
    )
    asasm_path.write_text(new_txt, "utf-8", newline="\n")
    return replaced


def patch_class_factory(asasm_path: pathlib.Path) -> None:
    txt = asasm_path.read_text("utf-8")
    slot_decl = ' trait slot QName(PrivateNamespace("yishi.utils:ClassFactory"), "_fieldCache") type QName(PackageNamespace("flash.utils"), "Dictionary") end\nend ; class\n'
    assert txt.rstrip().endswith("end ; class")
    txt = re.sub(r"end ; class\s*$", slot_decl, txt)

    new_code = """      getlocal0
      pushscope

      getlocal1
      construct           0
      coerce              QName(PackageNamespace(""), "Object")
      setlocal            4

      getlex              QName(PrivateNamespace("yishi.utils:ClassFactory"), "_fieldCache")
      iftrue              L_have_dic

      findpropstrict      QName(PackageNamespace("flash.utils"), "Dictionary")
      constructprop       QName(PackageNamespace("flash.utils"), "Dictionary"), 0
      findproperty        QName(PrivateNamespace("yishi.utils:ClassFactory"), "_fieldCache")
      swap
      setproperty         QName(PrivateNamespace("yishi.utils:ClassFactory"), "_fieldCache")

L_have_dic:
      getlex              QName(PrivateNamespace("yishi.utils:ClassFactory"), "_fieldCache")
      getlocal1
      getproperty         MultinameL([PackageNamespace("")])
      coerce              QName(PackageNamespace(""), "Array")
      setlocal            8

      getlocal            8
      iftrue              L_use_cache

      newarray            0
      coerce              QName(PackageNamespace(""), "Array")
      setlocal            8

      pushbyte            0
      setlocal            10
      getlocal3
      getproperty         Multiname("factory", [PackageNamespace("")])
      getproperty         Multiname("variable", [PackageNamespace("")])
      setlocal            9
      jump                L_var_cond

L_var_loop:
      label
      getlocal            9
      getlocal            10
      nextvalue
      coerce              QName(PackageNamespace(""), "XML")
      setlocal            6

      getlocal            8
      getlocal            6
      getproperty         MultinameA("name", [PackageNamespace("")])
      coerce_s
      callpropvoid        QName(Namespace("http://adobe.com/AS3/2006/builtin"), "push"), 1

      getlocal            8
      getlocal            6
      getproperty         MultinameA("type", [PackageNamespace("")])
      coerce_s
      callpropvoid        QName(Namespace("http://adobe.com/AS3/2006/builtin"), "push"), 1

L_var_cond:
      hasnext2            9, 10
      iftrue              L_var_loop

      pushbyte            0
      setlocal            10
      getlocal3
      getproperty         Multiname("factory", [PackageNamespace("")])
      getproperty         Multiname("accessor", [PackageNamespace("")])
      setlocal            9
      jump                L_acc_cond

L_acc_loop:
      label
      getlocal            9
      getlocal            10
      nextvalue
      coerce              QName(PackageNamespace(""), "XML")
      dup
      setlocal            6
      getproperty         MultinameA("access", [PackageNamespace("")])
      pushstring          "readonly"
      ifeq                L_acc_cond

      getlocal            8
      getlocal            6
      getproperty         MultinameA("name", [PackageNamespace("")])
      coerce_s
      callpropvoid        QName(Namespace("http://adobe.com/AS3/2006/builtin"), "push"), 1

      getlocal            8
      getlocal            6
      getproperty         MultinameA("type", [PackageNamespace("")])
      coerce_s
      callpropvoid        QName(Namespace("http://adobe.com/AS3/2006/builtin"), "push"), 1

L_acc_cond:
      hasnext2            9, 10
      iftrue              L_acc_loop

      getlex              QName(PrivateNamespace("yishi.utils:ClassFactory"), "_fieldCache")
      getlocal1
      getlocal            8
      setproperty         MultinameL([PackageNamespace("")])

L_use_cache:
      pushbyte            0
      setlocal            10
      getlocal            8
      getproperty         QName(PackageNamespace(""), "length")
      convert_i
      setlocal            11
      jump                L_apply_cond

L_apply_loop:
      label
      getlocal            8
      getlocal            10
      getproperty         MultinameL([PackageNamespace("")])
      coerce_s
      setlocal            7

      getlocal            8
      getlocal            10
      pushbyte            1
      add
      getproperty         MultinameL([PackageNamespace("")])
      coerce_s
      setlocal            5

      pushstring          "int"
      getlocal            5
      ifstricteq          L_t_int

      pushstring          "String"
      getlocal            5
      ifstricteq          L_t_str

      pushstring          "Number"
      getlocal            5
      ifstricteq          L_t_num

      pushstring          "Boolean"
      getlocal            5
      ifstricteq          L_t_bool

      pushstring          "uint"
      getlocal            5
      ifstricteq          L_t_uint

      pushstring          "Date"
      getlocal            5
      ifstricteq          L_t_date

      jump                L_apply_next

L_t_int:
      getlocal            4
      getlocal            7
      getlocal2
      getlocal            7
      getproperty         MultinameL([PackageNamespace("")])
      convert_i
      setproperty         MultinameL([PackageNamespace("")])
      jump                L_apply_next

L_t_str:
      getlocal            4
      getlocal            7
      getlocal2
      getlocal            7
      getproperty         MultinameL([PackageNamespace("")])
      convert_s
      setproperty         MultinameL([PackageNamespace("")])
      jump                L_apply_next

L_t_num:
      getlocal            4
      getlocal            7
      getlocal2
      getlocal            7
      getproperty         MultinameL([PackageNamespace("")])
      convert_d
      setproperty         MultinameL([PackageNamespace("")])
      jump                L_apply_next

L_t_bool:
      getlocal            4
      getlocal            7
      findpropstrict      QName(PrivateNamespace("yishi.utils:ClassFactory"), "sloveBooble")
      getlocal2
      getlocal            7
      getproperty         MultinameL([PackageNamespace("")])
      callproperty        QName(PrivateNamespace("yishi.utils:ClassFactory"), "sloveBooble"), 1
      setproperty         MultinameL([PackageNamespace("")])
      jump                L_apply_next

L_t_uint:
      getlocal            4
      getlocal            7
      getlocal2
      getlocal            7
      getproperty         MultinameL([PackageNamespace("")])
      convert_u
      setproperty         MultinameL([PackageNamespace("")])
      jump                L_apply_next

L_t_date:
      getlocal            4
      getlocal            7
      findpropstrict      QName(PackageNamespace(""), "copyDateType")
      getlocal2
      getlocal            7
      getproperty         MultinameL([PackageNamespace("")])
      callproperty        QName(PackageNamespace(""), "copyDateType"), 1
      setproperty         MultinameL([PackageNamespace("")])

L_apply_next:
      getlocal            10
      pushbyte            2
      add
      convert_i
      setlocal            10

L_apply_cond:
      getlocal            10
      getlocal            11
      iflt                L_apply_loop

      getlocal            4
      returnvalue"""

    pattern = re.compile(
        r'(name "createInstanceII".*?code\n).*?(\n\s*end ; code)',
        re.S,
    )
    assert pattern.search(txt), "createInstanceII code block not found"
    txt = pattern.sub(lambda m: m.group(1) + new_code + m.group(2), txt, count=1)
    txt = txt.replace("maxstack 5\n    localcount 14", "maxstack 8\n    localcount 14", 1)
    asasm_path.write_text(txt, "utf-8", newline="\n")


def patch_template_resolve_queue(queue_asasm: pathlib.Path, startup_asasm: pathlib.Path) -> None:
    qtxt = queue_asasm.read_text("utf-8")
    # Default step 50 -> 450
    qtxt = qtxt.replace('value Integer(50)', 'value Integer(450)')
    # Fix enterFrame: stop & return immediately when _list is empty, iterate backwards so splice never skips
    new_enter_frame = """  trait method QName(PackageNamespace(""), "enterFrame")
   method
    name "enterFrame"
    refid "yishi.resolve:TemplateResolveQueue/instance/enterFrame"
    returns QName(PackageNamespace(""), "void")
    body
     maxstack 8
     localcount 5
     initscopedepth 0
     maxscopedepth 1
     code
      getlocal0
      pushscope

      getlex              QName(PrivateNamespace("yishi.resolve:TemplateResolveQueue"), "_list")
      iftrue              L_has_list
      returnvoid

L_has_list:
      getlex              QName(PrivateNamespace("yishi.resolve:TemplateResolveQueue"), "_list")
      getproperty         QName(PackageNamespace(""), "length")
      pushbyte            0
      ifne                L_start_outer

      findpropstrict      QName(PackageNamespace(""), "stop")
      callpropvoid        QName(PackageNamespace(""), "stop"), 0
      returnvoid

L_start_outer:
      pushbyte            0
      setlocal2
      jump                L_outer_cond

L_outer_loop:
      label
      getlex              QName(PrivateNamespace("yishi.resolve:TemplateResolveQueue"), "_list")
      dup
      setlocal3
      getproperty         QName(PackageNamespace(""), "length")
      decrement_i
      setlocal            4
      jump                L_inner_cond

L_inner_loop:
      label
      getlocal3
      getlocal            4
      getproperty         MultinameL([PackageNamespace("")])
      coerce              QName(PackageNamespace("yishi.resolve"), "TemplateBaseResolve")
      setlocal1

      getlocal1
      getproperty         QName(PackageNamespace(""), "isComplete")
      iffalse             L_do_resolve

      getlocal3
      getlocal            4
      pushbyte            1
      callpropvoid        QName(Namespace("http://adobe.com/AS3/2006/builtin"), "splice"), 2
      jump                L_inner_next

L_do_resolve:
      getlocal1
      callpropvoid        QName(PackageNamespace(""), "resolveImp"), 0

      findpropstrict      QName(PrivateNamespace("yishi.resolve:TemplateResolveQueue"), "_count")
      getlex              QName(PrivateNamespace("yishi.resolve:TemplateResolveQueue"), "_count")
      increment_i
      setproperty         QName(PrivateNamespace("yishi.resolve:TemplateResolveQueue"), "_count")

L_inner_next:
      declocal_i          4

L_inner_cond:
      getlocal            4
      pushbyte            0
      ifge                L_inner_loop

      getlocal3
      getproperty         QName(PackageNamespace(""), "length")
      pushbyte            0
      ifne                L_outer_inc

      findpropstrict      QName(PackageNamespace(""), "stop")
      callpropvoid        QName(PackageNamespace(""), "stop"), 0
      returnvoid

L_outer_inc:
      inclocal_i          2

L_outer_cond:
      getlocal2
      getlex              QName(PackageNamespace(""), "step")
      iflt                L_outer_loop

      returnvoid
     end ; code
    end ; body
   end ; method
  end ; trait"""

    ef_re = re.compile(
        r'^\s*trait method QName\(PackageNamespace\(""\), "enterFrame"\).*?^\s*end ; trait',
        re.S | re.M,
    )
    assert ef_re.search(qtxt)
    qtxt = ef_re.sub(lambda _: new_enter_frame, qtxt, count=1)
    queue_asasm.write_text(qtxt, "utf-8", newline="\n")

    # StartupResourcesLoader sets `TemplateResolveQueue.step = noviceProcess >= 0 ? 50 : 20;` -> change 50 to 450
    stxt = startup_asasm.read_text("utf-8")
    stxt = re.sub(
        r'(getlex\s+QName\(PackageNamespace\("yishi\.resolve"\), "TemplateResolveQueue"\).*?pushbyte\s+)50',
        r"\g<1>120",  # pushbyte signed max is 127! Use pushshort 450 instead:
        stxt,
        flags=re.S,
    )
    stxt = stxt.replace("pushbyte            120", "pushshort           450")
    startup_asasm.write_text(stxt, "utf-8", newline="\n")


def patch_template_cate_and_subclasses(dis_dirs: dict[int, pathlib.Path]) -> int:
    # 1. Remove trace(param1.toString()) and add O(1) findByAttr(attrName:String, id:int):XML on TemplateCate (ABC 47)
    tc_path = dis_dirs[47] / "yishi/datas/templates/cate/TemplateCate.class.asasm"
    tc_txt = tc_path.read_text("utf-8")
    tc_txt = re.sub(
        r'\s*getlex\s+QName\(PackageNamespace\(""\), "trace"\)\s+getglobalscope\s+getlocal1\s+callproperty\s+Multiname\("toString",[^\n]+\n\s+call\s+1\s+pop',
        "",
        tc_txt,
    )
    find_helper = """  trait slot QName(ProtectedNamespace("yishi.datas.templates.cate:TemplateCate"), "_attrIndex") type QName(PackageNamespace("flash.utils"), "Dictionary") end
  trait method QName(ProtectedNamespace("yishi.datas.templates.cate:TemplateCate"), "findByAttr")
   method
    name "findByAttr"
    refid "yishi.datas.templates.cate:TemplateCate/instance/yishi.datas.templates.cate:TemplateCate:findByAttr"
    param QName(PackageNamespace(""), "String")
    param QName(PackageNamespace(""), "int")
    returns QName(PackageNamespace(""), "XML")
    body
     maxstack 8
     localcount 7
     initscopedepth 0
     maxscopedepth 1
     code
      getlocal0
      pushscope

      getlex              QName(ProtectedNamespace("yishi.datas.templates.cate:TemplateCate"), "_list")
      iftrue              L_has_list
      pushnull
      returnvalue

L_has_list:
      getlex              QName(ProtectedNamespace("yishi.datas.templates.cate:TemplateCate"), "_attrIndex")
      iftrue              L_has_idx_root

      findpropstrict      QName(PackageNamespace("flash.utils"), "Dictionary")
      constructprop       QName(PackageNamespace("flash.utils"), "Dictionary"), 0
      findproperty        QName(ProtectedNamespace("yishi.datas.templates.cate:TemplateCate"), "_attrIndex")
      swap
      setproperty         QName(ProtectedNamespace("yishi.datas.templates.cate:TemplateCate"), "_attrIndex")

L_has_idx_root:
      getlex              QName(ProtectedNamespace("yishi.datas.templates.cate:TemplateCate"), "_attrIndex")
      getlocal1
      getproperty         MultinameL([PackageNamespace("")])
      coerce              QName(PackageNamespace("flash.utils"), "Dictionary")
      setlocal3

      getlocal3
      iftrue              L_lookup

      findpropstrict      QName(PackageNamespace("flash.utils"), "Dictionary")
      constructprop       QName(PackageNamespace("flash.utils"), "Dictionary"), 0
      coerce              QName(PackageNamespace("flash.utils"), "Dictionary")
      setlocal3

      pushbyte            0
      setlocal            5
      getlex              QName(ProtectedNamespace("yishi.datas.templates.cate:TemplateCate"), "_list")
      setlocal            4
      jump                L_idx_cond

L_idx_loop:
      label
      getlocal            4
      getlocal            5
      nextvalue
      coerce              QName(PackageNamespace(""), "XML")
      setlocal            6

      getlocal3
      getlocal            6
      getlocal1
      callproperty        Multiname("attribute", [PackageNamespace(""), Namespace("http://adobe.com/AS3/2006/builtin")]), 1
      convert_i
      getlocal            6
      setproperty         MultinameL([PackageNamespace("")])

L_idx_cond:
      hasnext2            4, 5
      iftrue              L_idx_loop

      getlex              QName(ProtectedNamespace("yishi.datas.templates.cate:TemplateCate"), "_attrIndex")
      getlocal1
      getlocal3
      setproperty         MultinameL([PackageNamespace("")])

L_lookup:
      getlocal3
      getlocal2
      getproperty         MultinameL([PackageNamespace("")])
      coerce              QName(PackageNamespace(""), "XML")
      returnvalue
     end ; code
    end ; body
   end ; method
  end ; trait
 end ; instance"""
    tc_txt = tc_txt.replace(" end ; instance", find_helper, 1)
    tc_path.write_text(tc_txt, "utf-8", newline="\n")

    # 2. Eliminate pushwith/popscope across all 42 *Cate classes, and upgrade hot getTemplateByID to O(1) findByAttr
    pw_re = re.compile(r"(dup\s+setlocal\s+(\d+)\s+)pushwith(.*?)popscope", re.S)
    patched_blocks = 0

    for idx, ddir in dis_dirs.items():
        for cls_file in ddir.glob("yishi/datas/templates/cate/*.class.asasm"):
            txt = cls_file.read_text("utf-8")
            if "pushwith" not in txt:
                continue

            def replace_pw(m: re.Match[str]) -> str:
                nonlocal patched_blocks
                prefix = m.group(1)
                reg = int(m.group(2))
                inner = m.group(3)
                get_reg = local_get_instr(reg)
                inner_fixed = re.sub(
                    r"getlex(\s+MultinameA\([^\n]+)",
                    lambda gm: f"{get_reg}\n      getproperty{gm.group(1)}",
                    inner,
                )
                patched_blocks += 1
                # Pop the extra dup that was meant for pushwith!
                return f"setlocal            {reg}\n{inner_fixed}"

            new_txt = pw_re.sub(replace_pw, txt)
            # Bump maxstack by +2 on all bodies in this file
            new_txt = re.sub(r"(maxstack\s+)(\d+)", lambda m: f"{m.group(1)}{int(m.group(2)) + 2}", new_txt)
            cls_file.write_text(new_txt, "utf-8", newline="\n")

    # Upgrade hot O(1) getTemplateByID on GoodsTemplateCate (584), BuildTemplateCate (570), BufferTemplateCate (1722)
    hot_specs = [
        (584, "GoodsTemplateCate", "GoodsTemplateInfo", "TemplateId"),
        (570, "BuildTemplateCate", "BuildingTempInfo", "TemplateId"),
        (1722, "BufferTemplateCate", "BufferTemplateInfo", "Id"),
    ]
    for abc_idx, cls_name, info_cls, attr_name in hot_specs:
        f = dis_dirs[abc_idx] / f"yishi/datas/templates/cate/{cls_name}.class.asasm"
        t = f.read_text("utf-8")
        fast_get = f"""  trait method QName(PackageNamespace(""), "getTemplateByID")
   method
    name "getTemplateByID"
    refid "yishi.datas.templates.cate:{cls_name}/instance/getTemplateByID"
    param QName(PackageNamespace(""), "int")
    returns QName(PackageNamespace("yishi.datas.templates"), "{info_cls}")
    body
     maxstack 8
     localcount 3
     initscopedepth 0
     maxscopedepth 2
     code
      getlocal0
      pushscope

      getlocal1
      pushbyte            0
      ifne                L_check_dic
      pushnull
      returnvalue

L_check_dic:
      getlex              QName(PrivateNamespace("yishi.datas.templates.cate:{cls_name}"), "_dic")
      getlocal1
      getproperty         MultinameL([PackageNamespace("")])
      iftrue              L_ret

      findpropstrict      QName(ProtectedNamespace("yishi.datas.templates.cate:TemplateCate"), "findByAttr")
      pushstring          "{attr_name}"
      getlocal1
      callproperty        QName(ProtectedNamespace("yishi.datas.templates.cate:TemplateCate"), "findByAttr"), 2
      coerce              QName(PackageNamespace(""), "XML")
      setlocal2

      getlocal2
      iffalse             L_ret

      getlex              QName(PrivateNamespace("yishi.datas.templates.cate:{cls_name}"), "_dic")
      getlocal1
      findpropstrict      QName(ProtectedNamespace("yishi.datas.templates.cate:TemplateCate"), "createNode")
      getlocal2
      getlex              QName(PackageNamespace("yishi.datas.templates"), "{info_cls}")
      getlex              QName(PrivateNamespace("yishi.datas.templates.cate:{cls_name}"), "_tempXml")
      callproperty        QName(ProtectedNamespace("yishi.datas.templates.cate:TemplateCate"), "createNode"), 3
      setproperty         MultinameL([PackageNamespace("")])

L_ret:
      getlex              QName(PrivateNamespace("yishi.datas.templates.cate:{cls_name}"), "_dic")
      getlocal1
      getproperty         MultinameL([PackageNamespace("")])
      coerce              QName(PackageNamespace("yishi.datas.templates"), "{info_cls}")
      returnvalue
     end ; code
    end ; body
   end ; method
  end ; trait"""
        get_re = re.compile(
            r'^\s*trait method QName\(PackageNamespace\(""\), "getTemplateByID"\).*?^\s*end ; trait',
            re.S | re.M,
        )
        assert get_re.search(t), f"getTemplateByID not found in {cls_name}"
        f.write_text(get_re.sub(lambda _: fast_get, t, count=1), "utf-8", newline="\n")

    return patched_blocks


def patch_equip_view_and_army_frame(ev_path: pathlib.Path, af_path: pathlib.Path) -> None:
    """Fix TypeError #1010 in Ruffle when MovieClip timeline child containers (`pos`, `new_power`, `old_power`) are undefined."""
    ev_txt = ev_path.read_text("utf-8")

    # Add helper private method _ensureSubSprite(mc:Object, childName:String):DisplayObjectContainer on EquipView
    helper = """  trait method QName(PrivateNamespace("armyII.viewII.equip:EquipView"), "_ensureSubSprite")
   method
    name "_ensureSubSprite"
    refid "armyII.viewII.equip:EquipView/instance/armyII.viewII.equip:EquipView/instance/_ensureSubSprite"
    param QName(PackageNamespace(""), "Object")
    param QName(PackageNamespace(""), "String")
    returns QName(PackageNamespace("flash.display"), "DisplayObjectContainer")
    body
     maxstack 8
     localcount 4
     initscopedepth 0
     maxscopedepth 1
     code
      getlocal0
      pushscope

      getlocal1
      getlocal2
      getproperty         MultinameL([PackageNamespace("")])
      coerce              QName(PackageNamespace("flash.display"), "DisplayObjectContainer")
      setlocal3

      getlocal3
      iftrue              L_ok

      findpropstrict      QName(PackageNamespace("flash.display"), "Sprite")
      constructprop       QName(PackageNamespace("flash.display"), "Sprite"), 0
      coerce              QName(PackageNamespace("flash.display"), "DisplayObjectContainer")
      setlocal3

      getlocal1
      getlocal2
      getlocal3
      setproperty         MultinameL([PackageNamespace("")])

      getlocal1
      getlocal3
      callpropvoid        Multiname("addChild", [PackageNamespace("")]), 1

L_ok:
      getlocal3
      returnvalue
     end ; code
    end ; body
   end ; method
  end ; trait
 end ; instance"""
    ev_txt = ev_txt.replace(" end ; instance", helper, 1)

    # Replace `_buttonMc1`/`_buttonMc2` `.pos` lookups in EquipView
    for btn_field in ("_buttonMc1", "_buttonMc2"):
        old_pos_pattern = re.compile(
            rf'getlex\s+QName\(PrivateNamespace\("armyII\.viewII\.equip:EquipView"\), "{btn_field}"\)\s+'
            r'getproperty\s+Multiname\("pos",[^\n]+',
        )
        replacement = (
            f'findpropstrict      QName(PrivateNamespace("armyII.viewII.equip:EquipView"), "_ensureSubSprite")\n'
            f'      getlex              QName(PrivateNamespace("armyII.viewII.equip:EquipView"), "{btn_field}")\n'
            f'      pushstring          "pos"\n'
            f'      callproperty        QName(PrivateNamespace("armyII.viewII.equip:EquipView"), "_ensureSubSprite"), 2'
        )
        cnt = len(old_pos_pattern.findall(ev_txt))
        assert cnt >= 2, f"Expected >=2 pos lookups for {btn_field}, got {cnt}"
        ev_txt = old_pos_pattern.sub(replacement, ev_txt)

    # Replace `_fightMc["new_power"]` and `_fightMc["old_power"]` in setFightNumberView
    for pwr_name in ("new_power", "old_power"):
        pwr_pat = re.compile(
            r'getlex\s+QName\(PrivateNamespace\("armyII\.viewII\.equip:EquipView"\), "_fightMc"\)\s+'
            rf'pushstring\s+"{pwr_name}"\s+'
            r'getproperty\s+MultinameL\([^\n]+'
        )
        pwr_rep = (
            f'findpropstrict      QName(PrivateNamespace("armyII.viewII.equip:EquipView"), "_ensureSubSprite")\n'
            f'      getlex              QName(PrivateNamespace("armyII.viewII.equip:EquipView"), "_fightMc")\n'
            f'      pushstring          "{pwr_name}"\n'
            f'      callproperty        QName(PrivateNamespace("armyII.viewII.equip:EquipView"), "_ensureSubSprite"), 2'
        )
        assert pwr_pat.search(ev_txt), f"Missing {pwr_name} in EquipView"
        ev_txt = pwr_pat.sub(pwr_rep, ev_txt)

    # Bump maxstack by +3 in EquipView bodies
    ev_txt = re.sub(r"(maxstack\s+)(\d+)", lambda m: f"{m.group(1)}{int(m.group(2)) + 3}", ev_txt)
    ev_path.write_text(ev_txt, "utf-8", newline="\n")

    # Also guard _buttonMc1["pos"] and _buttonMc2["pos"] in ArmyFrameII
    af_txt = af_path.read_text("utf-8")
    af_helper = """  trait method QName(PrivateNamespace("armyII:ArmyFrameII"), "_ensureSubSprite")
   method
    name "_ensureSubSprite"
    refid "armyII:ArmyFrameII/instance/armyII:ArmyFrameII/instance/_ensureSubSprite"
    param QName(PackageNamespace(""), "Object")
    param QName(PackageNamespace(""), "String")
    returns QName(PackageNamespace("flash.display"), "DisplayObjectContainer")
    body
     maxstack 8
     localcount 4
     initscopedepth 0
     maxscopedepth 1
     code
      getlocal0
      pushscope

      getlocal1
      getlocal2
      getproperty         MultinameL([PackageNamespace("")])
      coerce              QName(PackageNamespace("flash.display"), "DisplayObjectContainer")
      setlocal3

      getlocal3
      iftrue              L_ok

      findpropstrict      QName(PackageNamespace("flash.display"), "Sprite")
      constructprop       QName(PackageNamespace("flash.display"), "Sprite"), 0
      coerce              QName(PackageNamespace("flash.display"), "DisplayObjectContainer")
      setlocal3

      getlocal1
      getlocal2
      getlocal3
      setproperty         MultinameL([PackageNamespace("")])

      getlocal1
      getlocal3
      callpropvoid        Multiname("addChild", [PackageNamespace("")]), 1

L_ok:
      getlocal3
      returnvalue
     end ; code
    end ; body
   end ; method
  end ; trait
 end ; instance"""
    af_txt = af_txt.replace(" end ; instance", af_helper, 1)
    for btn_field in ("_buttonMc1", "_buttonMc2"):
        af_pat = re.compile(
            rf'getlex\s+QName\(PrivateNamespace\("armyII:ArmyFrameII"\), "{btn_field}"\)\s+'
            r'pushstring\s+"pos"\s+'
            r'getproperty\s+MultinameL\([^\n]+'
        )
        af_rep = (
            f'findpropstrict      QName(PrivateNamespace("armyII:ArmyFrameII"), "_ensureSubSprite")\n'
            f'      getlex              QName(PrivateNamespace("armyII:ArmyFrameII"), "{btn_field}")\n'
            f'      pushstring          "pos"\n'
            f'      callproperty        QName(PrivateNamespace("armyII:ArmyFrameII"), "_ensureSubSprite"), 2'
        )
        assert af_pat.search(af_txt), f"Missing {btn_field}['pos'] in ArmyFrameII"
        af_txt = af_pat.sub(af_rep, af_txt)
    af_txt = re.sub(r"(maxstack\s+)(\d+)", lambda m: f"{m.group(1)}{int(m.group(2)) + 3}", af_txt)
    af_path.write_text(af_txt, "utf-8", newline="\n")


def patch_module_loader(ml_path: pathlib.Path) -> None:
    """Ensure ModuleLoader.analyMd5 always loads valid road7/SWF modules even when resouececheck.sq or size.xml has stale entries."""
    txt = ml_path.read_text("utf-8")
    new_code = """      getlocal0
      pushscope

      getlex              QName(PackageNamespace("com.pickgliss.ui"), "ComponentSetting")
      getlex              QName(PackageNamespace(""), "info")
      getproperty         QName(PackageNamespace(""), "url")
      callproperty        QName(PackageNamespace(""), "getUrlMd5"), 1
      coerce_s
      setlocal            5

      getlocal1
      pushbyte            0
      setproperty         QName(PackageNamespace(""), "position")

      getlocal1
      getproperty         QName(PackageNamespace(""), "bytesAvailable")
      pushbyte            37
      iflt                L_raw

      getlocal1
      pushbyte            5
      callproperty        QName(PackageNamespace(""), "readUTFBytes"), 1
      pushstring          "road7"
      ifne                L_raw

      findpropstrict      QName(PackageNamespace("flash.utils"), "ByteArray")
      constructprop       QName(PackageNamespace("flash.utils"), "ByteArray"), 0
      findproperty        QName(PrivateNamespace("com.pickgliss.loader:ModuleLoader"), "bytes1")
      swap
      setproperty         QName(PrivateNamespace("com.pickgliss.loader:ModuleLoader"), "bytes1")

      getlocal1
      pushbyte            37
      setproperty         QName(PackageNamespace(""), "position")

      getlocal1
      getlex              QName(PrivateNamespace("com.pickgliss.loader:ModuleLoader"), "bytes1")
      callpropvoid        QName(PackageNamespace(""), "readBytes"), 1

      findpropstrict      QName(PrivateNamespace("com.pickgliss.loader:ModuleLoader"), "handleModule")
      getlex              QName(PrivateNamespace("com.pickgliss.loader:ModuleLoader"), "bytes1")
      getlocal            5
      callpropvoid        QName(PrivateNamespace("com.pickgliss.loader:ModuleLoader"), "handleModule"), 2
      returnvoid

L_raw:
      getlocal1
      pushbyte            0
      setproperty         QName(PackageNamespace(""), "position")

      findpropstrict      QName(PrivateNamespace("com.pickgliss.loader:ModuleLoader"), "handleModule")
      getlocal1
      getlocal            5
      callpropvoid        QName(PrivateNamespace("com.pickgliss.loader:ModuleLoader"), "handleModule"), 2
      returnvoid"""
    txt, n = re.subn(
        r'(name "analyMd5".*?code\n).*?(\n\s*end ; code)',
        lambda m: m.group(1) + new_code + m.group(2),
        txt,
        count=1,
        flags=re.S,
    )
    assert n == 1, "ModuleLoader.analyMd5 not found"
    ml_path.write_text(txt, "utf-8", newline="\n")


def patch_display_loader(dl_path: pathlib.Path) -> None:
    """Fix Ruffle concurrent icon swapping & blank slots in DisplayLoader.

    1. Never set shared static `requestedContentParent = _tempContainer` in `tempContext`:
       in Ruffle, `Loader.content` reads from `requestedContentParent` child index 0, causing
       concurrent icon loads to steal each other's Bitmap and leave later slots blank!
    2. Clone the ByteArray in `loadFromBytes` so pooled URLLoaders cannot mutate in-flight bytes.
    """
    txt = dl_path.read_bytes().decode("latin-1").replace("\r\n", "\n")

    new_load_from_bytes = """   method
    name "loadFromBytes"
    refid "com.pickgliss.loader:DisplayLoader/instance/loadFromBytes"
    param QName(PackageNamespace("flash.utils"), "ByteArray")
    param QName(PackageNamespace("com.pickgliss.loader.data"), "LoaderInfo")
    returns QName(PackageNamespace(""), "void")
    flag HAS_PARAM_NAMES
    paramname "data"
    paramname "$info"
    body
     maxstack 5
     localcount 4
     initscopedepth 0
     maxscopedepth 1
     code
      getlocal0
      pushscope

      getlocal2
      findproperty        QName(ProtectedNamespace("com.pickgliss.loader:DisplayLoader"), "_info")
      swap
      setproperty         QName(ProtectedNamespace("com.pickgliss.loader:DisplayLoader"), "_info")

      findpropstrict      QName(PackageNamespace("flash.utils"), "ByteArray")
      constructprop       QName(PackageNamespace("flash.utils"), "ByteArray"), 0
      coerce              QName(PackageNamespace("flash.utils"), "ByteArray")
      setlocal3

      getlocal1
      iffalse             L_do_load

      getlocal3
      getlocal1
      pushbyte            0
      getlocal1
      getproperty         QName(PackageNamespace(""), "length")
      callpropvoid        QName(PackageNamespace(""), "writeBytes"), 3

      getlocal3
      pushbyte            0
      setproperty         QName(PackageNamespace(""), "position")

L_do_load:
      getlex              QName(ProtectedNamespace("com.pickgliss.loader:DisplayLoader"), "_displayLoader")
      getlocal3
      getlex              QName(PackageNamespace(""), "tempContext")
      callpropvoid        QName(PackageNamespace(""), "loadBytes"), 2

      returnvoid
     end ; code
    end ; body
   end ; method"""
    txt, n1 = re.subn(
        r'   method\n    name "loadFromBytes".*?   end ; method',
        lambda _: new_load_from_bytes,
        txt,
        count=1,
        flags=re.S,
    )
    assert n1 == 1, f"DisplayLoader.loadFromBytes not found in {dl_path}"

    new_temp_context = """  method
   name "tempContext"
   refid "com.pickgliss.loader:DisplayLoader/class/tempContext/getter"
   returns QName(PackageNamespace("flash.system"), "LoaderContext")
   body
    maxstack 5
    localcount 2
    initscopedepth 0
    maxscopedepth 1
    code
     getlocal0
     pushscope

     findpropstrict      QName(PackageNamespace("flash.system"), "LoaderContext")
     pushfalse
     findpropstrict      QName(PackageNamespace("flash.system"), "ApplicationDomain")
     getlex              QName(PackageNamespace("flash.system"), "ApplicationDomain")
     getproperty         QName(PackageNamespace(""), "currentDomain")
     constructprop       QName(PackageNamespace("flash.system"), "ApplicationDomain"), 1
     constructprop       QName(PackageNamespace("flash.system"), "LoaderContext"), 2
     coerce              QName(PackageNamespace("flash.system"), "LoaderContext")
     setlocal1

     getlocal1
     pushtrue
     setproperty         QName(PackageNamespace(""), "allowCodeImport")

     getlocal1
     returnvalue
    end ; code
   end ; body
  end ; method"""
    txt, n2 = re.subn(
        r'  method\n   name "tempContext".*?  end ; method',
        lambda _: new_temp_context,
        txt,
        count=1,
        flags=re.S,
    )
    assert n2 == 1, f"DisplayLoader.tempContext not found in {dl_path}"
    dl_path.write_bytes(txt.encode("latin-1"))


def patch_base_loader_ii(bl_path: pathlib.Path) -> None:
    """Eliminate pooled URLLoader & 404 double-retry race condition in BaseLoaderII.

    In Ruffle, HTTP 404 (e.g. optional cloak SWFs) fires BOTH HTTPStatusEvent(404) AND IOErrorEvent.
    Original BaseLoaderII called onLoadError() -> startLoad() from BOTH handlers on the SAME URLLoader
    instance, spawning overlapping fetch futures that overwrote `_isLoading` and `this.info`, causing
    subsequent icon/avatar loads to receive another request's bytes or null!

    Fix:
    1. Allocate a fresh `new URLLoader()` on every `startLoad` call.
    2. Guard `__onDataLoadComplete`, `__onProgress`, and `__onIOError` with `event.target === _urlLoader`.
    3. Make `__onStatus` a no-op and fail fast on first `ioError` (`_currentTryTime = 3`) so a 404 fails
       cleanly once without spawning retry storms.
    """
    txt = bl_path.read_bytes().decode("latin-1").replace("\r\n", "\n")

    new_complete = """   method
    name "__onDataLoadComplete"
    refid "com.pickgliss.loaderii:BaseLoaderII/instance/com.pickgliss.loaderii:BaseLoaderII/instance/__onDataLoadComplete"
    param QName(PackageNamespace("flash.events"), "Event")
    returns QName(PackageNamespace(""), "void")
    flag HAS_PARAM_NAMES
    paramname "event"
    body
     maxstack 6
     localcount 5
     initscopedepth 0
     maxscopedepth 1
     code
      getlocal0
      pushscope

      getlocal1
      getproperty         QName(PackageNamespace(""), "target")
      getlex              QName(PrivateNamespace("com.pickgliss.loaderii:BaseLoaderII"), "_urlLoader")
      ifeq                L_valid_target

      returnvoid

L_valid_target:
      getlex              QName(PackageNamespace(""), "info")
      coerce              QName(PackageNamespace("com.pickgliss.loader.data"), "LoaderInfo")
      setlocal2

      getlex              QName(PrivateNamespace("com.pickgliss.loaderii:BaseLoaderII"), "_urlLoader")
      getproperty         QName(PackageNamespace(""), "data")
      coerce              QName(PackageNamespace(""), "Object")
      setlocal3

      getlocal3
      getlex              QName(PackageNamespace("flash.utils"), "ByteArray")
      istypelate
      iffalse             L_after_copy

      findpropstrict      QName(PackageNamespace("flash.utils"), "ByteArray")
      constructprop       QName(PackageNamespace("flash.utils"), "ByteArray"), 0
      coerce              QName(PackageNamespace("flash.utils"), "ByteArray")
      setlocal            4

      getlocal            4
      getlocal3
      getlex              QName(PackageNamespace("flash.utils"), "ByteArray")
      astypelate
      pushbyte            0
      getlocal3
      getlex              QName(PackageNamespace("flash.utils"), "ByteArray")
      astypelate
      getproperty         QName(PackageNamespace(""), "length")
      callpropvoid        QName(PackageNamespace(""), "writeBytes"), 3

      getlocal            4
      pushbyte            0
      setproperty         QName(PackageNamespace(""), "position")

      getlocal            4
      coerce              QName(PackageNamespace(""), "Object")
      setlocal3

L_after_copy:
      pushfalse
      findproperty        QName(PrivateNamespace("com.pickgliss.loaderii:BaseLoaderII"), "_isLoading")
      swap
      setproperty         QName(PrivateNamespace("com.pickgliss.loaderii:BaseLoaderII"), "_isLoading")

      findpropstrict      QName(PackageNamespace(""), "dispatchEvent")
      findpropstrict      QName(PackageNamespace("com.pickgliss.loaderii"), "LoaderEventII")
      pushstring          "complete"
      getlocal2
      getlocal3
      constructprop       QName(PackageNamespace("com.pickgliss.loaderii"), "LoaderEventII"), 3
      callpropvoid        QName(PackageNamespace(""), "dispatchEvent"), 1

      returnvoid
     end ; code
    end ; body
   end ; method"""
    txt, n1 = re.subn(
        r'   method\n    name "__onDataLoadComplete".*?   end ; method',
        lambda _: new_complete,
        txt,
        count=1,
        flags=re.S,
    )
    assert n1 == 1, f"BaseLoaderII.__onDataLoadComplete not found in {bl_path}"

    new_progress = """   method
    name "__onProgress"
    refid "com.pickgliss.loaderii:BaseLoaderII/instance/com.pickgliss.loaderii:BaseLoaderII/instance/__onProgress"
    param QName(PackageNamespace("flash.events"), "ProgressEvent")
    returns QName(PackageNamespace(""), "void")
    flag HAS_PARAM_NAMES
    paramname "event"
    body
     maxstack 5
     localcount 2
     initscopedepth 0
     maxscopedepth 1
     code
      getlocal0
      pushscope

      getlocal1
      getproperty         QName(PackageNamespace(""), "target")
      getlex              QName(PrivateNamespace("com.pickgliss.loaderii:BaseLoaderII"), "_urlLoader")
      ifeq                L_prog_ok

      returnvoid

L_prog_ok:
      getlex              QName(PackageNamespace(""), "info")
      iffalse             L12

      getlex              QName(PackageNamespace(""), "info")
      getlocal1
      getproperty         QName(PackageNamespace(""), "bytesLoaded")
      setproperty         QName(PackageNamespace(""), "bytesLoaded")

      getlex              QName(PackageNamespace(""), "info")
      getlocal1
      getproperty         QName(PackageNamespace(""), "bytesTotal")
      setproperty         QName(PackageNamespace(""), "bytesTotal")

L12:
      findpropstrict      QName(PackageNamespace(""), "dispatchEvent")
      findpropstrict      QName(PackageNamespace("com.pickgliss.loaderii"), "LoaderEventII")
      pushstring          "progress"
      getlex              QName(PackageNamespace(""), "info")
      pushnull
      constructprop       QName(PackageNamespace("com.pickgliss.loaderii"), "LoaderEventII"), 3
      callpropvoid        QName(PackageNamespace(""), "dispatchEvent"), 1

      returnvoid
     end ; code
    end ; body
   end ; method"""
    txt, n2 = re.subn(
        r'   method\n    name "__onProgress".*?   end ; method',
        lambda _: new_progress,
        txt,
        count=1,
        flags=re.S,
    )
    assert n2 == 1, f"BaseLoaderII.__onProgress not found in {bl_path}"

    new_io_error = """   method
    name "__onIOError"
    refid "com.pickgliss.loaderii:BaseLoaderII/instance/com.pickgliss.loaderii:BaseLoaderII/instance/__onIOError"
    param QName(PackageNamespace("flash.events"), "IOErrorEvent")
    returns QName(PackageNamespace(""), "void")
    flag HAS_PARAM_NAMES
    paramname "event"
    body
     maxstack 3
     localcount 2
     initscopedepth 0
     maxscopedepth 1
     code
      getlocal0
      pushscope

      getlocal1
      getproperty         QName(PackageNamespace(""), "target")
      getlex              QName(PrivateNamespace("com.pickgliss.loaderii:BaseLoaderII"), "_urlLoader")
      ifeq                L_err_ok

      returnvoid

L_err_ok:
      pushbyte            3
      findproperty        QName(PrivateNamespace("com.pickgliss.loaderii:BaseLoaderII"), "_currentTryTime")
      swap
      setproperty         QName(PrivateNamespace("com.pickgliss.loaderii:BaseLoaderII"), "_currentTryTime")

      findpropstrict      QName(PrivateNamespace("com.pickgliss.loaderii:BaseLoaderII"), "onLoadError")
      callpropvoid        QName(PrivateNamespace("com.pickgliss.loaderii:BaseLoaderII"), "onLoadError"), 0

      returnvoid
     end ; code
    end ; body
   end ; method"""
    txt, n3 = re.subn(
        r'   method\n    name "__onIOError".*?   end ; method',
        lambda _: new_io_error,
        txt,
        count=1,
        flags=re.S,
    )
    assert n3 == 1, f"BaseLoaderII.__onIOError not found in {bl_path}"

    new_status = """   method
    name "__onStatus"
    refid "com.pickgliss.loaderii:BaseLoaderII/instance/com.pickgliss.loaderii:BaseLoaderII/instance/__onStatus"
    param QName(PackageNamespace("flash.events"), "HTTPStatusEvent")
    returns QName(PackageNamespace(""), "void")
    flag HAS_PARAM_NAMES
    paramname "event"
    body
     maxstack 1
     localcount 2
     initscopedepth 0
     maxscopedepth 1
     code
      getlocal0
      pushscope

      returnvoid
     end ; code
    end ; body
   end ; method"""
    txt, n4 = re.subn(
        r'   method\n    name "__onStatus".*?   end ; method',
        lambda _: new_status,
        txt,
        count=1,
        flags=re.S,
    )
    assert n4 == 1, f"BaseLoaderII.__onStatus not found in {bl_path}"

    new_start_load = """   method
    name "startLoad"
    refid "com.pickgliss.loaderii:BaseLoaderII/instance/startLoad"
    param QName(PackageNamespace(""), "String")
    param QName(PackageNamespace("flash.net"), "URLVariables")
    param QName(PackageNamespace(""), "Boolean")
    param QName(PackageNamespace(""), "String")
    returns QName(PackageNamespace(""), "void")
    flag HAS_OPTIONAL
    flag HAS_PARAM_NAMES
    optional Null()
    optional True()
    optional Utf8("GET")
    paramname "path"
    paramname "args"
    paramname "isNew"
    paramname "method"
    body
     maxstack 4
     localcount 7
     initscopedepth 0
     maxscopedepth 1
     code
      getlocal0
      pushscope

      getlex              QName(PrivateNamespace("com.pickgliss.loaderii:BaseLoaderII"), "_urlLoader")
      coerce              QName(PackageNamespace("flash.net"), "URLLoader")
      setlocal            6

      getlocal            6
      iffalse             L_make_new

      getlocal            6
      pushstring          "complete"
      getlex              QName(PrivateNamespace("com.pickgliss.loaderii:BaseLoaderII"), "__onDataLoadComplete")
      callpropvoid        QName(PackageNamespace(""), "removeEventListener"), 2

      getlocal            6
      pushstring          "progress"
      getlex              QName(PrivateNamespace("com.pickgliss.loaderii:BaseLoaderII"), "__onProgress")
      callpropvoid        QName(PackageNamespace(""), "removeEventListener"), 2

      getlocal            6
      pushstring          "httpStatus"
      getlex              QName(PrivateNamespace("com.pickgliss.loaderii:BaseLoaderII"), "__onStatus")
      callpropvoid        QName(PackageNamespace(""), "removeEventListener"), 2

      getlocal            6
      pushstring          "ioError"
      getlex              QName(PrivateNamespace("com.pickgliss.loaderii:BaseLoaderII"), "__onIOError")
      callpropvoid        QName(PackageNamespace(""), "removeEventListener"), 2

L_make_new:
      findpropstrict      QName(PackageNamespace("flash.net"), "URLLoader")
      constructprop       QName(PackageNamespace("flash.net"), "URLLoader"), 0
      coerce              QName(PackageNamespace("flash.net"), "URLLoader")
      setlocal            6

      getlocal            6
      pushstring          "binary"
      setproperty         QName(PackageNamespace(""), "dataFormat")

      getlocal            6
      findproperty        QName(PrivateNamespace("com.pickgliss.loaderii:BaseLoaderII"), "_urlLoader")
      swap
      setproperty         QName(PrivateNamespace("com.pickgliss.loaderii:BaseLoaderII"), "_urlLoader")

      findpropstrict      QName(PrivateNamespace("com.pickgliss.loaderii:BaseLoaderII"), "initEvent")
      callpropvoid        QName(PrivateNamespace("com.pickgliss.loaderii:BaseLoaderII"), "initEvent"), 0

      pushtrue
      findproperty        QName(PrivateNamespace("com.pickgliss.loaderii:BaseLoaderII"), "_isLoading")
      swap
      setproperty         QName(PrivateNamespace("com.pickgliss.loaderii:BaseLoaderII"), "_isLoading")

      getlocal3
      iffalse             L16

      pushbyte            3
      findproperty        QName(PrivateNamespace("com.pickgliss.loaderii:BaseLoaderII"), "_currentTryTime")
      swap
      setproperty         QName(PrivateNamespace("com.pickgliss.loaderii:BaseLoaderII"), "_currentTryTime")

      getlocal1
      findproperty        QName(PrivateNamespace("com.pickgliss.loaderii:BaseLoaderII"), "_currentLoadPath")
      swap
      setproperty         QName(PrivateNamespace("com.pickgliss.loaderii:BaseLoaderII"), "_currentLoadPath")

L16:
      findpropstrict      QName(PackageNamespace("flash.net"), "URLRequest")
      getlex              QName(PrivateNamespace("com.pickgliss.loaderii:BaseLoaderII"), "_currentLoadPath")
      constructprop       QName(PackageNamespace("flash.net"), "URLRequest"), 1
      coerce              QName(PackageNamespace("flash.net"), "URLRequest")
      dup
      setlocal            5

      getlocal            4
      setproperty         QName(PackageNamespace(""), "method")

      getlocal            5
      getlocal2
      setproperty         QName(PackageNamespace(""), "data")

      getlocal            6
      getlocal            5
      callpropvoid        QName(PackageNamespace(""), "load"), 1

      returnvoid
     end ; code
    end ; body
   end ; method"""
    txt, n5 = re.subn(
        r'   method\n    name "startLoad".*?   end ; method',
        lambda _: new_start_load,
        txt,
        count=1,
        flags=re.S,
    )
    assert n5 == 1, f"BaseLoaderII.startLoad not found in {bl_path}"
    bl_path.write_bytes(txt.encode("latin-1"))


def patch_loader_manager_ii(lm_path: pathlib.Path) -> None:
    """Invoke completeCall BEFORE disposing DisplayLoader in LoaderManagerII.__loadCompleteHandler."""
    txt = lm_path.read_bytes().decode("latin-1").replace("\r\n", "\n")
    old_seq = """      getlocal1
      getproperty         QName(PackageNamespace(""), "currentTarget")
      callpropvoid        Multiname("dispose", [PrivateNamespace("com.pickgliss.loader:LoaderManagerII"), ProtectedNamespace("com.pickgliss.loader:LoaderManagerII"), StaticProtectedNs("com.pickgliss.loader:LoaderManagerII"), StaticProtectedNs("Object"), PackageNamespace("com.pickgliss.loader"), PackageInternalNs("com.pickgliss.loader"), PrivateNamespace("FilePrivateNS:LoaderManagerII"), PackageNamespace(""), Namespace("http://adobe.com/AS3/2006/builtin")]), 0

      findpropstrict      QName(PrivateNamespace("com.pickgliss.loader:LoaderManagerII"), "completeCall")
      getlocal1
      getproperty         QName(PackageNamespace(""), "info")
      getlocal1
      getproperty         QName(PackageNamespace(""), "data")
      callpropvoid        QName(PrivateNamespace("com.pickgliss.loader:LoaderManagerII"), "completeCall"), 2"""
    new_seq = """      findpropstrict      QName(PrivateNamespace("com.pickgliss.loader:LoaderManagerII"), "completeCall")
      getlocal1
      getproperty         QName(PackageNamespace(""), "info")
      getlocal1
      getproperty         QName(PackageNamespace(""), "data")
      callpropvoid        QName(PrivateNamespace("com.pickgliss.loader:LoaderManagerII"), "completeCall"), 2

      getlocal1
      getproperty         QName(PackageNamespace(""), "currentTarget")
      callpropvoid        Multiname("dispose", [PrivateNamespace("com.pickgliss.loader:LoaderManagerII"), ProtectedNamespace("com.pickgliss.loader:LoaderManagerII"), StaticProtectedNs("com.pickgliss.loader:LoaderManagerII"), StaticProtectedNs("Object"), PackageNamespace("com.pickgliss.loader"), PackageInternalNs("com.pickgliss.loader"), PrivateNamespace("FilePrivateNS:LoaderManagerII"), PackageNamespace(""), Namespace("http://adobe.com/AS3/2006/builtin")]), 0"""
    assert old_seq in txt, f"LoaderManagerII.__loadCompleteHandler dispose sequence not found in {lm_path}"
    txt = txt.replace(old_seq, new_seq, 1)
    lm_path.write_bytes(txt.encode("latin-1"))


def patch_base_icon_view(biv_path: pathlib.Path) -> None:
    """Fix BaseIconView in Ruffle:
    1. Remove clearLoaderInfoByCompleteFunction(this.__iconLoadComplete) in resetIconView so Ruffle
       MethodClosure equality never cancels other item cells' in-flight icon loads (__iconLoadComplete
       already validates `String(_icon) == info.url`).
    2. Construct a fresh `new Bitmap(clonedBitmapData, "auto", _smoothing)` in __iconLoadComplete
       instead of parenting Loader.content directly.
    """
    txt = biv_path.read_bytes().decode("latin-1").replace("\r\n", "\n")
    old_clear = """      getlex              QName(PackageNamespace("com.pickgliss.loader"), "LoaderManagerII")
      getproperty         QName(PackageNamespace(""), "instance")
      getlex              QName(ProtectedNamespace("yishi.view.community:BaseIconView"), "__iconLoadComplete")
      callpropvoid        QName(PackageNamespace(""), "clearLoaderInfoByCompleteFunction"), 1\n\n"""
    assert old_clear in txt, "BaseIconView.resetIconView clearLoaderInfoByCompleteFunction not found"
    txt = txt.replace(old_clear, "", 1)

    old_bmp = """      getlocal2
      getlex              QName(PackageNamespace("flash.display"), "Bitmap")
      astypelate
      getlex              QName(PrivateNamespace("yishi.view.community:BaseIconView"), "_smoothing")
      setproperty         QName(PackageNamespace(""), "smoothing")

      getlocal2
      getlex              QName(PackageNamespace("flash.display"), "Bitmap")
      astypelate
      findproperty        QName(ProtectedNamespace("yishi.view.community:BaseIconView"), "_iconView")
      swap
      setproperty         QName(ProtectedNamespace("yishi.view.community:BaseIconView"), "_iconView")"""
    new_bmp = """      findpropstrict      QName(PackageNamespace("flash.display"), "Bitmap")
      getlocal2
      getlex              QName(PackageNamespace("flash.display"), "Bitmap")
      astypelate
      getproperty         QName(PackageNamespace(""), "bitmapData")
      callproperty        QName(PackageNamespace(""), "clone"), 0
      pushstring          "auto"
      getlex              QName(PrivateNamespace("yishi.view.community:BaseIconView"), "_smoothing")
      constructprop       QName(PackageNamespace("flash.display"), "Bitmap"), 3
      findproperty        QName(ProtectedNamespace("yishi.view.community:BaseIconView"), "_iconView")
      swap
      setproperty         QName(ProtectedNamespace("yishi.view.community:BaseIconView"), "_iconView")"""
    assert old_bmp in txt, "BaseIconView.__iconLoadComplete Bitmap assignment not found"
    txt = txt.replace(old_bmp, new_bmp, 1)
    txt = txt.replace(
        'name "__iconLoadComplete"\n    refid "yishi.view.community:BaseIconView/instance/yishi.view.community:BaseIconView:__iconLoadComplete"\n    param QName(PackageNamespace("com.pickgliss.loader.data"), "LoaderInfo")\n    param QName(PackageNamespace(""), "Object")\n    returns QName(PackageNamespace(""), "void")\n    flag HAS_PARAM_NAMES\n    paramname "info"\n    paramname "content"\n    body\n     maxstack 4',
        'name "__iconLoadComplete"\n    refid "yishi.view.community:BaseIconView/instance/yishi.view.community:BaseIconView:__iconLoadComplete"\n    param QName(PackageNamespace("com.pickgliss.loader.data"), "LoaderInfo")\n    param QName(PackageNamespace(""), "Object")\n    returns QName(PackageNamespace(""), "void")\n    flag HAS_PARAM_NAMES\n    paramname "info"\n    paramname "content"\n    body\n     maxstack 6',
        1,
    )
    biv_path.write_bytes(txt.encode("latin-1"))


def patch_thane_attribute_frame(taf_path: pathlib.Path) -> None:
    """Fix TypeError #1010 in ThaneAttributeFrame.refreshTip when Vietnamese ThaneAttributeTip.tip2 has >6 commas."""
    txt = taf_path.read_text("utf-8")
    # Bound both loop conditions in refreshTip to local5.length / local8.length (7) instead of local10.length (11)
    txt, n1 = re.subn(
        r"(getlocal\s+7\n\s+)getlocal\s+10(\n\s+getproperty\s+QName\(PackageNamespace\(\"\"\), \"length\"\)\n\s+iflt\s+L463)",
        r"\g<1>getlocal            5\2",
        txt,
        count=1,
    )
    txt, n2 = re.subn(
        r"(getlocal\s+7\n\s+)getlocal\s+10(\n\s+getproperty\s+QName\(PackageNamespace\(\"\"\), \"length\"\)\n\s+iflt\s+L525)",
        r"\g<1>getlocal            8\2",
        txt,
        count=1,
    )
    assert n1 == 1 and n2 == 1, f"Expected 2 loop bounds in ThaneAttributeFrame.refreshTip, got {n1}, {n2}"
    taf_path.write_text(txt, "utf-8", newline="\n")


def patch_self_help_button_view(sh_path: pathlib.Path) -> None:
    """Prevent ReferenceError #1065 (SelfHelpAsset undefined) from aborting TaskTraceBar (Quest Tracker) init."""
    txt = sh_path.read_text("utf-8")
    txt = re.sub(
        r'(name "SelfHelpButtonView".*?code\n).*?(\n\s*end ; code)',
        lambda m: m.group(1) + "     getlocal0\n     pushscope\n\n     getlocal0\n     constructsuper      0\n\n     returnvoid" + m.group(2),
        txt,
        count=1,
        flags=re.S,
    )
    txt = re.sub(
        r'(name "dispose".*?code\n).*?(\n\s*end ; code)',
        lambda m: m.group(1) + "      getlocal0\n      pushscope\n\n      returnvoid" + m.group(2),
        txt,
        count=1,
        flags=re.S,
    )
    sh_path.write_text(txt, "utf-8", newline="\n")


def patch_newbie_module(bag_node_path: pathlib.Path, mediator_path: pathlib.Path) -> None:
    """Fix Ruffle Novice Tutorial BlendMode.ERASE modal mask blocking mouse clicks & Item-Lock Bag popup."""
    # 1. Disable forced Item-Lock password modal mask when opening Bag (BagNiewbieNode.start)
    btxt = bag_node_path.read_text("utf-8")
    btxt, nb = re.subn(
        r'(name "start".*?code\n).*?(\n\s*end ; code)',
        lambda m: m.group(1) + "      getlocal0\n      pushscope\n\n      returnvoid" + m.group(2),
        btxt,
        count=1,
        flags=re.S,
    )
    assert nb == 1, "BagNiewbieNode.start not found"
    bag_node_path.write_text(btxt, "utf-8", newline="\n")

    # 2. In NewbieBaseActionMediator (contains raw GBK debug literals -> use latin-1 lossless byte round-trip):
    #    - Make showMask create an empty pass-through Sprite (_mask.mouseEnabled = false) without disabling
    #      keyboard or hiding TaskTraceBar, so Ruffle never freezes UI clicks behind an un-erased Shape.
    #    - Make drawTargetOnMask draw a transparent vector hit rect on _drawContainer (blendMode = "normal")
    #      so clicking highlighted tutorial targets still fires __onDrawTargetMouseEvent cleanly in Ruffle!
    mtxt = mediator_path.read_bytes().decode("latin-1").replace("\r\n", "\n")
    new_show_mask = """     getlocal0
     pushscope

     getlex              QName(PrivateNamespace("mediators:NewbieBaseActionMediator"), "_mask")
     iftrue              L_have_mask

     findpropstrict      QName(PackageNamespace("flash.display"), "Sprite")
     constructprop       QName(PackageNamespace("flash.display"), "Sprite"), 0
     findproperty        QName(PrivateNamespace("mediators:NewbieBaseActionMediator"), "_mask")
     swap
     setproperty         QName(PrivateNamespace("mediators:NewbieBaseActionMediator"), "_mask")

     getlex              QName(PrivateNamespace("mediators:NewbieBaseActionMediator"), "_mask")
     pushfalse
     setproperty         QName(PackageNamespace(""), "mouseEnabled")

L_have_mask:
     getlex              QName(PackageNamespace("com.pickgliss.ui"), "LayerManager")
     getproperty         QName(PackageNamespace(""), "Instance")
     getlex              QName(PrivateNamespace("mediators:NewbieBaseActionMediator"), "_mask")
     pushbyte            0
     pushfalse
     pushfalse
     callpropvoid        QName(PackageNamespace(""), "addToLayer"), 4

     getlex              QName(PackageNamespace("yishi.manager"), "PlayerManager")
     getproperty         QName(PackageNamespace(""), "instance")
     pushtrue
     setproperty         QName(PackageNamespace(""), "isExistNewbieMask")

     returnvoid"""
    mtxt, nm1 = re.subn(
        r'(name "showMask".*?code\n).*?(\n\s*end ; code)',
        lambda m: m.group(1) + new_show_mask + m.group(2),
        mtxt,
        count=1,
        flags=re.S,
    )
    assert nm1 == 1, "NewbieBaseActionMediator.showMask not found"

    # Change _drawContainer blendMode from "erase" to "normal" and add invisible vector hit rect
    mtxt, nm2 = re.subn(
        r'(getlex\s+QName\(PrivateNamespace\("mediators:NewbieBaseActionMediator"\), "_drawContainer"\)\n\s+)pushstring\s+"erase"',
        r'\g<1>pushstring          "normal"',
        mtxt,
        count=1,
    )
    assert nm2 == 1, "_drawContainer erase blendMode not found"

    hit_rect_code = """     getlex              QName(PrivateNamespace("mediators:NewbieBaseActionMediator"), "_drawContainer")
     getproperty         QName(PackageNamespace(""), "graphics")
     callpropvoid        QName(PackageNamespace(""), "clear"), 0

     getlex              QName(PrivateNamespace("mediators:NewbieBaseActionMediator"), "_drawContainer")
     getproperty         QName(PackageNamespace(""), "graphics")
     pushbyte            0
     pushdouble          0.001
     callpropvoid        QName(PackageNamespace(""), "beginFill"), 2

     getlex              QName(PrivateNamespace("mediators:NewbieBaseActionMediator"), "_drawContainer")
     getproperty         QName(PackageNamespace(""), "graphics")
     pushbyte            0
     pushbyte            0
     getlocal            14
     getproperty         QName(PackageNamespace(""), "width")
     getlocal            14
     getproperty         QName(PackageNamespace(""), "height")
     callpropvoid        QName(PackageNamespace(""), "drawRect"), 4

     getlex              QName(PrivateNamespace("mediators:NewbieBaseActionMediator"), "_drawContainer")
     getproperty         QName(PackageNamespace(""), "graphics")
     callpropvoid        QName(PackageNamespace(""), "endFill"), 0"""
    mtxt, nm3 = re.subn(
        r'getlex\s+QName\(PrivateNamespace\("mediators:NewbieBaseActionMediator"\), "_drawContainer"\)\n\s+findpropstrict\s+QName\(PackageNamespace\("flash\.display"\), "Bitmap"\)\n\s+getlocal\s+14\n\s+constructprop\s+QName\(PackageNamespace\("flash\.display"\), "Bitmap"\), 1\n\s+callpropvoid\s+QName\(PackageNamespace\(""\), "addChild"\), 1',
        hit_rect_code,
        mtxt,
        count=1,
    )
    assert nm3 == 1, "drawTargetOnMask Bitmap addChild block not found"
    mtxt = mtxt.replace("maxstack 6\n    localcount 15", "maxstack 8\n    localcount 15", 1)
    mediator_path.write_bytes(mtxt.encode("latin-1"))


def sync_resouececheck_sq() -> int:
    """Sync s134-bmclas-sq.7road.net/client/resouececheck.sq tokens with actual road7 headers on disk."""
    rc_path = GAME_DIR / "client/resouececheck.sq"
    rc_raw = rc_path.read_bytes()
    is_zlib = rc_raw[:1] != b"<" and not rc_raw.startswith(b"\xef\xbb\xbf<")
    txt = zlib.decompress(rc_raw).decode("utf-8-sig") if is_zlib else rc_raw.decode("utf-8-sig")
    fixed = 0

    def fix_item(m: re.Match[str]) -> str:
        nonlocal fixed
        raw_name, old_md5 = m.group(2), m.group(4)
        f = RES_DIR / raw_name.replace("\\", "/")
        if f.is_file():
            head = f.read_bytes()[:37]
            if head.startswith(b"road7"):
                actual_md5 = head[5:37].decode("ascii")
                if actual_md5 != old_md5:
                    fixed += 1
                    return f"{m.group(1)}{raw_name}{m.group(3)}{actual_md5}{m.group(5)}"
        return m.group(0)

    new_txt = re.sub(r'(<Item\s+name=")([^"]+)("\s+md5=")([0-9a-fA-F]+)(")', fix_item, txt)
    if fixed:
        out_bytes = ("\ufeff" + new_txt).encode("utf-8")
        rc_path.write_bytes(zlib.compress(out_bytes, 6) if is_zlib else out_bytes)
    return fixed


def update_size_xml(sizes: dict[str, int]) -> None:
    size_path = RES_DIR / "ui/zh_cn/size.xml"
    txt = size_path.read_text("utf-8")
    for name, sz in sizes.items():
        # Handle both `<Item size="..." name="..."/>` and `<Item name="..." size="..."/>`!
        txt = re.sub(
            rf'(<Item\s+size=")\d+("\s+name="{re.escape(name)}")',
            rf"\g<1>{sz}\2",
            txt,
        )
        txt = re.sub(
            rf'(<Item\s+name="{re.escape(name)}"\s+size=")\d+(")',
            rf"\g<1>{sz}\2",
            txt,
        )
    size_path.write_text(txt, "utf-8", newline="\n")


def main() -> None:
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    for rel in ("2.png", "5.png", "8.png", "ui/zh_cn/size.xml"):
        src = RES_DIR / rel
        dst = BACKUP_DIR / rel.replace("/", "_")
        if src.exists() and not dst.exists():
            shutil.copy2(src, dst)
    rc_bak = BACKUP_DIR / "resouececheck.sq"
    if not rc_bak.exists() and (GAME_DIR / "client/resouececheck.sq").exists():
        shutil.copy2(GAME_DIR / "client/resouececheck.sq", rc_bak)
    ld_bak = BACKUP_DIR / "Loading.swf"
    if not ld_bak.exists() and (GAME_DIR / "client/Loading.swf").exists():
        shutil.copy2(GAME_DIR / "client/Loading.swf", ld_bak)

    tag_map = build_tempinfos_tag_map()
    print(f"Đã ánh xạ {len(tag_map)} bảng dữ liệu từ tempinfos.xml.")

    # Always patch from clean un-patched backups!
    raw_ld = ld_bak.read_bytes()
    raw_2 = (BACKUP_DIR / "2.png").read_bytes()
    clean_5_bak = CDN_ROOT / "_backup-cdn-before-font-fix-20261204/5.png"
    raw_5 = clean_5_bak.read_bytes() if clean_5_bak.exists() else (BACKUP_DIR / "5.png").read_bytes()
    raw_8 = (BACKUP_DIR / "8.png").read_bytes()

    with tempfile.TemporaryDirectory() as td:
        work = pathlib.Path(td)

        # --- PATCH Loading.swf ---
        swf_ld = work / "Loading.swf"
        swf_ld.write_bytes(raw_ld)
        subprocess.run([str(RABC_DIR / "swfdecompress.exe"), str(swf_ld)], check=True)
        subprocess.run([str(RABC_DIR / "abcexport.exe"), str(swf_ld)], check=True)
        subprocess.run([str(RABC_DIR / "rabcdasm.exe"), str(work / "Loading-0.abc")], check=True)
        patch_display_loader(work / "Loading-0/com/pickgliss/loader/DisplayLoader.class.asasm")
        patch_base_loader_ii(work / "Loading-0/com/pickgliss/loaderii/BaseLoaderII.class.asasm")
        patch_loader_manager_ii(work / "Loading-0/com/pickgliss/loader/LoaderManagerII.class.asasm")
        subprocess.run([str(RABC_DIR / "rabcasm.exe"), str(work / "Loading-0/Loading-0.main.asasm")], check=True)
        subprocess.run(
            [str(RABC_DIR / "abcreplace.exe"), str(swf_ld), "0", str(work / "Loading-0/Loading-0.main.abc")],
            check=True,
        )
        ld_bytes = swf_ld.read_bytes()
        if ld_bytes[:3] == b"FWS":
            ld_bytes = b"CWS" + ld_bytes[3:8] + zlib.compress(ld_bytes[8:], 6)
        (GAME_DIR / "client/Loading.swf").write_bytes(ld_bytes)
        print(f" -> Đã ghi Loading.swf ({len(ld_bytes)} bytes) — cô lập DisplayLoader & BaseLoaderII trong Ruffle.")

        # --- PATCH 2.png ---
        p37_2, j21_2, cws_2 = descramble_module(raw_2)
        swf_2 = work / "m2.swf"
        swf_2.write_bytes(cws_2)
        subprocess.run([str(RABC_DIR / "swfdecompress.exe"), str(swf_2)], check=True)
        subprocess.run([str(RABC_DIR / "abcexport.exe"), str(swf_2)], check=True)

        # Find ABCs to disassemble in m2.swf
        modified_m2_abcs: dict[int, pathlib.Path] = {}
        for abc_file in sorted(work.glob("m2-*.abc")):
            raw_abc = abc_file.read_bytes()
            idx = int(abc_file.stem.split("-")[1])
            if idx in (47, 457, 652, 695, 1031, 1827, 2470, 2475, 2477, 2585) or b"yishi.datas.templates.cate" in raw_abc:
                subprocess.run([str(RABC_DIR / "rabcdasm.exe"), str(abc_file)], check=True)
                modified_m2_abcs[idx] = work / f"m2-{idx}"

        rep_cnt = patch_templete_manager(modified_m2_abcs[652] / "yishi/manager/TempleteManager.class.asasm", tag_map)
        print(f" -> TempleteManager: tối ưu {rep_cnt} truy vấn XML getdescendants.")

        patch_class_factory(modified_m2_abcs[1827] / "yishi/utils/ClassFactory.class.asasm")
        print(" -> ClassFactory.createInstanceII: đã bật bộ nhớ đệm phản xạ lớp (_fieldCache).")

        patch_module_loader(modified_m2_abcs[2477] / "com/pickgliss/loader/ModuleLoader.class.asasm")
        print(" -> ModuleLoader.analyMd5: tự động nạp mọi mô-đun SWF/road7 (khôi phục khung Nhiệm vụ & Chiến đấu).")

        patch_display_loader(modified_m2_abcs[2470] / "com/pickgliss/loader/DisplayLoader.class.asasm")
        patch_base_loader_ii(modified_m2_abcs[2585] / "com/pickgliss/loaderii/BaseLoaderII.class.asasm")
        patch_loader_manager_ii(modified_m2_abcs[2475] / "com/pickgliss/loader/LoaderManagerII.class.asasm")
        patch_base_icon_view(modified_m2_abcs[1031] / "yishi/view/community/BaseIconView.class.asasm")
        print(" -> DisplayLoader + BaseLoaderII + BaseIconView: đã sửa triệt để lỗi tráo/mất icon vật phẩm trong Ruffle.")

        patch_template_resolve_queue(
            modified_m2_abcs[457] / "yishi/resolve/TemplateResolveQueue.class.asasm",
            modified_m2_abcs[695] / "yishi/lunch/StartupResourcesLoader.class.asasm",
        )
        print(" -> TemplateResolveQueue: sửa lỗi lặp splice và tăng tốc độ giải mã 9x.")

        pw_cnt = patch_template_cate_and_subclasses(modified_m2_abcs)
        print(f" -> TemplateCate + 42 lớp con: xóa {pw_cnt} khối pushwith & bật chỉ mục O(1).")

        # Reassemble & replace only modified ABCs in m2.swf
        for idx, ddir in sorted(modified_m2_abcs.items()):
            main_asasm = ddir / f"m2-{idx}.main.asasm"
            subprocess.run([str(RABC_DIR / "rabcasm.exe"), str(main_asasm)], check=True)
            new_abc = ddir / f"m2-{idx}.main.abc"
            subprocess.run([str(RABC_DIR / "abcreplace.exe"), str(swf_2), str(idx), str(new_abc)], check=True)

        # Ensure m2.swf is CWS compressed
        m2_bytes = swf_2.read_bytes()
        if m2_bytes[:3] == b"FWS":
            m2_bytes = b"CWS" + m2_bytes[3:8] + zlib.compress(m2_bytes[8:], 6)
        out_2 = rescramble_module(p37_2, j21_2, m2_bytes)
        (RES_DIR / "2.png").write_bytes(out_2)
        print(f" -> Đã ghi 2.png ({len(out_2)} bytes).")

        # --- PATCH 5.png ---
        _, j21_5, cws_5 = descramble_module(raw_5)
        # Preserve the exact road7<32-hex> MD5 token expected by resouececheck.sq!
        p37_5 = (BACKUP_DIR / "5.png").read_bytes()[:37]
        swf_5 = work / "m5.swf"
        swf_5.write_bytes(cws_5)
        subprocess.run([str(RABC_DIR / "swfdecompress.exe"), str(swf_5)], check=True)
        subprocess.run([str(RABC_DIR / "abcexport.exe"), str(swf_5)], check=True)
        for idx in (39, 57, 63):
            subprocess.run([str(RABC_DIR / "rabcdasm.exe"), str(work / f"m5-{idx}.abc")], check=True)

        patch_thane_attribute_frame(work / "m5-39/playerinfo/view/ThaneAttributeFrame.class.asasm")
        patch_equip_view_and_army_frame(
            work / "m5-57/armyII/viewII/equip/EquipView.class.asasm",
            work / "m5-63/armyII/ArmyFrameII.class.asasm",
        )
        for idx in (39, 57, 63):
            main_asasm = work / f"m5-{idx}/m5-{idx}.main.asasm"
            subprocess.run([str(RABC_DIR / "rabcasm.exe"), str(main_asasm)], check=True)
            new_abc = work / f"m5-{idx}/m5-{idx}.main.abc"
            subprocess.run([str(RABC_DIR / "abcreplace.exe"), str(swf_5), str(idx), str(new_abc)], check=True)

        m5_bytes = swf_5.read_bytes()
        if m5_bytes[:3] == b"FWS":
            m5_bytes = b"CWS" + m5_bytes[3:8] + zlib.compress(m5_bytes[8:], 6)
        out_5 = rescramble_module(p37_5, j21_5, m5_bytes)
        (RES_DIR / "5.png").write_bytes(out_5)
        print(f" -> Đã ghi 5.png ({len(out_5)} bytes) — đã sửa triệt để lỗi #1010 mở Túi đồ/Trang bị.")

        # --- PATCH 8.png (NewbieModule) ---
        p37_8, j21_8, cws_8 = descramble_module(raw_8)
        swf_8 = work / "m8.swf"
        swf_8.write_bytes(cws_8)
        subprocess.run([str(RABC_DIR / "swfdecompress.exe"), str(swf_8)], check=True)
        subprocess.run([str(RABC_DIR / "abcexport.exe"), str(swf_8)], check=True)
        for idx in (12, 19):
            subprocess.run([str(RABC_DIR / "rabcdasm.exe"), str(work / f"m8-{idx}.abc")], check=True)

        patch_newbie_module(
            work / "m8-12/nodes/BagNiewbieNode.class.asasm",
            work / "m8-19/mediators/NewbieBaseActionMediator.class.asasm",
        )
        for idx in (12, 19):
            main_asasm = work / f"m8-{idx}/m8-{idx}.main.asasm"
            subprocess.run([str(RABC_DIR / "rabcasm.exe"), str(main_asasm)], check=True)
            new_abc = work / f"m8-{idx}/m8-{idx}.main.abc"
            subprocess.run([str(RABC_DIR / "abcreplace.exe"), str(swf_8), str(idx), str(new_abc)], check=True)

        m8_bytes = swf_8.read_bytes()
        if m8_bytes[:3] == b"FWS":
            m8_bytes = b"CWS" + m8_bytes[3:8] + zlib.compress(m8_bytes[8:], 6)
        out_8 = rescramble_module(p37_8, j21_8, m8_bytes)
        (RES_DIR / "8.png").write_bytes(out_8)
        print(f" -> Đã ghi 8.png ({len(out_8)} bytes) — đã sửa lớp phủ hướng dẫn tân thủ chặn click trong Ruffle.")

        rc_fixed = sync_resouececheck_sq()
        print(f" -> Đã đồng bộ {rc_fixed} mã kiểm tra trong resouececheck.sq (khôi phục bảng Nhiệm vụ).")

        update_size_xml({"2.png": len(out_2), "5.png": len(out_5), "8.png": len(out_8), "battle2.swf": 316645})
        print(" -> Đã cập nhật size.xml khớp kích thước mới.")


if __name__ == "__main__":
    main()
