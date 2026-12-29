#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""正式 FFmpeg 原生/混合合成渲染器（默认渲染路线，2026-12-29 起）。

对已实测的 KB Cut founder-interview 两类静态布局做一等支持：
- 横屏 1920×1080：话题锁 + 身份栏，GSAP 入场动画 + libass 字幕；
- 竖屏 1080×1920：身份栏（2s 淡入上移、6s 淡出）+ libass 字幕。

2026-12-29 用户要求默认一律用本方案、**不自动回退 HyperFrames**。
非上述两种分辨率 / 缺必要 DOM / 字幕不可解析 / 素材不支持等结构问题会明确报错；
其他 style、motion、diagram_windows、emphasis、模板/字体哈希变化只记 warning 并继续。

流程（无逐帧浏览器截图，无中间 raw 二次编码）：
1. `_ffmpeg_hybrid_capture.cjs`：一次 Chrome 会话截静态 RGBA 层；
2. 生成 ASS（libass）：从 package 的 captionSegments 读取，保留多行 \N；
3. 身份栏/标题的 GSAP 入场退场只在**裁切小图层**上预生成短 MOV：
   opacity 1-(1-p)^3 / y 位移同步；竖屏退场 (1-p)^2。不要在全片逐像素 geq；
4. FFmpeg 一条 filter_complex 合成图层 + 字幕 + loudnorm 实测参数 + NVENC，
直接原子写交付版（不是先出 raw 再压）。不回退；只有用户明确要求才可显式 local。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
from decimal import Decimal, ROUND_CEILING

from PIL import Image

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

HERE = os.path.dirname(os.path.abspath(__file__))
CAPTURE_JS = os.path.join(HERE, "_ffmpeg_hybrid_capture.cjs")
FF = os.environ.get("DSH_FFMPEG_BIN") or r"C:\ffmpeg-8.1.1-full_build\bin\ffmpeg.exe"
FFPROBE = os.environ.get("DSH_FFPROBE_BIN") or r"C:\ffmpeg-8.1.1-full_build\bin\ffprobe.exe"
FPS = 30

# 记录上次实测的模板；哈希变只作 warning（用户要求不因未验证而回退）。
SUPPORTED_TEMPLATE_SHA = "b53d6febc2ee2fd3ad849ecc9728101c369a94f954687c1b12bb974055b50c0a"
# 字幕用 libass 的字体族是 OTF 里的实际族名，不是 CSS 的 @font-face 别名；
# 字体换版也记 warning，继续尝试；如字形变化需人工检查。
CAPTION_FONT_NAME = "文悦后现代体 (须授权) W4-75"
CAPTION_FONT_SHA = "29567c2ea378bae4645975017df121eecceebcf06eda2de181d89e98f2631f25"

# FFmpeg 混合直出用 CQ14；它与 HyperFrames+4M 收口在两条实测样片上观感/相似度
# 对齐更好（横屏 SSIM .9916、竖屏 .9895），最终另受 maxrate/bufsize 约束。
# 原 HyperFrames raw 的既有 cq19 收口不动，旧路线仍可 local 强制使用。
FFMPEG_HYBRID_CQ = os.environ.get("DSH_FFMPEG_CQ", "14")

REQUIRED_IDS = [
    "footage", "footage-audio", "overlay", "upper-left-column", "topic-lockup",
    "topic-rule", "speaker-credentials", "captions-container", "caption-scrim",
]


class HybridError(RuntimeError):
    pass


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _load_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def _write_json(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, path)


