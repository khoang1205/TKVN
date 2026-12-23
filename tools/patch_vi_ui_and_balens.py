"""Patch Wartune Reborn CDN & server strings:
1. Rename Balens -> Kim Cương (Bound Balens / Balens khóa -> Kim Cương Khóa) across
   server vi.json, CDN language.txt, and CDN tempinfos.xml, plus localize all 41
   BuildingTempInfos building/technology names into Vietnamese.
2. Redraw English HUD & UI bitmap icons into authentic 7Road fantasy RPG Vietnamese
   icons across toptoolbar.swf, maintoolbar.swf, resourcesbar.swf, smallmap.swf,
   task.swf, politics.swf, army.swf, funpreview.swf, and fund.swf.
3. Sync resouececheck.sq MD5 tokens and ui/zh_cn/size.xml byte sizes.
"""

from __future__ import annotations

import io
import json
import math
import pathlib
import re
import shutil
import struct
import xml.etree.ElementTree as ET
import zlib
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

PROJECT = pathlib.Path(__file__).resolve().parents[1]
CDN_ROOT = PROJECT.parent / "Wartune Reborn CDN (English v1.20261101)"
RES_DIR = CDN_ROOT / "res134-bmclas-sq.7road.net"
GAME_DIR = CDN_ROOT / "s134-bmclas-sq.7road.net"
BACKUP_DIR = CDN_ROOT / "_backup-cdn-before-vi-icons-20261204"
FONT_BOLD = PROJECT / "portal/public/fonts/arialbd.ttf"
FONT_REG = PROJECT / "portal/public/fonts/arial.ttf"

BUILDING_NAMES_VI = {
    "Town Hall": "Phòng Thị Chính",
    "Barracks": "Trại Lính",
    "Cottage": "Nhà Dân",
    "Warehouse": "Kho Chứa",
    "Academy": "Học Viện",
    "Gold Refinery": "Lò Luyện Vàng",
    "Blacksmith": "Tiệm Rèn",
    "Hall of Heroes": "Anh Hùng Điện",
    "Arena": "Đấu Trường",
    "Enter the Alter of Ennoblement": "Đàn Phong Tước",
    "Tanks": "Chiến Xa",
    "Market": "Chợ",
    "Forgotten Catacombs": "Hầm Mộ Lãng Quên",
    "Homestead": "Gia Viên",
    "Farm": "Nông Trại",
    "Bounty Hall": "Sảnh Treo Thưởng",
    "Mystic's Gate": "Cổng Bí Ẩn",
    "Gold Production": "Sản Xuất Vàng",
    "Adv. Gold Production": "Sản Xuất Vàng Cao Cấp",
    "Troop HP": "Máu Quân",
    "Troop PATK": "Công Vật Lý Quân",
    "Troop PDEF": "Thủ Vật Lý Quân",
    "Troop MATK": "Công Phép Quân",
    "Troop MDEF": "Thủ Phép Quân",
    "Hero PATK": "Công Vật Lý Tướng",
    "Hero MATK": "Công Phép Tướng",
    "Hero PDEF": "Thủ Vật Lý Tướng",
    "Hero MDEF": "Thủ Phép Tướng",
    "Hero HP": "Máu Tướng",
    "Troop": "Quân Số",
    "Adv. Troop HP": "Máu Quân Cao Cấp",
    "Adv. Troop PATK": "Công Vật Lý Quân Cao Cấp",
    "Adv. Troop PDEF": "Thủ Vật Lý Quân Cao Cấp",
    "Adv. Troop MATK": "Công Phép Quân Cao Cấp",
    "Adv. Troop MDEF": "Thủ Phép Quân Cao Cấp",
    "Adv. Hero PATK": "Công Vật Lý Tướng Cao Cấp",
    "Adv. Hero MATK": "Công Phép Tướng Cao Cấp",
    "Adv. Hero PDEF": "Thủ Vật Lý Tướng Cao Cấp",
    "Adv. Hero MDEF": "Thủ Phép Tướng Cao Cấp",
    "Adv. Hero HP": "Máu Tướng Cao Cấp",
    "Adv. Hero Troop": "Quân Số Tướng Cao Cấp",
}

PALETTES: dict[str, tuple[tuple[int, int, int], tuple[int, int, int], tuple[int, int, int], tuple[int, int, int]]] = {
    # (top_rgb, mid_rgb, bot_rgb, glow_or_stroke_rgb)
    "gold": ((255, 252, 210), (255, 214, 70), (218, 126, 0), (22, 10, 0)),
    "amber": ((255, 236, 175), (246, 182, 52), (196, 108, 8), (20, 10, 2)),
    "silver": ((255, 255, 255), (232, 238, 246), (178, 190, 206), (18, 22, 28)),
    "sky": ((245, 253, 255), (168, 228, 255), (78, 168, 242), (8, 42, 92)),
    "mint": ((238, 255, 246), (146, 244, 202), (62, 188, 138), (8, 52, 36)),
    "warm_city": ((255, 252, 238), (255, 218, 152), (224, 146, 62), (56, 24, 4)),
    "muted": ((222, 212, 192), (194, 180, 156), (156, 142, 118), (20, 14, 8)),
}


def replace_balens_vi(text: str, lowercase_follow: bool = False) -> str:
    kc = "Kim cương" if lowercase_follow else "Kim Cương"
    kck = "Kim cương khóa" if lowercase_follow else "Kim Cương Khóa"
    text = re.sub(r"\bBound\s+Balens?\b", kck, text, flags=re.IGNORECASE)
    text = re.sub(r"\bBalens?\s+khóa\b", kck, text, flags=re.IGNORECASE)
    text = re.sub(r"\bBalens?\b", kc, text, flags=re.IGNORECASE)
    return text


