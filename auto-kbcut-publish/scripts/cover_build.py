# -*- coding: utf-8 -*-
"""AI 底图封面压字：3:4 竖版（两行）/ 4:3 横版（三行）。

底图由 gpt-image-2 图生图生成、**画面里不带任何文字**；本脚本只负责压标题和身份栏。
同一张底图可复用到多条视频，换标题不重出图。

    python cover_build.py --aspect 3:4 --base base_final.png --out a.png \
        --line1 "客户不回你" --line2 "是因为你不够专业"

    python cover_build.py --aspect 4:3 --base base_wide.png --out b.png \
        --line1 "客户不回你" --line2 "不是嫌你贵" --line3 "是你不专业"

版式定稿见 references/cover-layout.md。
"""
import argparse
import os
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent                     # …/laoqin-koubo
PRESET_FONTS = REPO / "kbcut-style" / "assets" / "frame-presets" / "founder-interview" / "fonts"
WIN_FONTS = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
USER_FONTS = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "Windows" / "Fonts"

GOLD = (249, 191, 37)
WHITE = (255, 255, 255)

# 画幅配置：几何全部来自 2026-11-03 定稿
ASPECTS = {
    "3:4": dict(
        size=(1080, 1440), side=73, text_right=None, top=101,
        budget=0.208, lines=2, sizing="uniform", gap_max=0.5,
        card_top=0.645, name_px=38, det_px=22,
    ),
    "4:3": dict(
        # 2026-11-04 用户：横版标题右侧别压到头发 → 文本列从 790 收到 730，字距封顶 0.12 字号
        size=(1440, 1080), side=64, text_right=730, top=150,
        budget=0.379, lines=3, sizing="perline", gap_max=0.12,
        card_top=0.545, name_px=34, det_px=20,
    ),
}


def find_font(name, extra_dirs=()):
    for d in list(extra_dirs) + [PRESET_FONTS, USER_FONTS, WIN_FONTS]:
        if not d:
            continue
        p = Path(d) / name
        if p.exists():
            return str(p)
    raise SystemExit(f"找不到字体 {name}，用 --font-* 指定，或把字体放进 {PRESET_FONTS}")


def split_parts(line):
    """'是我**先降价**' -> [('是我',False),('先降价',True)]"""
    out, acc = [], False
    for chunk in line.split("**"):
        if chunk:
            out.append((chunk, acc))
        acc = not acc
    return out


def chars_of(parts):
    return [(ch, a) for text, a in parts for ch in text]


def unit_of(c):
    """字宽单位：汉字 1、数字/字母 0.62、空格 0.3（未使用，保留给外部调用）"""
    if "\u4e00" <= c <= "\u9fff":
        return 1.0
    return 0.30 if c.isspace() else 0.62