def _probe_video(path):
    p = subprocess.run([
        FFPROBE, "-v", "error", "-select_streams", "v:0", "-show_streams",
        "-show_format", "-of", "json", path,
    ], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
    if p.returncode != 0:
        raise HybridError("ffprobe 失败：" + (p.stderr or "")[-500:])
    data = json.loads(p.stdout or "{}")
    streams = data.get("streams") or []
    if not streams:
        raise HybridError("没有视频流：" + path)
    s = streams[0]
    return {
        "width": int(s.get("width") or 0), "height": int(s.get("height") or 0),
        "pix_fmt": str(s.get("pix_fmt") or ""),
        "color_range": str(s.get("color_range") or ""),
        "color_space": str(s.get("color_space") or ""),
        "color_primaries": str(s.get("color_primaries") or ""),
        "color_transfer": str(s.get("color_transfer") or ""),
        "codec_name": str(s.get("codec_name") or ""),
        "duration": float((data.get("format") or {}).get("duration") or 0),
        "size": int((data.get("format") or {}).get("size") or 0),
        "bit_rate": int((data.get("format") or {}).get("bit_rate") or 0),
    }


def _parse_caption_data(html):
    m = re.search(r"const captionSegments = (\[.*?\]);\s*\n", html, re.S)
    if not m:
        raise HybridError("index.html 找不到 captionSegments")
    segs = json.loads(m.group(1))
    if not isinstance(segs, list) or not segs:
        raise HybridError("captionSegments 为空")
    m2 = re.search(r"const diagramWindows = (\[.*?\]);", html, re.S)
    if not m2:
        raise HybridError("index.html 找不到 diagramWindows")
    dw = json.loads(m2.group(1))
    return segs, dw


def caption_token_boundary_issues(segments):
    """字幕烧录前的硬文字门：FB 之类拉丁/数字 token 不得被换行或换段拆开。

    返回人可读的失败列表。如 1229 大号 T3 的「做f」+「B也真的哈」＝把 FB 切开
    （2026-12-29 用户指出）；旧 check_subtitle_text 也只按单块查，漏了跨段边界。
    这里同时守 `captionSegments.lines` 内部换行和相邻 caption 段边界。
    """
    problems = []
    prev_tail = None
    prev_label = ""
    fixes = {"fb": "FB", "ig": "IG", "wa": "WA", "b2b": "B2B"}

    def check(where, left, right):
        if not left or not right or left[-1].isspace() or right[0].isspace():
            return
        if not (left[-1].isascii() and left[-1].isalnum()
                and right[0].isascii() and right[0].isalnum()):
            return
        lm = re.search(r"[A-Za-z0-9]+$", left)
        rm = re.match(r"[A-Za-z0-9]+", right)
        if not lm or not rm:
            return
        a, b = lm.group(0), rm.group(0)
        hint = fixes.get((a + b).lower())
        msg = (f"字幕文字门 FAIL：{where} 把英文/数字 token 「{a}」+「{b}」切开；"
               "必须在同一行同一字幕段")
        if hint:
            msg += f"，并写作品牌缩写 {hint}"
        problems.append(msg)

    for si, seg in enumerate(segments):
        raw_lines = []
        for line in seg.get("lines", []):
            text = "".join(str(ch.get("text", "")) for ch in line)
            if text:
                raw_lines.append(text)
        for li in range(len(raw_lines) - 1):
            check(f"段#{si + 1}({seg.get('start')}s) 行{li + 1}→{li + 2}",
                  raw_lines[li], raw_lines[li + 1])
        if prev_tail is not None and raw_lines:
            check(f"{prev_label}→段#{si + 1}({seg.get('start')}s)", prev_tail, raw_lines[0])
        if raw_lines:
            prev_tail = raw_lines[-1]
            prev_label = f"段#{si + 1}({seg.get('start')}s)"
    return problems


def check_eligibility(work_dir, package_dir, expected_width=None, expected_height=None):
    """返回 {ok, reasons, warnings, orientation, ...}；只读检查。

    `reasons` 是结构上真的无法按这套方案渲染的条件（如 DOM 缺层、画幅不支持、
    需要逐帧HTML动效）。模板/字体“是否已实测”只记 warnings，不回退——用户
    2026-12-29 明确要求默认只用 FFmpeg 混合方案。
    """
    reasons = []
    warnings = []
    info = {"ok": False, "reasons": reasons, "warnings": warnings, "style": "founder-interview"}
    work_dir = os.path.abspath(work_dir)
    package_dir = os.path.abspath(package_dir)
    ic = _load_json(os.path.join(work_dir, "input_choices.json"), {}) or {}
    if str(ic.get("style_id") or "") != "founder-interview":
        warnings.append("style 不是 founder-interview；仍按静态层+libass方案尝试，不回退")
    if str(ic.get("packaging_mode") or "static").lower() != "static":
        warnings.append("packaging_mode 不是 static；motion 特效不在当前复刻范围，仍不回退")
    mg = str(ic.get("motion_graphics") or "none").lower()
    if mg not in ("none", ""):
        warnings.append("motion_graphics=%s；当前只合成静态层，仍不回退" % mg)

    template = os.path.join(work_dir, "template.html")
    if not os.path.isfile(template):
        warnings.append("缺 template.html，无法核验模板版本（仍尝试混合渲染）")
    elif _sha256(template) != SUPPORTED_TEMPLATE_SHA:
        warnings.append("founder-interview 模板不是上次实测版本（仍按当前已验证结构渲染）")

    report = _load_json(os.path.join(package_dir, "build-report.json"), None)
    if not isinstance(report, dict):
        reasons.append("缺 build-report.json")
        report = {}
    if str(report.get("packaging_mode") or "").lower() != "static":
        warnings.append("build-report packaging_mode 不是 static，仍不回退")
    if report.get("diagram_windows"):
        warnings.append("存在 diagram_windows；当前未复刻示意图窗口的让位/暗底，仍不回退")
    comp = report.get("composition") or {}
    w = int(comp.get("width") or 0)
    h = int(comp.get("height") or 0)
    info.update(width=w, height=h, orientation=("landscape" if w > h else "portrait"))
    if (w, h) not in {(1920, 1080), (1080, 1920)}:
        reasons.append("仅支持已实测的 1920×1080 / 1080×1920，当前 %d×%d" % (w, h))
    if expected_width is not None and expected_height is not None:
        if (w, h) != (int(expected_width), int(expected_height)):
            reasons.append("包画幅 %d×%d != 交付画幅 %d×%d" %
                           (w, h, int(expected_width), int(expected_height)))
    index = os.path.join(package_dir, "index.html")
    html = ""
    if not os.path.isfile(index):
        reasons.append("缺 package/index.html")
    else:
        with open(index, encoding="utf-8") as f:
            html = f.read()
        for ident in REQUIRED_IDS:
            if not re.search(r'id=["\']' + re.escape(ident) + r'["\']', html):
                reasons.append("模板 DOM 缺 #%s" % ident)
        try:
            segs, dw = _parse_caption_data(html)
            if dw:
                warnings.append("index.html diagramWindows 非空；当前未复刻示意图窗口让位，仍不回退")
            if any(bool(ch.get("emphasis")) for seg in segs for line in seg.get("lines", [])
                   for ch in line):
                warnings.append("字幕含 emphasis 高亮；libass 不复制该着色效果，仍不回退")
            token_issues = caption_token_boundary_issues(segs)
            if token_issues:
                reasons.extend(token_issues)
                info["token_boundary_issues"] = token_issues
            info["caption_segments"] = len(segs)
        except Exception as exc:
            reasons.append("字幕结构不可解析：%s" % exc)

    # 版式变量只接受不影响实际图层位置的值：video-scale=1（全尺寸底片直接覆盖）。
    mscale = re.search(r"--video-scale:\s*([\d.]+)", html)
    if html and (not mscale or abs(float(mscale.group(1)) - 1.0) > 1e-9):
        reasons.append("video-scale 非 1，当前 FFmpeg 混合合成不支持")
    fonts_dir = os.path.join(package_dir, "fonts")
    capfont = os.path.join(fonts_dir, "后现代体.otf")
    if not os.path.isfile(capfont):
        reasons.append("缺字幕字体 fonts/后现代体.otf")
    elif _sha256(capfont) != CAPTION_FONT_SHA:
        warnings.append("字幕字体不是上次实测版本（仍按当前字体文件尝试，需留意字形）")
    for url in sorted(set(re.findall(r'url\("fonts/([^"]+)"\)', html))):
        if not os.path.isfile(os.path.join(fonts_dir, url)):
            reasons.append("缺模板字体 " + url)

    footage = os.path.join(package_dir, "footage.mp4")
    try:
        if not os.path.isfile(footage):
            raise HybridError("缺 footage.mp4")
        pv = _probe_video(footage)
        info["duration"] = pv["duration"]
        if (pv["width"], pv["height"]) != (w, h):
            reasons.append("footage 画幅与 composition 不一致")
        if pv["pix_fmt"] not in ("yuv420p", "yuvj420p"):
            reasons.append("只接 SDR 8-bit yuv420p/yuvj420p，当前 " + pv["pix_fmt"])
        if pv["color_transfer"] in ("smpte2084", "arib-std-b67") or "dovi" in str(pv).lower():
            reasons.append("HDR/杜比视界素材当前链路不做色彩转换，无法安全渲染")
        info["footage"] = pv
        info["full_range"] = (pv["pix_fmt"].startswith("yuvj") or
                              pv["color_range"] in ("pc", "full", "jpeg"))
    except Exception as exc:
        reasons.append("footage 探测失败：%s" % exc)
    info["ok"] = not reasons
    return info


def _find_puppeteer():
    env = os.environ.get("DSH_HYBRID_PUPPETEER_CORE", "")
    if env and os.path.isdir(env):
        return env
    candidates = []
    wh = shutil.which("hyperframes")
    if wh:
        shim_dir = os.path.dirname(wh)
        candidates.append(os.path.join(shim_dir, "node_modules", "hyperframes",
                                       "node_modules", "puppeteer-core"))
        # 某些安装的 shim 位于 npm bin，向上两级的 node_modules/hyperframes
        candidates.append(os.path.join(shim_dir, "node_modules", "puppeteer-core"))
    local = os.environ.get("LOCALAPPDATA", "")
    if local:
        candidates.append(os.path.join(local, "hermes", "node", "node_modules",
                                        "hyperframes", "node_modules", "puppeteer-core"))
    for c in candidates:
        if os.path.isdir(c):
            return c
    raise HybridError("找不到 puppeteer-core；设 DSH_HYBRID_PUPPETEER_CORE 或安装 hyperframes")


def _find_chrome():
    env = os.environ.get("DSH_CHROME_PATH", "")
    if env and os.path.isfile(env):
        return env
    pf = os.environ.get("ProgramFiles", r"C:\Program Files")
    pf86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
    local = os.environ.get("LOCALAPPDATA", "")
    for c in (
        os.path.join(pf, "Google", "Chrome", "Application", "chrome.exe"),
        os.path.join(pf86, "Google", "Chrome", "Application", "chrome.exe"),
        os.path.join(local, "Google", "Chrome", "Application", "chrome.exe"),
        os.path.join(pf, "Microsoft", "Edge", "Application", "msedge.exe"),
        os.path.join(pf86, "Microsoft", "Edge", "Application", "msedge.exe"),
    ):
        if os.path.isfile(c):
            return c
    raise HybridError("找不到系统 Chrome/Edge；设 DSH_CHROME_PATH")


def _capture_overlays(package_dir, asset_dir):
    node = shutil.which("node") or "node"
    env = os.environ.copy()
    env["DSH_HYBRID_PUPPETEER_CORE"] = _find_puppeteer()
    env["DSH_CHROME_PATH"] = _find_chrome()
    t0 = time.perf_counter()
    p = subprocess.run([node, CAPTURE_JS, package_dir, asset_dir], env=env,
                       capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=120)
    elapsed = time.perf_counter() - t0
    if p.returncode != 0:
        raise HybridError("Chrome 截静态图文层失败：" + (p.stderr or p.stdout or "")[-1200:])
    for name in ("all", "topic", "credentials"):
        fp = os.path.join(asset_dir, "overlay_%s.png" % name)
        if not os.path.isfile(fp):
            raise HybridError("静态图层缺失：" + fp)
    return elapsed


def _alpha_crop(src, dst):
    im = Image.open(src).convert("RGBA")
    bbox = im.getchannel("A").getbbox()
    if not bbox:
        raise HybridError("透明图层为空：" + src)
    crop = im.crop(bbox)
    crop.save(dst)
    return {"x": bbox[0], "y": bbox[1], "w": bbox[2] - bbox[0], "h": bbox[3] - bbox[1]}


def _make_alpha_clip(crop_png, out_mov, frame_count, alpha_expr):
    """把一张裁过的 RGBA 图按 alpha_expr(T) 生成短 MOV；绝不用于全片。"""
    # alpha_expr 由调用方带上最外层 alpha(X,Y)*...；这里不能再乘一次 alpha
    # （否则抗锯齿边缘会变成 alpha²，入场几乎不可见——生产首测实测踩到）。
    vf = ("format=rgba,geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':a='"
          + alpha_expr + "',format=rgba")
    cmd = [FF, "-hide_banner", "-loglevel", "error", "-y",
           "-loop", "1", "-framerate", str(FPS), "-i", crop_png,
           "-frames:v", str(frame_count), "-vf", vf, "-an",
           "-c:v", "qtrle", "-pix_fmt", "argb", "-r", str(FPS), out_mov]
    t0 = time.perf_counter()
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=120)
    if p.returncode != 0 or not os.path.isfile(out_mov):
        raise HybridError("生成透明动画图层失败：" + (p.stderr or "")[-800:])
    return time.perf_counter() - t0