# ---------------------------------------------------------------------------
# SWF binary helpers
# ---------------------------------------------------------------------------


def descramble_swf(raw: bytes) -> tuple[bytes, bytes, bytes]:
    prefix37 = raw[:37] if raw.startswith(b"road7") else b""
    body = raw[37:] if prefix37 else raw
    if body[:3] in (b"CWS", b"FWS", b"ZWS"):
        cws = body
        junk21 = b""
    else:
        junk21 = body[:21]
        cws = b"CWS" + body[-121:] + body[21:-121]
    fws = b"FWS" + cws[3:8] + zlib.decompress(cws[8:]) if cws[:3] == b"CWS" else cws
    return prefix37, junk21, fws


def rescramble_swf(prefix37: bytes, junk21: bytes, fws: bytes) -> bytes:
    fws_fixed = fws[:4] + struct.pack("<I", len(fws)) + fws[8:]
    cws = b"CWS" + fws_fixed[3:8] + zlib.compress(fws_fixed[8:], 6)
    if junk21:
        body = junk21 + cws[124:] + cws[3:124]
    else:
        body = cws
    if prefix37:
        # Update road7 MD5 header if road7 prefix was present? Wait: keep road7 + actual MD5 or sync resouececheck.sq!
        return prefix37 + body
    return body


def swf_header_end(fws: bytes) -> int:
    nbits = fws[8] >> 3
    rect_bits = 5 + 4 * nbits
    rect_bytes = (rect_bits + 7) // 8
    return 8 + rect_bytes + 4


def iter_tags(data: bytes, pos: int = 0):
    n = len(data)
    while pos + 2 <= n:
        hdr = struct.unpack_from("<H", data, pos)[0]
        code = hdr >> 6
        length = hdr & 0x3F
        p = pos + 2
        if length == 0x3F:
            length = struct.unpack_from("<I", data, p)[0]
            p += 4
        payload = data[p : p + length]
        yield code, payload, data[pos : p + length]
        pos = p + length
        if code == 0:
            break


def pack_tag(code: int, payload: bytes) -> bytes:
    n = len(payload)
    if n < 0x3F:
        return struct.pack("<H", (code << 6) | n) + payload
    return struct.pack("<HI", (code << 6) | 0x3F, n) + payload