class Cover:
    def __init__(self, aspect, font_title, font_name, font_detail, accent=None):
        cfg = ASPECTS[aspect]
        self.cfg = cfg
        self.aspect = aspect
        self.W, self.H = cfg["size"]
        self.SIDE = cfg["side"]
        self.TEXT_RIGHT = cfg["text_right"] or (self.W - cfg["side"])
        self.TOP = cfg["top"]
        self.F_TITLE = font_title
        self.F_NAME = font_name
        self.F_DETAIL = font_detail
        self.accent = accent or WHITE

    # ---------- 字号 ----------
    def _units(self, lines_chars):
        """字宽单位按字体实测：同一类字统一取代表字，避免「一」「的」把整行顶大。"""
        probe = ImageFont.truetype(self.F_TITLE, 100)
        d = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
        u_cjk = d.textlength("国", font=probe) / 100.0
        u_lat = d.textlength("A", font=probe) / 100.0
        u_sp = d.textlength(" ", font=probe) / 100.0
        out = []
        for ch in lines_chars:
            u = 0.0
            for c, _ in ch:
                u += u_sp if c.isspace() else (u_cjk if "\u4e00" <= c <= "\u9fff" else u_lat)
            out.append(u)
        return out

    def plan_sizes(self, lines_chars, budget):
        avail = self.TEXT_RIGHT - self.SIDE
        units = self._units(lines_chars)
        if self.cfg["sizing"] == "uniform":
            # 两行共用字号：取「最长一行刚好铺满」的那个尺寸，剩下的交给字距
            size = int(min(avail / u for u in units))
            sizes = [size] * len(units)
        else:
            # 三行逐行算：目标「铺满 + 字距约 0.1 字号」，行间字号差 ≤1.3 倍
            raw = [avail / (u + 0.10 * max(1, len(ch) - 1)) for u, ch in zip(units, lines_chars)]
            lo = min(raw)
            sizes = [min(s, lo * 1.3) for s in raw]
        # 纵向超预算就整体等比压回
        total = sum(sizes) * 1.02
        if total > budget:
            k = budget / total
            sizes = [int(s * k) for s in sizes]
        return [int(s) for s in sizes]

    # ---------- 标题 ----------
    def draw_title(self, base, lines, budget, gap_max=0.0, bottom=None):
        avail = self.TEXT_RIGHT - self.SIDE
        d = ImageDraw.Draw(base)
        lines_chars = [chars_of(split_parts(l)) for l in lines]
        sizes = self.plan_sizes(lines_chars, budget)

        shadow = Image.new("RGBA", (self.W, self.H), (0, 0, 0, 0))
        dsh = ImageDraw.Draw(shadow)
        body = Image.new("RGBA", (self.W, self.H), (0, 0, 0, 0))
        db = ImageDraw.Draw(body)

        # 2026-11-13 用户「标题可以往下移一行，跟 IP 信息更靠近」：--anchor-bottom 时按块底对齐
        lh_list = [s * 1.02 for s in sizes]
        if bottom is None:
            y = self.TOP
        else:
            y = max(self.TOP, bottom - sum(lh_list))
        last_gap = 0.0
        for chars, size, lh in zip(lines_chars, sizes, lh_list):
            font = ImageFont.truetype(self.F_TITLE, size)
            widths = [db.textlength(c, font=font) for c, _ in chars]
            natural = sum(widths)
            gap = (avail - natural) / max(1, len(chars) - 1)
            if gap_max and gap > size * gap_max:      # 字距封顶后改为左对齐，不整行居中
                gap = size * gap_max
                x = self.SIDE
            else:
                x = self.SIDE
            last_gap = gap
            cy = y + lh / 2
            for (c, is_acc), cw in zip(chars, widths):
                col = self.accent + (255,) if is_acc else WHITE + (255,)
                dsh.text((x, cy + lh * 0.035), c, font=font, fill=(0, 0, 0, 150), anchor="lm")
                db.text((x, cy), c, font=font, fill=col, anchor="lm")
                x += cw + gap
            y += lh

        shadow = shadow.filter(ImageFilter.GaussianBlur(max(8, max(sizes) * 0.07)))
        base.alpha_composite(shadow)
        base.alpha_composite(body)
        cols = np.where(np.array(body)[..., 3].max(0) > 8)[0]
        return {"sizes": sizes, "bottom": y, "gap": last_gap,
                "left": int(cols[0]) if len(cols) else self.SIDE}

    # ---------- 身份栏 ----------
    def draw_card(self, base, name, details, x, top):
        pad_x, pad_y, gap1, gap2 = (26, 22, 14, 10) if self.aspect == "3:4" else (24, 18, 10, 8)
        npx, dpx = self.cfg["name_px"], self.cfg["det_px"]
        layer = Image.new("RGBA", (self.W, self.H), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        fn = ImageFont.truetype(self.F_NAME, npx)
        fd = ImageFont.truetype(self.F_DETAIL, dpx)
        tw = max(d.textlength(name, font=fn), *[d.textlength(t, font=fd) for t in details])
        lh_n, lh_d = npx * 1.22, dpx * 1.34
        h = pad_y * 2 + lh_n + gap1 + len(details) * lh_d + (len(details) - 1) * gap2
        w = tw + pad_x * 2
        # 2026-11-04 用户：身份栏底板太黑，降到 30% 不透明度，黑色不再抢眼。
        alpha = int(round(getattr(self, "card_alpha", 0.45) * 255))
        d.rounded_rectangle([x, top, x + w, top + h], radius=13, fill=(10, 10, 10, alpha))
        cy = top + pad_y
        d.text((x + pad_x, cy), name, font=fn, fill=GOLD + (255,), anchor="la")
        cy += lh_n + gap1
        for t in details:
            d.text((x + pad_x, cy), t, font=fd, fill=(255, 255, 255, 232), anchor="la")
            cy += lh_d + gap2
        base.alpha_composite(layer)
        return {"w": int(w), "h": int(h), "top": int(top), "right": int(x + w)}


def main():
    ap = argparse.ArgumentParser(description="AI 底图封面压字（3:4 两行 / 4:3 三行）")
    ap.add_argument("--aspect", default="3:4", choices=["3:4", "4:3"])
    ap.add_argument("--base", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--line1", required=True)
    ap.add_argument("--line2", default="")
    ap.add_argument("--line3", default="")
    ap.add_argument("--accent", default="", help="#RRGGBB，给 **关键词** 上色；空＝全白")
    ap.add_argument("--budget", type=float, default=None, help="标题块高度上限（占画高）")
    ap.add_argument("--card-top", type=float, default=None)
    ap.add_argument("--anchor-bottom", action="store_true",
                    help="标题块底边对齐身份栏上方 --title-gap 像素（4:3 用来把标题往下压）")
    ap.add_argument("--title-gap", type=float, default=30.0)
    ap.add_argument("--name", default="老秦")
    ap.add_argument("--detail", action="append", default=None)
    ap.add_argument("--gap-max", type=float, default=None)
    ap.add_argument("--card-alpha", type=float, default=0.45,
                    help="身份栏底板不透明度，0~1；2026-11-04 用户定 0.45")
    ap.add_argument("--font-title", default="")
    ap.add_argument("--font-name", default="")
    ap.add_argument("--font-detail", default="")
    ap.add_argument("--debug", action="store_true")
    a = ap.parse_args()

    cfg = ASPECTS[a.aspect]
    lines = [l for l in (a.line1, a.line2, a.line3) if l][: cfg["lines"]]
    acc = None
    if a.accent:
        h = a.accent.lstrip("#")
        acc = tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))

    extra = [Path(a.font_title).parent] if a.font_title else []
    f_title = a.font_title or find_font("优设标题黑.ttf", extra)
    f_name = a.font_name or find_font("Alibaba-PuHuiTi-Bold.ttf")
    f_detail = a.font_detail or find_font("Alibaba-PuHuiTi-Medium.ttf")

    cov = Cover(a.aspect, f_title, f_name, f_detail, acc)
    cov.card_alpha = max(0.0, min(1.0, a.card_alpha))

    base = Image.open(a.base).convert("RGBA")
    if base.size != (cov.W, cov.H):
        # 底图比例不对时居中裁切，避免拉变形
        sw, sh = base.size
        s = max(cov.W / sw, cov.H / sh)
        base = base.resize((int(sw * s + 0.5), int(sh * s + 0.5)), Image.LANCZOS)
        x = (base.width - cov.W) // 2
        y = (base.height - cov.H) // 2
        base = base.crop((x, y, x + cov.W, y + cov.H))

    gap_max = cfg["gap_max"] if a.gap_max is None else a.gap_max
    details = a.detail or ["8年外贸运营实操经验", "新能源头部企业外贸运营主管"]
    card_top = cov.H * (a.card_top if a.card_top is not None else cfg["card_top"])
    t = cov.draw_title(base, lines,
                       cov.H * (a.budget if a.budget is not None else cfg["budget"]),
                       gap_max, bottom=(card_top - a.title_gap) if a.anchor_bottom else None)
    c = cov.draw_card(base, a.name, details, t["left"], card_top)

    if a.debug:
        d = ImageDraw.Draw(base)
        d.rectangle([0, 0, cov.W - 1, cov.H - 1], outline=(0, 255, 255, 150), width=3)
        for x in (cov.SIDE, cov.TEXT_RIGHT):
            d.line([(x, 0), (x, cov.H)], fill=(0, 255, 0, 160), width=2)
        d.line([(0, t["bottom"]), (cov.W, t["bottom"])], fill=(0, 255, 255, 150), width=2)
        d.rectangle([t["left"], c["top"], c["right"], c["top"] + c["h"]], outline=(255, 0, 255, 190), width=2)

    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    base.convert("RGB").save(a.out)
    print(f"{a.out}\t{a.aspect}\tsizes={t['sizes']}\tblock_end={t['bottom']:.0f}\tcard_top={c['top']}")


if __name__ == "__main__":
    main()