def _ass_time(seconds):
    cs = max(0, int(round(seconds * 100)))
    hh, cs = divmod(cs, 360000)
    mm, cs = divmod(cs, 6000)
    ss, cs = divmod(cs, 100)
    return "%d:%02d:%02d.%02d" % (hh, mm, ss, cs)


def build_ass(package_dir, out_ass):
    """从真实 package 的 captionSegments 生成 ASS（每段一次；多行用 \\N）。"""
    with open(os.path.join(package_dir, "index.html"), encoding="utf-8") as f:
        html = f.read()
    segs, _ = _parse_caption_data(html)
    width = int(re.search(r'data-width="(\d+)"', html).group(1))
    height = int(re.search(r'data-height="(\d+)"', html).group(1))
    cap_pct = float(re.search(r"--caption-size:\s*([\d.]+)cqw", html).group(1))
    bottom_pct = float(re.search(r"--caption-zone-bottom:\s*([\d.]+)cqh", html).group(1))
    # libass 字号与 CSS px 的换算按两条实测样例标定：横 53.76px→66，竖 64.26px→79。
    fontsize = int(round(width * cap_pct / 100.0 * 1.22768))
    margin_v = int(round(height * (100.0 - bottom_pct) / 100.0))
    blur_big = max(2, int(round(11 * width / 1920.0)))
    blur_small = max(1, int(round(3 * width / 1920.0)))
    L = [
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {width}", f"PlayResY: {height}",
        "ScaledBorderAndShadow: yes", "WrapStyle: 2", "YCbCr Matrix: TV.709", "",
        "[V4+ Styles]",
        ("Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
         "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, "
         "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding"),
        (f"Style: Caption,{CAPTION_FONT_NAME},{fontsize},&H00FFFFFF,&H00FFFFFF,"
         f"&H00000000,&H00000000,0,0,0,0,100,100,0.2,0,1,0,0,2,0,0,{margin_v},1"),
        "", "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    for seg in segs:
        lines = []
        for line in seg.get("lines", []):
            text = "".join(str(ch.get("text", "")) for ch in line)
            if text:
                lines.append(text.replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}"))
        if not lines:
            continue
        text = "\\N".join(lines)   # 一个 Dialogue 的两行；不是两个同坐标重叠的事件
        a, b = _ass_time(seg["start"]), _ass_time(seg["end"])
        # CSS 多层 text-shadow 近似：大范围软黑晕 + 贴边小暗影 + 纯白正文。
        L.append(f"Dialogue: 0,{a},{b},Caption,,0,0,0,,"
                 f"{{\\blur{blur_big}\\shad0\\bord0\\1c&H000000&\\1a&H65&}}{text}")
        L.append(f"Dialogue: 1,{a},{b},Caption,,0,0,0,,"
                 f"{{\\blur{blur_small}\\shad0\\bord0\\1c&H000000&\\1a&H25&}}{text}")
        L.append(f"Dialogue: 2,{a},{b},Caption,,0,0,0,,{text}")
    with open(out_ass, "w", encoding="utf-8-sig", newline="\n") as f:
        f.write("\n".join(L) + "\n")
    return {"size": [width, height], "segments": len(segs), "fontsize": fontsize,
            "margin_v": margin_v, "multiline_segments": sum(
                1 for seg in segs if sum(1 for l in seg.get("lines", []) if
                                         "".join(str(ch.get("text", "")) for ch in l)) > 1)}


def _loudnorm_params(path):
    p = subprocess.run([
        FF, "-hide_banner", "-nostats", "-i", path, "-af",
        "loudnorm=I=-23:TP=-1.5:LRA=11:print_format=json", "-f", "null", "-",
    ], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
    m = re.search(r'\{[^{}]*"input_i"[^{}]*\}', p.stderr or "", re.S)
    if not m:
        raise HybridError("loudnorm 分析失败：" + (p.stderr or "")[-500:])
    return json.loads(m.group(0))


def _target_frames(duration_seconds):
    # HyperFrames 实测：ceil(composition 秒数 ×30)。
    return int((Decimal(str(duration_seconds)) * FPS).to_integral_value(rounding=ROUND_CEILING))


def _times_log(rec):
    path = os.environ.get("DSH_FFMPEG_TIMES_JSONL") or os.path.join(HERE, "_ffmpeg_hybrid_times.jsonl")
    try:
        with open(path, "a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except OSError:
        pass


def render(package_dir, work_dir, output_path, expected_width=None, expected_height=None,
           keep_assets=True):
    work_dir = os.path.abspath(work_dir)
    package_dir = os.path.abspath(package_dir)
    output_path = os.path.abspath(output_path)
    check = check_eligibility(work_dir, package_dir, expected_width, expected_height)
    if not check["ok"]:
        raise HybridError("不满足 FFmpeg 混合渲染条件：" + "；".join(check["reasons"]))
    asset_dir = os.path.join(work_dir, "_ffmpeg_hybrid")
    if os.path.isdir(asset_dir):
        shutil.rmtree(asset_dir)
    os.makedirs(asset_dir)
    report = {"backend": "ffmpeg-hybrid", "started_at": time.strftime("%Y-%m-%d %H:%M:%S"),
              "package": package_dir, "output": output_path, "eligibility": check,
              "cq": FFMPEG_HYBRID_CQ}
    t0 = time.perf_counter()

    def mark(name, started):
        report.setdefault("timings_seconds", {})[name] = round(time.perf_counter() - started, 3)

    try:
        # 1) 静态图层（一次 Chrome）
        st = time.perf_counter()
        report["capture_seconds"] = round(_capture_overlays(package_dir, asset_dir), 3)
        mark("capture_total", st)

        # 2) ASS：读取真实 captionSegments，保留多行
        st = time.perf_counter()
        ass_path = os.path.join(asset_dir, "captions.ass")
        report["ass"] = build_ass(package_dir, ass_path)
        mark("ass", st)

        # 3) 只在裁切小图层上烘透明动画短片
        st = time.perf_counter()
        orient = check["orientation"]
        layers = {}
        if orient == "portrait":
            cred_png = os.path.join(asset_dir, "overlay_credentials.png")
            crop = os.path.join(asset_dir, "cred_crop.png")
            layers["cred"] = _alpha_crop(cred_png, crop)
            layers["cred"]["bbox"] = layers["cred"].copy()
            # 本地 T=0 == 全片 2.000s；130帧覆盖2.000–6.300s。
            expr = ("alpha(X,Y)*if(lt(T,0.3),1-pow(max(0,1-T/0.3),3),"
                    "if(lt(T,4),1,if(lt(T,4.3),pow(max(0,1-(T-4)/0.3),2),0)))")
            clip = os.path.join(asset_dir, "cred_anim.mov")
            layers["cred"]["clip_s"] = round(_make_alpha_clip(crop, clip, 130, expr), 3)
            layers["cred"]["clip"] = clip
        else:
            all_png = os.path.join(asset_dir, "overlay_all.png")
            topic_png = os.path.join(asset_dir, "overlay_topic.png")
            cred_png = os.path.join(asset_dir, "overlay_credentials.png")
            for key, src in (("topic", topic_png), ("cred", cred_png)):
                crop = os.path.join(asset_dir, f"{key}_crop.png")
                layers[key] = _alpha_crop(src, crop)
                layers[key]["bbox"] = layers[key].copy()
            # 入场 0.34s 的 11 帧（0..10/30s）；身份栏 0.30s 之后保持1到0.34整体切稳态。
            topic_expr = ("alpha(X,Y)*if(lt(T,0.34),1-pow(max(0,1-T/0.34),3),1)")
            cred_expr = ("alpha(X,Y)*if(lt(T,0.3),1-pow(max(0,1-T/0.3),3),1)")
            for key, expr in (("topic", topic_expr), ("cred", cred_expr)):
                clip = os.path.join(asset_dir, f"{key}_entry.mov")
                layers[key]["clip_s"] = round(
                    _make_alpha_clip(os.path.join(asset_dir, f"{key}_crop.png"), clip, 11, expr), 3)
                layers[key]["clip"] = clip
            layers["steady_png"] = all_png
        report["layers"] = layers
        mark("animate_layers", st)

        # 4) 响度分析（与生产 stage_render measure 同参）
        st = time.perf_counter()
        footage = os.path.join(package_dir, "footage.mp4")
        m = _loudnorm_params(footage)
        report["loudnorm_measured"] = m
        mark("loudnorm_measure", st)
        loud = (f"loudnorm=I=-23:TP=-1.5:LRA=11:linear=true:measured_I={m['input_i']}"
                f":measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}"
                f":measured_thresh={m['input_thresh']}:offset={m['target_offset']}")

        # 5) 图层 overlay + libass + 响度 + 色彩范围/尾帧 + NVENC，一次出最终版
        rel_ass = "_ffmpeg_hybrid/captions.ass"
        rel_fonts = "hyperframes/package/fonts"
        ins = ["-i", footage]
        if orient == "portrait":
            c = layers["cred"]
            ins += ["-i", c["clip"]]
            b = c["bbox"]
            pre = (
                f"[1:v]setpts=PTS+2/TB[cred];"
                f"[0:v][cred]overlay=x={b['x']}:y='if(lt(t,2.3),{b['y']}+8*"
                f"pow(max(0,1-(t-2)/0.3),3),{b['y']})':format=auto:eof_action=pass:"
                f"enable='between(t,2,6.3)'[base];"
            )
        else:
            t, c = layers["topic"], layers["cred"]
            tb, cb = t["bbox"], c["bbox"]
            ins += ["-i", t["clip"], "-i", c["clip"],
                    "-loop", "1", "-framerate", str(FPS), "-i", all_png]
            pre = (
                "[1:v]setpts=PTS+0/TB[topic];[2:v]setpts=PTS+0/TB[cred];"
                f"[0:v][topic]overlay=x={tb['x']}:y='{tb['y']}+10*"
                "pow(max(0,1-t/0.34),3)':format=auto:eof_action=pass:enable='lt(t,0.34)'[v1];"
                f"[v1][cred]overlay=x={cb['x']}:y='{cb['y']}+8*"
                "pow(max(0,1-t/0.3),3)':format=auto:eof_action=pass:enable='lt(t,0.34)'[v2];"
                "[v2][3:v]overlay=x=0:y=0:format=auto:eof_action=pass:enable='gte(t,0.34)'[base];"
            )
        # yuvj(pc/full) 的竖屏 recut 输入必须显式 full→tv，不然成片标签变 pc；
        # 原本 tv 的横屏输入不转换，仅确保编码输入是 yuv420p。
        if check.get("full_range"):
            colorfix = "scale=in_range=full:out_range=tv,format=yuv420p"
        else:
            colorfix = "format=yuv420p"
        target = _target_frames(check["duration"])
        report["target_frames"] = target
        vf = (pre + f"[base]subtitles=filename={rel_ass}:fontsdir={rel_fonts},"
              f"{colorfix},tpad=stop_mode=clone:stop_duration=0.12[v];"
              f"[0:a:0]{loud}[a]")
        tmp_out = output_path + ".ffmpeg_tmp.mp4"
        cmd = [FF, "-hide_banner", "-nostats", "-loglevel", "info", "-y"] + ins + [
            "-filter_complex", vf, "-map", "[v]", "-map", "[a]",
            "-c:v", "h264_nvenc", "-preset", "p5", "-tune", "hq", "-rc", "vbr",
            "-cq", str(FFMPEG_HYBRID_CQ),
            "-b:v", "4M", "-maxrate", "4M", "-bufsize", "12M", "-g", "30",
            "-pix_fmt", "yuv420p", "-r", str(FPS), "-frames:v", str(target),
            "-c:a", "aac", "-b:a", "192k",
            "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
            "-movflags", "+faststart", tmp_out,
        ]
        report["filter_complex"] = vf
        log_path = os.path.join(asset_dir, "render.log")
        st = time.perf_counter()
        with open(log_path, "w", encoding="utf-8", errors="replace") as log:
            proc = subprocess.run(cmd, cwd=work_dir, stdout=log, stderr=subprocess.STDOUT,
                                  timeout=7200)
        mark("encode_and_composite", st)
        if proc.returncode != 0 or not os.path.isfile(tmp_out):
            raise HybridError("FFmpeg 合成失败，详见 %s：%s" %
                              (log_path, open(log_path, encoding="utf-8", errors="replace").read()[-1200:]))
        os.replace(tmp_out, output_path)
        st = time.perf_counter()
        pv = _probe_video(output_path)
        mark("post_probe", st)
        report["output_probe"] = pv
        report["wall_seconds"] = round(time.perf_counter() - t0, 3)
        report["status"] = "ok"
        report["finished_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
        _write_json(os.path.join(asset_dir, "render.json"), report)
        _times_log({"at": report["finished_at"], "backend": "ffmpeg-hybrid",
                    "package": package_dir, "output": output_path,
                    "wall_seconds": report["wall_seconds"],
                    "capture_seconds": report["capture_seconds"],
                    "ass_seconds": report["timings_seconds"].get("ass"),
                    "encode_seconds": report["timings_seconds"].get("encode_and_composite"),
                    "target_frames": target,
                    "width": pv["width"], "height": pv["height"],
                    "bit_rate": pv["bit_rate"], "size": pv["size"]})
        return report
    except Exception as exc:
        report["status"] = "failed"
        report["error"] = str(exc)
        report["wall_seconds"] = round(time.perf_counter() - t0, 3)
        try:
            _write_json(os.path.join(asset_dir, "render.json"), report)
        except OSError:
            pass
        try:
            tmp_out = output_path + ".ffmpeg_tmp.mp4"
            if os.path.exists(tmp_out):
                os.remove(tmp_out)
        except OSError:
            pass
        if isinstance(exc, HybridError):
            raise
        raise HybridError(str(exc)) from exc


def main(argv=None):
    ap = argparse.ArgumentParser(description="KB Cut FFmpeg 混合合成渲染器（默认路线）")
    ap.add_argument("--check", action="store_true", help="只检查资格并输出 JSON，不渲染")
    ap.add_argument("--work-dir", required=True)
    ap.add_argument("--package", required=True)
    ap.add_argument("--output", default=None)
    ap.add_argument("--expected-width", type=int, default=None)
    ap.add_argument("--expected-height", type=int, default=None)
    args = ap.parse_args(argv)
    try:
        if args.check:
            info = check_eligibility(args.work_dir, args.package,
                                     args.expected_width, args.expected_height)
            print(json.dumps(info, ensure_ascii=False, indent=2))
            return 0 if info["ok"] else 2
        if not args.output:
            raise HybridError("--output 必填（--check 除外）")
        info = render(args.package, args.work_dir, args.output,
                      args.expected_width, args.expected_height)
        print(json.dumps({"status": info["status"], "wall_seconds": info["wall_seconds"],
                          "output": info["output"], "target_frames": info.get("target_frames"),
                          "timings_seconds": info.get("timings_seconds")},
                         ensure_ascii=False, indent=2))
        return 0
    except HybridError as exc:
        print("[ffmpeg-hybrid] " + str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