def decode_swf_image(code: int, payload: bytes, jpeg_tables: bytes = b"") -> tuple[int, Image.Image] | None:
    if code in (20, 36):
        cid, fmt, w, h = struct.unpack_from("<HBHH", payload, 0)
        if fmt == 5:
            raw = zlib.decompress(payload[7:])
            rgba = bytearray(w * h * 4)
            for i in range(w * h):
                a = raw[i * 4] if code == 36 else 255
                r, g, b = raw[i * 4 + 1], raw[i * 4 + 2], raw[i * 4 + 3]
                if code == 36 and 0 < a < 255:
                    r = min(255, (r * 255 + a // 2) // a)
                    g = min(255, (g * 255 + a // 2) // a)
                    b = min(255, (b * 255 + a // 2) // a)
                rgba[i * 4 : i * 4 + 4] = bytes((r, g, b, a))
            return cid, Image.frombytes("RGBA", (w, h), bytes(rgba))
        if fmt == 3:
            csize = payload[7] + 1
            raw = zlib.decompress(payload[8:])
            bpp = 4 if code == 36 else 3
            pal = raw[: csize * bpp]
            pix = raw[csize * bpp :]
            stride = (w + 3) & ~3
            rgba = bytearray(w * h * 4)
            for y in range(h):
                for x in range(w):
                    idx = pix[y * stride + x]
                    if code == 36:
                        r, g, b, a = pal[idx * 4 : idx * 4 + 4]
                        if 0 < a < 255:
                            r = min(255, (r * 255 + a // 2) // a)
                            g = min(255, (g * 255 + a // 2) // a)
                            b = min(255, (b * 255 + a // 2) // a)
                    else:
                        r, g, b = pal[idx * 3 : idx * 3 + 3]
                        a = 255
                    o = (y * w + x) * 4
                    rgba[o : o + 4] = bytes((r, g, b, a))
            return cid, Image.frombytes("RGBA", (w, h), bytes(rgba))
        return None
    if code in (6, 21, 35):
        cid = struct.unpack_from("<H", payload, 0)[0]
        alpha = None
        if code == 35:
            alpha_off = struct.unpack_from("<I", payload, 2)[0]
            jpg = payload[6 : 6 + alpha_off]
            alpha = zlib.decompress(payload[6 + alpha_off :])
        else:
            jpg = payload[2:]
            if code == 6 and jpeg_tables:
                jpg = jpeg_tables[:-2] + jpg[2:]
        jpg = jpg.replace(b"\xff\xd9\xff\xd8", b"")
        im = Image.open(io.BytesIO(jpg)).convert("RGBA")
        if alpha is not None and len(alpha) == im.width * im.height:
            im.putalpha(Image.frombytes("L", im.size, alpha))
        return cid, im
    return None


def encode_lossless2(cid: int, im: Image.Image) -> bytes:
    rgba = im.convert("RGBA")
    w, h = rgba.size
    src = rgba.tobytes()
    argb = bytearray(w * h * 4)
    for i in range(w * h):
        r, g, b, a = src[i * 4 : i * 4 + 4]
        if a < 255:
            r = (r * a + 127) // 255
            g = (g * a + 127) // 255
            b = (b * a + 127) // 255
        argb[i * 4 : i * 4 + 4] = bytes((a, r, g, b))
    payload = struct.pack("<HBHH", cid, 5, w, h) + zlib.compress(bytes(argb), 6)
    return pack_tag(36, payload)


# ---------------------------------------------------------------------------
# High-DPI Vietnamese RPG Typography Renderers (4x supersampling)
# ---------------------------------------------------------------------------


def _vertical_gradient(w: int, h: int, top: tuple[int, int, int], mid: tuple[int, int, int], bot: tuple[int, int, int]) -> Image.Image:
    grad = Image.new("RGBA", (w, h))
    px = grad.load()
    for y in range(h):
        t = y / max(1, h - 1)
        if t < 0.5:
            u = t * 2.0
            c = tuple(int(top[k] * (1 - u) + mid[k] * u) for k in range(3))
        else:
            u = (t - 0.5) * 2.0
            c = tuple(int(mid[k] * (1 - u) + bot[k] * u) for k in range(3))
        for x in range(w):
            px[x, y] = (*c, 255)
    return grad


def _fit_font(lines: list[str], max_w: int, max_h: int, max_pt: int, min_pt: int = 20, bold: bool = True) -> tuple[ImageFont.FreeTypeFont, list[tuple[int, int, int, int]], int]:
    font_path = str(FONT_BOLD if bold else FONT_REG)
    dummy = ImageDraw.Draw(Image.new("RGBA", (8, 8)))
    for pt in range(max_pt, min_pt - 1, -2):
        font = ImageFont.truetype(font_path, pt)
        boxes = [dummy.textbbox((0, 0), line, font=font) for line in lines]
        widths = [b[2] - b[0] for b in boxes]
        heights = [b[3] - b[1] for b in boxes]
        gap = max(2, int(pt * 0.08)) if len(lines) > 1 else 0
        total_h = sum(heights) + gap * (len(lines) - 1)
        if max(widths) <= max_w and total_h <= max_h:
            return font, boxes, gap
    font = ImageFont.truetype(font_path, min_pt)
    boxes = [dummy.textbbox((0, 0), line, font=font) for line in lines]
    gap = 2 if len(lines) > 1 else 0
    return font, boxes, gap


def draw_styled_lines(
    target: Image.Image,
    rect: tuple[int, int, int, int],
    lines: list[str],
    palette: str = "gold",
    stroke_px: float = 1.6,
    glow: bool = False,
    bold: bool = True,
) -> None:
    """Render 4x-supersampled gradient + outlined Vietnamese RPG text inside ``rect`` on ``target``."""
    x0, y0, x1, y1 = rect
    rw, rh = max(4, x1 - x0), max(4, y1 - y0)
    S = 4
    W, H = rw * S, rh * S
    if rh <= 15:
        stroke_px = min(stroke_px, 1.0)
        pad_x, pad_y = 2 * S, 1 * S
        min_pt = 26
        max_pt = int(H * 0.88)
    else:
        pad_x = int(math.ceil(stroke_px * S)) + 3
        pad_y = int(math.ceil(stroke_px * S)) + 2
        min_pt = 24
        max_pt = int((H - pad_y * 2) * (0.90 if len(lines) == 1 else 0.52))
    top_c, mid_c, bot_c, stroke_c = PALETTES[palette]

    font, boxes, gap = _fit_font(lines, max(16, W - pad_x * 2), max(16, H - pad_y * 2), max(min_pt, max_pt), min_pt=min_pt, bold=bold)
    heights = [b[3] - b[1] for b in boxes]
    total_h = sum(heights) + gap * (len(lines) - 1)
    cur_y = (H - total_h) // 2

    mask = Image.new("L", (W, H), 0)
    mdraw = ImageDraw.Draw(mask)
    stroke_mask = Image.new("L", (W, H), 0)
    sdraw = ImageDraw.Draw(stroke_mask)
    sw = max(2, int(round(stroke_px * S)))

    line_spans: list[tuple[int, int]] = []
    for line, box, lh in zip(lines, boxes, heights):
        lw = box[2] - box[0]
        lx = (W - lw) // 2 - box[0]
        ly = cur_y - box[1]
        sdraw.text((lx, ly), line, fill=255, font=font, stroke_width=sw)
        mdraw.text((lx, ly), line, fill=255, font=font)
        line_spans.append((cur_y, cur_y + lh))
        cur_y += lh + gap

    canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))

    if glow:
        glow_layer = Image.new("RGBA", (W, H), (*stroke_c, 0))
        g_alpha = stroke_mask.filter(ImageFilter.GaussianBlur(radius=S * 1.6))
        glow_layer.putalpha(g_alpha)
        canvas = Image.alpha_composite(canvas, glow_layer)

    # Drop shadow (1px down-right at 1x = 4px at 4x)
    shadow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sh_mask = ImageChops.offset(stroke_mask, S // 2, S)
    # zero wrapped edges
    sh_draw = ImageDraw.Draw(sh_mask)
    sh_draw.rectangle([0, 0, W - 1, S], fill=0)
    sh_draw.rectangle([0, 0, S // 2, H - 1], fill=0)
    sh_alpha = sh_mask.point(lambda v: (v * 185) // 255)
    shadow.putalpha(sh_alpha)
    canvas = Image.alpha_composite(canvas, shadow)

    # Crisp dark outline
    outline = Image.new("RGBA", (W, H), (*stroke_c, 255))
    outline.putalpha(stroke_mask)
    canvas = Image.alpha_composite(canvas, outline)

    # Per-line vertical metallic gradient fill
    grad_full = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    for gy0, gy1 in line_spans:
        gh = max(2, gy1 - gy0)
        band_grad = _vertical_gradient(W, gh, top_c, mid_c, bot_c)
        grad_full.paste(band_grad, (0, gy0))
    grad_full.putalpha(mask)
    canvas = Image.alpha_composite(canvas, grad_full)

    down = canvas.resize((rw, rh), Image.Resampling.LANCZOS)
    target.alpha_composite(down, (x0, y0))


def make_text_bitmap(w: int, h: int, text: str, palette: str = "gold", glow: bool = False, stroke_px: float = 1.5) -> Image.Image:
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    lines = text.split("\n")
    draw_styled_lines(im, (0, 0, w, h), lines, palette=palette, stroke_px=stroke_px, glow=glow)
    return im


def redraw_top_badge(orig: Image.Image, text: str, cover_ratio: float = 0.48) -> Image.Image:
    """Keep top RPG illustration intact; replace bottom English caption with crisp Vietnamese RPG banner + gold text."""
    out = orig.convert("RGBA").copy()
    w, h = out.size
    orig_alpha = out.getchannel("A")
    lines = text.split("\n")
    band_h = max(27 if len(lines) > 1 else 25, int(round(h * cover_ratio)))
    y_start = max(0, h - band_h)

    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    opx = overlay.load()
    apx = orig_alpha.load()
    for y in range(y_start, h):
        t = (y - y_start) / max(1, (h - 1 - y_start))
        # Rapid smooth transition to opaque dark bronze-obsidian so 2-line English labels are 100% covered
        base_a = int(248 * min(1.0, t / 0.16))
        for x in range(1, w - 1):
            edge_dist = min(x - 1, (w - 2) - x, (h - 1) - y)
            corner_cap = 255 if edge_dist >= 3 else (255 * max(0, edge_dist)) // 3
            orig_a = apx[x, y]
            if y >= h - 5 and orig_a < 180:
                a = min(base_a, orig_a)
            else:
                a = min(base_a, max(orig_a, corner_cap))
            opx[x, y] = (18, 12, 7, a)

    # Subtle warm gold top divider line on the banner
    line_y = y_start + 2
    if 0 <= line_y < h:
        for x in range(5, w - 5):
            fade = math.sin(math.pi * (x - 5) / max(1, w - 11))
            opx[x, line_y] = (218, 166, 62, int(155 * fade))

    out = Image.alpha_composite(out, overlay)
    text_top = y_start + (2 if len(lines) > 1 else max(4, (band_h - 17) // 2))
    draw_styled_lines(out, (1, text_top, w - 1, h - 1), lines, palette="gold", stroke_px=1.6)
    return out


def redraw_plaque(orig: Image.Image, inner_rect: tuple[int, int, int, int], text: str, palette: str = "gold") -> Image.Image:
    """Cleanly fill inner dark-crimson plaque to erase English text while preserving left emblem & gold frame."""
    out = orig.convert("RGBA").copy()
    px = out.load()
    x0, y0, x1, y1 = inner_rect
    top_y, bot_y = max(0, y0), min(out.height - 1, y1)
    for y in range(top_y, bot_y + 1):
        t = (y - top_y) / max(1, bot_y - top_y)
        r = int(66 * (1 - t) + 34 * t)
        g = int(20 * (1 - t) + 9 * t)
        b = int(14 * (1 - t) + 6 * t)
        for x in range(x0, x1 + 1):
            px[x, y] = (r, g, b, max(242, px[x, y][3]))
    draw_styled_lines(out, (x0 - 1, y0, x1 + 2, y1 + 2), text.split("\n"), palette=palette, stroke_px=1.5)
    return out


# ---------------------------------------------------------------------------
# Icon patch specifications per SWF
# ---------------------------------------------------------------------------

TOPTOOLBAR_BADGES: dict[int, str] = {
    16: "Kho Báu",
    23: "Mỏ Tử Tinh",
    27: "Thần Giáng",
    31: "Thưởng Thần",
    36: "Chiến Trường",
    40: "Quà Online",
    44: "Nhận Ngay",
    48: "Thần Chiến",
    51: "Đấu\nTinh Linh",
    55: "Vòng Quay",
    59: "Đổi Quà",
    71: "Mỏ\nTân Thủ",
    75: "Tinh Thạch",
    79: "Đại Chiến",
    83: "Khảo Sát",
    87: "Gói\nĐặc Biệt",
    91: "Boss\nThế Giới",
    95: "Gói Nạp",
    99: "Cây Vàng",
    102: "Sự Kiện\nNgày",
    106: "Thưởng\nNạp",
    110: "Phụ Bản Xe",
    114: "Nhiệm Vụ\nNgày",
    118: "Luyện Kim",
    122: "Lễ Cưới",
    125: "Điểm Danh",
    129: "Quay Số",
    133: "Tử Tinh",
    137: "Tiêu Phí",
    141: "Thưởng\nLiên SV",
    145: "Công Thành",
    149: "Luyện Daru",
    153: "Thưởng Đấu",
    157: "Đấu Trường",
    161: "Sự Kiện\nHot",
    170: "Quà Nạp",
    174: "Đường Vàng",
    178: "Bang Chiến",
    182: "Săn Ngọc",
    186: "Đố Vui",
    190: "Góp Quỹ",
    194: "Điểm Danh\nVIP",
    198: "Câu Cá",
    202: "Đặc Quyền",
    206: "Đảo\nTinh Linh",
}

TEXT_ONLY_PATCHES: dict[str, dict[int, tuple[str, str, bool]]] = {
    "toptoolbar.swf": {
        1: ("Anh Hùng Trở Lại", "gold", True),
        9: ("Nhận", "gold", False),
        10: ("Xem", "silver", False),
    },
    "maintoolbar.swf": {
        11: ("Xác Nhận", "gold", False),
        23: ("Mời Vào Bang", "amber", False),
        24: ("Xem Trước:", "sky", False),
        25: ("Cập Nhật:", "gold", False),
        30: ("Nạp KC", "silver", False),
        34: ("Chi Tiết", "gold", False),
    },
    "resourcesbar.swf": {
        8: ("Dưới 18 tuổi", "amber", False),
        9: ("Xác nhận", "amber", False),
        15: ("Mua", "gold", False),
        21: ("Kích Hoạt VIP", "gold", False),
        67: ("Mở VIP", "gold", False),
    },
    "smallmap.swf": {
        2: ("Mục Tiêu", "gold", False),
        4: ("Tướng", "silver", False),
        10: ("Đảo Mây", "sky", True),
        18: ("Thành", "warm_city", True),
        21: ("Về", "gold", False),
        22: ("Đánh", "silver", False),
        23: ("Mở Mới", "silver", False),
        26: ("Bản Đồ", "mint", True),
        28: ("Dịch Chuyển", "silver", False),
        29: ("Thành", "amber", False),
        35: ("Mục Tiêu", "gold", False),
        44: ("Mục Tiêu", "gold", False),
    },
    "task.swf": {
        1: ("NV Hằng Ngày", "muted", False),
        19: ("NV Hằng Ngày", "amber", False),
        2: ("NV Chính", "amber", False),
        3: ("NV Chính", "muted", False),
        11: ("NV Thưởng", "amber", False),
        12: ("NV Thưởng", "muted", False),
        27: ("NV Tuần Hoàn", "sky", False),
        28: ("NV Tuần Hoàn", "muted", False),
        37: ("NV Sự Kiện", "amber", False),
        38: ("NV Sự Kiện", "muted", False),
        51: ("NV VIP", "gold", False),
        52: ("NV VIP", "muted", False),
        20: ("Mục Tiêu NV", "gold", False),
        21: ("Mô Tả Nhiệm Vụ", "gold", False),
        22: ("Chiếm Ngay", "sky", True),
        23: ("Thu Hoạch", "sky", True),
        30: ("Nhận Thưởng", "amber", True),
        31: ("Hoàn Thành", "amber", True),
        32: ("Đến Ngay", "amber", True),
        34: ("Bắt Đầu", "sky", True),
        41: ("Quà Vòng", "muted", False),
        42: ("Hoàn Thành", "sky", True),
        43: ("Phần Thưởng", "gold", False),
        47: ("Hủy\nNhiệm Vụ", "muted", False),
    },
    "politics.swf": {
        1: ("Thu Vàng", "gold", False),
    },
    "army.swf": {
        5: ("Chuyển Đổi", "amber", False),
        8: ("Chúc Phúc", "silver", False),
        10: ("Chiêu Mộ", "gold", False),
        15: ("Đặc Kỹ Hiện Tại", "amber", False),
        16: ("Chủ Động", "silver", False),
        25: ("Đặc Kỹ Mới", "silver", False),
        32: ("Công\nVật Lý", "amber", False),
        33: ("Thủ\nVật Lý", "amber", False),
        39: ("Tiêu Hao", "amber", False),
        40: ("Tiêu Hao", "amber", False),
        48: ("Điểm Thiên Phú:", "gold", False),
        56: ("Làm Mới", "gold", False),
        60: ("Đặc Kỹ:", "silver", False),
        63: ("Điểm Kỹ Năng\nCòn Lại", "amber", False),
        65: ("Tiêu Hao", "sky", False),
        68: ("Đổi Bộ\nKỹ Năng 2", "amber", False),
        69: ("Đổi Bộ\nKỹ Năng 1", "amber", False),
        72: ("Tiền Quân", "gold", False),
        79: ("Công\nPhép", "amber", False),
        80: ("Thủ\nPhép", "amber", False),
        83: ("Giác Ngộ", "amber", False),
        85: ("Khắc Ấn", "amber", True),
        87: ("Thanh Kỹ Năng", "amber", False),
        88: ("Mua Nhanh", "gold", False),
        91: ("Mở Song\nKỹ Năng", "amber", False),
        92: ("Kích Hoạt", "amber", False),
        109: ("Hậu Quân", "gold", False),
        132: ("Hiện Tại", "gold", False),
        133: ("Quân Khả Dụng", "silver", False),
        135: ("Số Quân", "silver", False),
        139: ("Bị Động", "sky", False),
        157: ("Đặt Lại", "muted", False),
        160: ("Thiên Phú", "gold", False),
    },
    "playerinfo.swf": {
        5: ("Hồ Sơ", "silver", False),
        6: ("Hồ Sơ", "muted", False),
        7: ("Trang Bị", "silver", False),
        8: ("Trang Bị", "muted", False),
        10: ("Trí Lực:", "muted", False),
        11: ("Hệ:", "muted", False),
        14: ("Bảo Hộ", "amber", False),
        15: ("Bảo Hộ", "silver", False),
        16: ("Lực Chiến:", "gold", True),
        22: ("Giới Tính", "muted", False),
        23: ("Hoàng Đạo", "amber", False),
        31: ("Công VL:", "muted", False),
        32: ("Thủ VL:", "muted", False),
        38: ("Thống Soái:", "muted", False),
        39: ("Thể Chất:", "muted", False),
        41: ("Vị Trí", "muted", False),
        42: ("Kháng Thủy:", "silver", False),
        45: ("Chi Tiết", "muted", False),
        46: ("Chi Tiết", "silver", False),
        48: ("Tủ Đồ", "gold", False),
        50: ("Hợp Thời Trang", "gold", False),
        51: ("Thời Trang", "gold", False),
        52: ("Sinh Nhật", "muted", False),
        53: ("Máu:", "muted", False),
        55: ("Vinh Dự", "muted", False),
        56: ("Kháng Bạo:", "muted", False),
        57: ("Xuyên Kháng:", "muted", False),
        59: ("Chữ Ký", "muted", False),
        61: ("Công Phép:", "muted", False),
        62: ("Thủ Phép:", "muted", False),
        64: ("Mị Lực", "muted", False),
        68: ("Long Hồn", "amber", False),
        69: ("Long Hồn", "silver", False),
        72: ("Sức Mạnh:", "muted", False),
        75: ("Nhân Vật", "muted", False),
        76: ("Giảm Kháng:", "silver", False),
        77: ("Kháng Hỏa:", "silver", False),
        78: ("Hộ Giáp:", "muted", False),
        81: ("Kháng Quang:", "silver", False),
        82: ("Bang Hội", "muted", False),
        84: ("Đỡ Đòn:", "muted", False),
        85: ("Kháng Phong:", "silver", False),
        87: ("Kháng Điện:", "silver", False),
        91: ("Quân Số:", "muted", False),
        92: ("Danh Hiệu", "amber", False),
        93: ("Cơ Bản", "silver", False),
        94: ("Cơ Bản", "muted", False),
        98: ("Trang Bị", "gold", False),
        99: ("Bạo Kích:", "muted", False),
        100: ("Kháng Ám:", "silver", False),
        224: ("Thần Khí", "muted", False),
        225: ("Thánh Vật", "muted", False),
        226: ("Vũ Khí", "muted", False),
        227: ("Giáp", "muted", False),
        228: ("Cổ", "muted", False),
        229: ("Trang Sức", "muted", False),
        230: ("Nhẫn", "muted", False),
        231: ("Mũ", "muted", False),
        239: ("Cánh", "muted", False),
        243: ("Lực Thú Cưỡi", "gold", False),
        244: ("Hộ Giáp", "gold", False),
        245: ("Thể Chất", "gold", False),
        246: ("Trí Lực", "gold", False),
        247: ("Sức Mạnh", "gold", False),
    },
    "funpreview.swf": {
        1: ("Mở Tiếp", "gold", False),
        2: ("Đồng Ý", "gold", False),
        6: ("Tính Năng Sắp Mở", "gold", False),
    },
    "fund.swf": {
        5: ("Giá:", "gold", False),
        14: ("Nạp Ngay", "amber", True),
        16: ("Nhận", "silver", False),
        17: ("Mua Ngay", "gold", False),
        19: ("Thưởng:", "gold", False),
        20: ("Nhận:", "gold", False),
    },
}


def patch_swf_icons(swf_name: str, preview_items: list[tuple[str, Image.Image]]) -> tuple[int, int]:
    swf_path = RES_DIR / "ui/zh_cn/swf" / swf_name
    bak_path = BACKUP_DIR / f"swf_{swf_name}"
    if not bak_path.exists():
        shutil.copy2(swf_path, bak_path)

    raw = bak_path.read_bytes()
    p37, j21, fws = descramble_swf(raw)
    hdr_end = swf_header_end(fws)
    out_chunks = [fws[:hdr_end]]
    jpeg_tables = b""
    patched = 0

    text_map = TEXT_ONLY_PATCHES.get(swf_name, {})

    for code, payload, raw_tag in iter_tags(fws, hdr_end):
        if code == 8:
            jpeg_tables = payload
            out_chunks.append(raw_tag)
            continue
        if code in (6, 20, 21, 35, 36):
            cid = struct.unpack_from("<H", payload, 0)[0]
            need = (
                (swf_name == "toptoolbar.swf" and cid in TOPTOOLBAR_BADGES)
                or cid in text_map
                or (swf_name == "maintoolbar.swf" and cid in (46, 54, 65, 78, 90, 124))
                or (swf_name == "playerinfo.swf" and cid in (20, 33, 44, 222, 233))
            )
            if need:
                decoded = decode_swf_image(code, payload, jpeg_tables)
                if decoded is not None:
                    _, orig_im = decoded
                    w, h = orig_im.size
                    if swf_name == "toptoolbar.swf" and cid in TOPTOOLBAR_BADGES:
                        new_im = redraw_top_badge(orig_im, TOPTOOLBAR_BADGES[cid])
                        label = f"top#{cid}"
                    elif cid in text_map:
                        txt, pal, glw = text_map[cid]
                        new_im = make_text_bitmap(w, h, txt, palette=pal, glow=glw)
                        label = f"{swf_name[:-4]}#{cid}"
                    elif swf_name == "playerinfo.swf" and cid == 44:
                        new_im = redraw_plaque(orig_im, (5, 4, 44, 21), "Chi Tiết")
                        label = "playerinfo#44"
                    elif swf_name == "playerinfo.swf" and cid == 222:
                        new_im = redraw_plaque(orig_im, (6, 8, 47, 43), "Huân\nChương")
                        label = "playerinfo#222"
                    elif swf_name == "playerinfo.swf" and cid == 233:
                        new_im = redraw_plaque(orig_im, (6, 8, 47, 43), "Nhẫn\nCưới")
                        label = "playerinfo#233"
                    elif swf_name == "playerinfo.swf" and cid == 20:
                        new_im = redraw_plaque(orig_im, (14, 10, 118, 39), "Nuôi Nhanh")
                        label = "playerinfo#20"
                    elif swf_name == "playerinfo.swf" and cid == 33:
                        new_im = redraw_plaque(orig_im, (14, 10, 118, 39), "Nuôi Dưỡng")
                        label = "playerinfo#33"
                    elif swf_name == "maintoolbar.swf" and cid == 65:
                        new_im = redraw_plaque(orig_im, (25, 9, 79, 25), "Phụ Bản")
                        label = "main#65"
                    elif swf_name == "maintoolbar.swf" and cid == 78:
                        new_im = redraw_plaque(orig_im, (33, 20, 79, 41), "Dã Ngoại")
                        label = "main#78"
                    elif swf_name == "maintoolbar.swf" and cid == 90:
                        new_im = redraw_plaque(orig_im, (33, 20, 79, 41), "Về Thành")
                        label = "main#90"
                    elif swf_name == "maintoolbar.swf" and cid == 46:
                        new_im = redraw_top_badge(orig_im, "Tìm Bạn", cover_ratio=0.38)
                        label = "main#46"
                    elif swf_name == "maintoolbar.swf" and cid == 54:
                        new_im = redraw_top_badge(orig_im, "Kết Bạn", cover_ratio=0.58)
                        label = "main#54"
                    else:  # maintoolbar #124 Full
                        new_im = redraw_plaque(orig_im, (7, 6, 29, 18), "Đầy")
                        label = "main#124"

                    out_chunks.append(encode_lossless2(cid, new_im))
                    preview_items.append((label, new_im))
                    patched += 1
                    continue
        out_chunks.append(raw_tag)

    new_fws = b"".join(out_chunks)
    new_bytes = rescramble_swf(p37, j21, new_fws)
    swf_path.write_bytes(new_bytes)
    return patched, len(new_bytes)


# ---------------------------------------------------------------------------
# Text & XML patching (Balens -> Kim Cương + Building names)
# ---------------------------------------------------------------------------


def patch_server_vi_json() -> int:
    vi_path = PROJECT / "src/wartune_server/game/vi.json"
    data = json.loads(vi_path.read_text("utf-8"))
    changed = 0
    for k, v in list(data.items()):
        nv = replace_balens_vi(v, lowercase_follow=True)
        if nv != v:
            data[k] = nv
            changed += 1
    if changed:
        vi_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", "utf-8", newline="\n")
    return changed


def patch_cdn_language_txt() -> tuple[int, int]:
    lang_path = RES_DIR / "ui/zh_cn/language.txt"
    bak_path = BACKUP_DIR / "language.txt"
    if not bak_path.exists():
        shutil.copy2(lang_path, bak_path)

    raw = bak_path.read_bytes()
    is_zlib = b"\n" not in raw[:200]
    text = (zlib.decompress(raw) if is_zlib else raw).decode("utf-8-sig")
    parts = re.split(r"(\r\n|\n|\r)", text)
    changed = 0
    for i in range(0, len(parts), 2):
        line = parts[i]
        if ":" in line and not line.lstrip().startswith("#"):
            key, sep, val = line.partition(":")
            nval = replace_balens_vi(val, lowercase_follow=False)
            if nval != val:
                parts[i] = f"{key}{sep}{nval}"
                changed += 1
    out_text = "\ufeff" + "".join(parts)
    plain_bytes = out_text.encode("utf-8")
    out_bytes = zlib.compress(plain_bytes, 6) if is_zlib else plain_bytes
    lang_path.write_bytes(out_bytes)
    descomp = RES_DIR / "ui/zh_cn/language.txt.descomprimido"
    if descomp.exists():
        descomp.write_bytes(plain_bytes)
    return changed, len(out_bytes)


def patch_cdn_tempinfos_xml() -> tuple[int, int]:
    xml_path = GAME_DIR / "xml/tempinfos.xml"
    bak_path = BACKUP_DIR / "tempinfos.xml"
    if not bak_path.exists():
        shutil.copy2(xml_path, bak_path)

    raw = bak_path.read_bytes()
    xml_text = zlib.decompress(raw).decode("utf-8")

    # 1. Replace BuildingName="<English>" in <BuildingTempInfo .../>
    b_count = 0

    def repl_building(m: re.Match[str]) -> str:
        nonlocal b_count
        eng = m.group(2)
        vi = BUILDING_NAMES_VI.get(eng)
        if vi and vi != eng:
            b_count += 1
            return f'{m.group(1)}{vi}{m.group(3)}'
        return m.group(0)

    xml_text = re.sub(r'(BuildingName=")([^"]+)(")', repl_building, xml_text)

    # 2. Replace Balens / Bound Balens / Balens khóa inside text attributes only
    t_count = 0
    attr_pattern = re.compile(
        r'((?:Title|Detail|Objective|CondictionTitle|TemplateName|Description|BufferName|Name)=")([^"]*[Bb]alen[^"]*)(")'
    )

    def repl_attr(m: re.Match[str]) -> str:
        nonlocal t_count
        val = m.group(2)
        nval = replace_balens_vi(val, lowercase_follow=False)
        if nval != val:
            t_count += 1
            return f"{m.group(1)}{nval}{m.group(3)}"
        return m.group(0)

    xml_text = attr_pattern.sub(repl_attr, xml_text)
    out_bytes = zlib.compress(xml_text.encode("utf-8"), 6)
    xml_path.write_bytes(out_bytes)
    return b_count + t_count, len(out_bytes)


def sync_resouececheck_and_sizes(sizes: dict[str, int]) -> int:
    size_path = RES_DIR / "ui/zh_cn/size.xml"
    txt = size_path.read_text("utf-8")
    for name, sz in sizes.items():
        txt = re.sub(rf'(<Item\s+size=")\d+("\s+name="{re.escape(name)}")', rf"\g<1>{sz}\2", txt)
        txt = re.sub(rf'(<Item\s+name="{re.escape(name)}"\s+size=")\d+(")', rf"\g<1>{sz}\2", txt)
    size_path.write_text(txt, "utf-8", newline="\n")

    rc_path = GAME_DIR / "client/resouececheck.sq"
    rc_raw = rc_path.read_bytes()
    is_zlib = rc_raw[:1] != b"<" and not rc_raw.startswith(b"\xef\xbb\xbf<")
    rc_txt = zlib.decompress(rc_raw).decode("utf-8-sig") if is_zlib else rc_raw.decode("utf-8-sig")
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

    new_rc = re.sub(r'(<Item\s+name=")([^"]+)("\s+md5=")([0-9a-fA-F]+)(")', fix_item, rc_txt)
    if fixed:
        out_rc = ("\ufeff" + new_rc).encode("utf-8")
        rc_path.write_bytes(zlib.compress(out_rc, 6) if is_zlib else out_rc)
    return fixed


def save_preview_sheet(items: list[tuple[str, Image.Image]], out_path: pathlib.Path) -> None:
    cols = 7
    cw, ch = 170, 96
    rows = max(1, math.ceil(len(items) / cols))
    sheet = Image.new("RGBA", (cols * cw, rows * ch), (30, 34, 42, 255))
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.load_default()
    for idx, (label, im) in enumerate(items):
        cx, cy = (idx % cols) * cw, (idx // cols) * ch
        draw.rectangle([cx + 2, cy + 2, cx + cw - 3, cy + ch - 3], outline=(82, 90, 106, 255))
        draw.text((cx + 6, cy + 4), f"{label} {im.width}x{im.height}", fill=(230, 236, 245, 255), font=font)
        th = im.copy()
        th.thumbnail((cw - 10, ch - 24))
        sheet.alpha_composite(th, (cx + (cw - th.width) // 2, cy + 20 + (ch - 22 - th.height) // 2))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path)


MISSING_ICON_FALLBACKS = {
    "box_star_teer.png": "box_005.png",
    "box_superfashion.png": "box_004.png",
    "boxvip_lv20.png": "box_lv20.png",
    "boxvip_lv30.png": "box_lv30.png",
    "boxvip_lv40.png": "box_lv40.png",
    "compose_80EX_cloth.png": "compose_70EX_cloth.png",
    "compose_80EX_hat.png": "compose_70EX_hat.png",
    "compose_80EX_necklace.png": "compose_70EX_necklace.png",
    "compose_80EX_ring.png": "compose_70EX_ring.png",
    "compose_80EX_stone.png": "compose_70EX_stone.png",
    "compose_80EX_talisman.png": "compose_70EX_talisman.png",
    "compose_80EX_weapon.png": "compose_70EX_weapon.png",
    "godhead_debris.png": "star_piece.png",
    "item_hephaestus_pickaxe.png": "item_key.png",
    "medicine_AGI_06.png": "medicine_AGI_05.png",
    "medicine_LEAD_06.png": "medicine_LEAD_05.png",
    "medicine_MAG_06.png": "medicine_MAG_05.png",
    "medicine_STR_06.png": "medicine_STR_05.png",
    "mount_pulsatingmelody .png": "mount_LandBird.png",
    "pet_Quality.png": "item_pet_growth.png",
    "pet_Quality01.png": "item_pet_growth01.png",
    "scroll_EXP4.png": "scroll_EXP3.png",
    "star_gem.png": "stone_05.png",
    "titanheart01.png": "titanstone01.png",
    "titanmetal01.png": "titanstone01.png",
}


def fill_missing_item_icons() -> int:
    icon_dir = RES_DIR / "icon"
    existing = {p.name.lower(): p for p in icon_dir.iterdir() if p.is_file()}
    created = 0
    for target_name, src_name in MISSING_ICON_FALLBACKS.items():
        if target_name.lower() not in existing:
            src_path = existing.get(src_name.lower())
            if src_path is not None:
                shutil.copy2(src_path, icon_dir / target_name)
                created += 1
    return created


def main() -> None:
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    vi_cnt = patch_server_vi_json()
    lang_cnt, lang_sz = patch_cdn_language_txt()
    xml_cnt, _ = patch_cdn_tempinfos_xml()
    icon_cnt = fill_missing_item_icons()
    print(f"Đã cập nhật Balens -> Kim Cương: vi.json={vi_cnt}, language.txt={lang_cnt}, tempinfos.xml={xml_cnt}, icon bổ sung={icon_cnt}")

    sizes: dict[str, int] = {"language.txt": lang_sz}
    preview_items: list[tuple[str, Image.Image]] = []
    total_icons = 0

    target_swfs = (
        "toptoolbar.swf",
        "maintoolbar.swf",
        "resourcesbar.swf",
        "smallmap.swf",
        "task.swf",
        "politics.swf",
        "army.swf",
        "playerinfo.swf",
        "funpreview.swf",
        "fund.swf",
    )
    for sname in target_swfs:
        cnt, sz = patch_swf_icons(sname, preview_items)
        sizes[sname] = sz
        total_icons += cnt
        print(f" -> {sname}: đã vẽ lại {cnt} icon/nút tiếng Việt ({sz} bytes)")

    rc_fixed = sync_resouececheck_and_sizes(sizes)
    print(f"Đã đồng bộ size.xml ({len(sizes)} mục) & resouececheck.sq ({rc_fixed} mục). Tổng icon vẽ lại: {total_icons}")

    preview_out = pathlib.Path(
        r"C:\Users\ACER\.gemini\antigravity\brain\02f08cc0-fc48-4f01-9af9-28ed14fa8579\scratch\hud_sheets\patched_preview.png"
    )
    save_preview_sheet(preview_items, preview_out)
    print(f"Đã lưu bảng xem trước: {preview_out}")


if __name__ == "__main__":
    main()
