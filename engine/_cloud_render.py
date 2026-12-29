#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""KB Cut 整片渲染的可选云通道：HeyGen 官方 HyperFrames Cloud。

默认不走这里：2026-12-29 起 `_0923_batch.py` 不设变量时走默认的 FFmpeg 混合
合成 `_ffmpeg_hybrid.py`；只有用户明确授权付费、设为 `DSH_RENDER_MODE=cloud`
时才调用本脚本。显式 `local` 才回旧 HyperFrames。

为什么只搬整片渲染
------------------
本机收口仍负责两件快而且需要验收的事：响度归一（-23 LUFS）和 4 Mbps
NVENC 交付压缩。云上只产出中间 raw.mp4，后面照旧走本地 `stage_render`
的 measure / loudnorm / NVENC / postcheck，所以交付码率、画质门与本地
渲染共用同一套。

流程
----
1. 预检：只接受 1080p 级、SDR、8-bit yuv420p 的 16:9 / 9:16 包；
   720p 企业号、HDR/10-bit 等不送云，避免被云上放大或换色彩。
2. `hyperframes cloud render ... --no-wait --json` 提交，拿到 render_id；
3. 轮询 `hyperframes cloud get <id> --json`，完成才下载到 raw.mp4；
4. 账本 `<raw>.cloud-render.json` 记录 render_id、幂等键、状态和预估积分；
   `<raw>.render.json` 仍照旧落一份，额外标明 backend。

断点续跑 / 不重复扣费
--------------------
- 提交用「包内容指纹 + 参数」生成稳定 Idempotency-Key；进程在提交后/
  下载前断掉，重跑同一命令会续查同一个 render_id，不重新提交。
- 云端明确 `failed` 后默认不自动重提（可能已经扣过费）；只有人工显式传
  `--retry-failed` 才会用新幂等键再提一次。
- 下载先写 `.part`，完整后才原子改名。已下载且 raw 仍在时直接返回。

环境变量
--------
- `DSH_HYPERFRAMES_CLI_JSON`  仅测试/特殊安装用：JSON 数组形式的 CLI 前缀；
  默认 Windows 用 `cmd /c npx --yes hyperframes`，其他系统用 `npx`。
- `DSH_CLOUD_POLL_INTERVAL`  轮询间隔秒，默认 10。
- `DSH_CLOUD_MAX_WAIT_MIN`   单次等待上限分钟，默认 90。
- `DSH_CLOUD_TIMES_JSONL`    云端耗时/积分账本路径，默认同目录
  `_cloud_render_times.jsonl`。

退出码：0 成功/命中已完成账本；2 参数或送云资格不通过；3 提交失败或结果
未知；4 等待超时/轮询中断（可重跑续查）；5 云端渲染明确失败；6 下载失败。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

DS = os.path.dirname(os.path.abspath(__file__))
LEDGER_SUFFIX = ".cloud-render.json"
TIMES_JSONL = os.environ.get("DSH_CLOUD_TIMES_JSONL") or os.path.join(
    DS, "_cloud_render_times.jsonl")
POLL_INTERVAL = max(0.01, float(os.environ.get("DSH_CLOUD_POLL_INTERVAL") or 10))
MAX_WAIT_MIN = max(0.001, float(os.environ.get("DSH_CLOUD_MAX_WAIT_MIN") or 90))
FPS = 30
RESOLUTION = "1080p"
SUBMIT_TIMEOUT = 1800
POLL_TIMEOUT = 120
MAX_POLL_ERRORS = 8
ANSI_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")

# HeyGen 2026-12-29 的帮助中心费率（1080p / 30fps / credits per minute）。
# 只用于提交前的量级提示；实际以账号控制台与回执为准，不在文档中硬算美元。
CREDITS_PER_MIN = {
    "draft": 75.0,
    "standard": 150.0,
    "high": 187.5,
}
IGNORED_DIRS = {".git", "node_modules", "dist", ".next", "coverage"}
IGNORED_FILES = {".DS_Store", "Thumbs.db"}
# `stage_preview` 会用 snapshot 重写 package/snapshots/（预览缓存，不参与整片
# 渲染）。它若被重跑，不应把同一个渲染任务误判成新包、重新扣一次费。真的
# 影响画面的 index / 字体 / 脚本 / footage 仍在下面的指纹里。
VOLATILE_DIRS = {"snapshots"}


def now_text():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def clean(text, limit=2400):
    text = ANSI_RE.sub("", text or "").strip()
    return text[-limit:]


def write_json_atomic(path, obj):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".cloud-render-", suffix=".tmp",
                               dir=os.path.dirname(os.path.abspath(path)))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            json.dump(obj, f, ensure_ascii=False, indent=2)
            f.write("\n")
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass


def read_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def append_times(record):
    try:
        os.makedirs(os.path.dirname(os.path.abspath(TIMES_JSONL)), exist_ok=True)
        with open(TIMES_JSONL, "a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
    except OSError as exc:
        print(f"[cloud] 耗时账本追加失败（不影响成片）：{exc}", flush=True)


def should_ignore_segment(name):
    return name.startswith(".") or name in IGNORED_DIRS or name in IGNORED_FILES


def package_fingerprint(pkg):
    """与 CLI createPublishArchive 的收录范围一致，对实际会送云的内容取哈希。"""
    h = hashlib.sha256()
    for root, dirs, files in os.walk(pkg):
        dirs[:] = sorted(d for d in dirs
                         if not should_ignore_segment(d) and d not in VOLATILE_DIRS)
        for name in sorted(files):
            if should_ignore_segment(name):
                continue
            path = os.path.join(root, name)
            if not os.path.isfile(path):
                continue
            rel = os.path.relpath(path, pkg).replace(os.sep, "/")
            h.update(rel.encode("utf-8"))
            h.update(b"\0")
            with open(path, "rb") as f:
                for chunk in iter(lambda: f.read(1 << 20), b""):
                    h.update(chunk)
            h.update(b"\0")
    return h.hexdigest()


def cli_prefix():
    raw = os.environ.get("DSH_HYPERFRAMES_CLI_JSON", "").strip()
    if raw:
        value = json.loads(raw)
        if not isinstance(value, list) or not value or not all(
                isinstance(x, str) and x for x in value):
            raise ValueError("DSH_HYPERFRAMES_CLI_JSON 必须是非空字符串数组")
        return value
    if os.name == "nt":
        return ["cmd", "/c", "npx", "--yes", "hyperframes"]
    return ["npx", "--yes", "hyperframes"]


def run_cli(args, timeout):
    return subprocess.run(
        cli_prefix() + list(args),
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=timeout,
    )


def parse_json_object(text):
    """CLI 正常只打一个 JSON；容忍 npx 在前后混入提示行。"""
    decoder = json.JSONDecoder()
    candidates = []
    i = 0
    while True:
        i = text.find("{", i)
        if i < 0:
            break
        try:
            obj, end = decoder.raw_decode(text, i)
        except ValueError:
            i += 1
            continue
        if isinstance(obj, dict):
            candidates.append(obj)
        i = max(end, i + 1)
    return candidates[-1] if candidates else None


def parse_cli_payload(stdout):
    payload = parse_json_object(stdout or "")
    if not isinstance(payload, dict):
        return None
    detail = payload.get("render")
    return detail if isinstance(detail, dict) else payload


def ffprobe_exe():
    override = os.environ.get("DSH_FFPROBE")
    if override:
        return override
    found = shutil.which("ffprobe")
    if found:
        return found
    fallback = r"C:\ffmpeg-8.1.1-full_build\bin\ffprobe.exe"
    return fallback if os.path.isfile(fallback) else "ffprobe"


def probe_footage(pkg):
    footage = os.path.join(pkg, "footage.mp4")
    if not os.path.isfile(footage):
        raise ValueError(f"渲染包缺少 footage.mp4：{footage}")
    cmd = [
        ffprobe_exe(), "-v", "error", "-select_streams", "v:0",
        "-show_entries",
        ("stream=width,height,pix_fmt,color_transfer,color_primaries,color_space,"
         "codec_name,side_data_list:format=duration,size"),
        "-of", "json", footage,
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=60)
    if proc.returncode != 0:
        raise ValueError("ffprobe 读取渲染包失败：" + clean(proc.stderr, 600))
    data = json.loads(proc.stdout or "{}")
    streams = data.get("streams") or []
    if not streams:
        raise ValueError("渲染包 footage.mp4 没有视频流")
    stream = streams[0]
    return {
        "width": int(stream.get("width") or 0),
        "height": int(stream.get("height") or 0),
        "pix_fmt": str(stream.get("pix_fmt") or ""),
        "color_transfer": str(stream.get("color_transfer") or ""),
        "color_primaries": str(stream.get("color_primaries") or ""),
        "side_data": json.dumps(stream.get("side_data_list") or [],
                                ensure_ascii=False).upper(),
        "duration": float((data.get("format") or {}).get("duration") or 0),
    }


def eligibility(probe, aspect_ratio):
    reasons = []
    w, h = probe.get("width", 0), probe.get("height", 0)
    if (w, h) == (1920, 1080):
        natural = "16:9"
    elif (w, h) == (1080, 1920):
        natural = "9:16"
    else:
        natural = ""
        reasons.append(
            f"云通道只接 1920×1080 / 1080×1920；当前包 {w}×{h}，"
            "不送云（尤其 1280×720 的企业号不能被云上放大）")
    if aspect_ratio and natural and aspect_ratio != natural:
        reasons.append(f"--aspect-ratio={aspect_ratio} 与包画幅 {natural} 不一致")
    transfer = str(probe.get("color_transfer") or "").lower()
    if transfer in {"smpte2084", "arib-std-b67"} or "DOVI" in probe.get("side_data", ""):
        reasons.append(f"HDR/杜比视界包（transfer={transfer or 'missing'}）没有送云")
    pix = str(probe.get("pix_fmt") or "").lower()
    if pix not in {"yuv420p", "yuvj420p"}:
        reasons.append(f"只接 8-bit yuv420p SDR；当前 pix_fmt={pix or 'missing'}")
    return {"ok": not reasons, "reasons": reasons, "natural_aspect": natural}


def estimate_credits(duration_seconds, quality):
    rate = CREDITS_PER_MIN.get(quality)
    if not rate or duration_seconds <= 0:
        return None
    return round(duration_seconds / 60.0 * rate, 1)


def param_slug(aspect_ratio, quality):
    text = f"fps{FPS}|{RESOLUTION}|{quality}|{aspect_ratio}"
    return hashlib.sha256(text.encode()).hexdigest()[:12]


def make_idempotency_key(fingerprint, aspect_ratio, quality, attempt):
    base = f"kbcut-{fingerprint[:24]}-{param_slug(aspect_ratio, quality)}-a{attempt}"
    return base[:255]


def get_detail(rid):
    proc = run_cli(["cloud", "get", rid, "--json"], timeout=POLL_TIMEOUT)
    if proc.returncode != 0:
        raise RuntimeError(
            "cloud get 失败：" + clean((proc.stderr or "") + "\n" + (proc.stdout or ""), 1000))
    detail = parse_cli_payload(proc.stdout)
    if not isinstance(detail, dict) or not detail.get("render_id"):
        raise RuntimeError("cloud get 返回无法解析的 JSON：" + clean(proc.stdout, 600))
    return detail


def submit(pkg, aspect_ratio, quality, key):
    args = [
        "cloud", "render", pkg,
        "--fps", str(FPS),
        "--quality", quality,
        "--format", "mp4",
        "--resolution", RESOLUTION,
        "--aspect-ratio", aspect_ratio,
        "--no-wait", "--json",
        "--idempotency-key", key,
    ]
    try:
        proc = run_cli(args, timeout=SUBMIT_TIMEOUT)
    except subprocess.TimeoutExpired as exc:
        return None, "提交命令超时（可能已受理；同幂等键重跑只会续上，不会重复扣费）", exc
    except Exception as exc:
        return None, clean(f"提交命令无法执行：{exc}", 1000), None
    if proc.returncode != 0:
        return None, clean((proc.stderr or "") + "\n" + (proc.stdout or "")), None
    detail = parse_cli_payload(proc.stdout)
    if not isinstance(detail, dict) or not detail.get("render_id"):
        return None, "提交返回无法解析的 JSON：" + clean(proc.stdout, 800), None
    return detail, "", None


def download_video(url, target):
    """流式下载到 .part，完整后原子改名；返回字节数。"""
    part = target + ".part"
    os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": "kbcut-cloud-render/1"})
    written = 0
    try:
        with urllib.request.urlopen(req, timeout=120) as response, open(part, "wb") as f:
            while True:
                chunk = response.read(1 << 20)
                if not chunk:
                    break
                f.write(chunk)
                written += len(chunk)
        if written <= 0:
            raise RuntimeError("下载到空文件")
        os.replace(part, target)
        return written
    finally:
        if os.path.exists(part):
            try:
                os.remove(part)
            except OSError:
                pass


def save_render_rec(out, rec):
    path = out + ".render.json"
    try:
        write_json_atomic(path, rec)
    except OSError as exc:
        print(f"[cloud] 写 {os.path.basename(path)} 失败（不影响成片）：{exc}", flush=True)


def main(argv=None):
    ap = argparse.ArgumentParser(description="使用 HeyGen HyperFrames Cloud 渲染 KB Cut 整片")
    ap.add_argument("package", help="工作文件/hyperframes/package 目录")
    ap.add_argument("output", help="下载后的中间 raw.mp4 路径（本机还会再压成交付码率）")
    ap.add_argument("--aspect-ratio", choices=["16:9", "9:16"], default=None)
    ap.add_argument("--quality", choices=["draft", "standard", "high"], default="high")
    ap.add_argument("--dry-run", action="store_true", help="只做资格/体积/积分预估，不联网提交")
    ap.add_argument("--retry-failed", action="store_true",
                    help="云端明确 failed 后，显式允许用新幂等键再提交一次（可能再次扣积分）")
    args = ap.parse_args(argv)

    pkg = os.path.abspath(args.package)
    out = os.path.abspath(args.output)
    if not os.path.isdir(pkg) or not os.path.isfile(os.path.join(pkg, "index.html")):
        print(f"[cloud] 不合格：找不到渲染包或 index.html → {pkg}", flush=True)
        return 2
    try:
        probe = probe_footage(pkg)
    except Exception as exc:
        print(f"[cloud] 预检失败：{exc}", flush=True)
        return 2
    aspect_ratio = args.aspect_ratio or ("16:9" if probe["width"] > probe["height"] else "9:16")
    check = eligibility(probe, aspect_ratio)
    estimated = estimate_credits(probe.get("duration", 0), args.quality)
    if args.dry_run:
        print(json.dumps({
            "eligible": check["ok"], "reasons": check["reasons"], "package": pkg,
            "probe": probe, "aspect_ratio": aspect_ratio, "quality": args.quality,
            "fps": FPS, "resolution": RESOLUTION,
            "estimated_credits": estimated,
            "credits_per_minute": CREDITS_PER_MIN.get(args.quality),
        }, ensure_ascii=False, indent=2), flush=True)
        return 0 if check["ok"] else 2
    if not check["ok"]:
        for why in check["reasons"]:
            print(f"[cloud] 不送云：{why}", flush=True)
        return 2

    ledger_path = out + LEDGER_SUFFIX
    fingerprint = package_fingerprint(pkg)
    params_slug = param_slug(aspect_ratio, args.quality)
    ledger = read_json(ledger_path, {}) or {}
    same_job = (ledger.get("package_fingerprint") == fingerprint
                and ledger.get("params_slug") == params_slug)
    if not same_job:
        if ledger:
            # 包换了：旧账本改名保留，不用旧 render_id 污染新任务的幂等判断。
            stamp = time.strftime("%Y%m%d-%H%M%S")
            try:
                old = ledger_path + ".bak-" + stamp
                os.replace(ledger_path, old)
                print(f"[cloud] 旧账本已保留 → {old}", flush=True)
            except OSError:
                pass
        ledger = {}
    if not ledger:
        ledger = {
            "schema": 1, "package": pkg, "output": out,
            "package_fingerprint": fingerprint, "params_slug": params_slug,
            "backend": "heygen-hyperframes-cloud", "provider_cli_version": "hyperframes 0.7.6",
            "aspect_ratio": aspect_ratio, "fps": FPS, "resolution": RESOLUTION,
            "quality": args.quality, "attempt": 1,
            "idempotency_key": make_idempotency_key(fingerprint, aspect_ratio, args.quality, 1),
            "render_id": None, "status": "new", "created_at": now_text(),
            "estimated_credits": estimated,
        }
    elif ledger.get("status") == "failed":
        if not args.retry_failed:
            print(f"[cloud] 同一个包上一次明确失败（render_id={ledger.get('render_id')}）："
                  f"{ledger.get('failure_message', '无详情')}\n"
                  "         为避免重复扣积分，默认不重提；确认要再试才加 --retry-failed。", flush=True)
            return 5
        attempt = int(ledger.get("attempt") or 1) + 1
        ledger.update({
            "attempt": attempt,
            "idempotency_key": make_idempotency_key(fingerprint, aspect_ratio, args.quality, attempt),
            "render_id": None, "status": "new", "failure_message": None,
            "retry_of_render_id": ledger.get("render_id"), "created_at": now_text(),
        })
        print(f"[cloud] --retry-failed：第 {attempt} 次提交（会开新的计费任务）", flush=True)

    def save_ledger():
        write_json_atomic(ledger_path, ledger)

    printed_done = ledger.get("status") == "downloaded" and os.path.isfile(out)
    if printed_done and os.path.getsize(out) > 0:
        print(f"[cloud] 沿用已下载结果 render_id={ledger.get('render_id')} "
              f"{os.path.getsize(out)}B → {out}", flush=True)
        return 0

    t0 = time.monotonic()
    ledger["last_run_at"] = now_text()
    if ledger.get("status") in {"wait_timeout", "submitted_unknown", "submit_failed", "new"}:
        ledger["status"] = "new" if not ledger.get("render_id") else ledger.get("status")

    if not ledger.get("render_id"):
        print(f"[cloud] 上传并提交（{probe['width']}×{probe['height']} / {aspect_ratio} / "
              f"{args.quality} / 约 {estimated} 积分，实际以回执为准）…", flush=True)
        ledger["status"] = "submitting"
        save_ledger()
        detail, err, timeout_exc = submit(
            pkg, aspect_ratio, args.quality, ledger["idempotency_key"])
        if not detail:
            ledger["last_error"] = err
            ledger["status"] = "submitted_unknown" if timeout_exc else "submit_failed"
            save_ledger()
            print(f"[cloud] 提交未拿到 render_id：{err}", flush=True)
            if ledger["status"] == "submitted_unknown":
                print("         重跑同一命令会用同一幂等键续查/续提，不会重复扣费。", flush=True)
            return 3
        ledger["render_id"] = detail["render_id"]
        ledger["status"] = detail.get("status") or "queued"
        ledger["submitted_at"] = now_text()
        ledger["last_error"] = None
        save_ledger()
        print(f"[cloud] 已提交 render_id={ledger['render_id']}；之后断网/退出可重跑续查", flush=True)
    else:
        print(f"[cloud] 续查已有任务 render_id={ledger['render_id']} "
              f"（不会重复提交）…", flush=True)

    rid = ledger["render_id"]
    deadline = time.monotonic() + MAX_WAIT_MIN * 60
    consecutive_errors = 0
    last_status = None
    detail = None
    while True:
        try:
            detail = get_detail(rid)
            consecutive_errors = 0
        except Exception as exc:
            consecutive_errors += 1
            ledger["last_error"] = clean(str(exc), 1000)
            ledger["last_poll_at"] = now_text()
            save_ledger()
            print(f"[cloud] 轮询出错 {consecutive_errors}/{MAX_POLL_ERRORS}：{exc}", flush=True)
            if consecutive_errors >= MAX_POLL_ERRORS:
                print("[cloud] 连续轮询失败，保留 submitted 状态；恢复网络后重跑同命令续查。", flush=True)
                return 4
            if time.monotonic() >= deadline:
                print("[cloud] 等待超时，任务可能仍在云上跑；稍后重跑同命令续查。", flush=True)
                return 4
            time.sleep(POLL_INTERVAL)
            continue

        status = str(detail.get("status") or "unknown").lower()
        if status != last_status or status in {"completed", "failed"}:
            print(f"[cloud] {rid} status={status}", flush=True)
            last_status = status
        ledger["status"] = status
        ledger["last_poll_at"] = now_text()
        ledger["last_error"] = None
        for src, dst in (("duration", "duration"),
                         ("quality", "provider_quality"),
                         ("resolution", "provider_resolution"),
                         ("fps", "provider_fps"),
                         ("format", "provider_format")):
            if detail.get(src) is not None:
                ledger[dst] = detail[src]
        if status == "failed":
            ledger["failure_message"] = clean(
                str(detail.get("failure_message") or "云端未返回 failure_message"), 1000)
            save_ledger()
            print(f"[cloud] 云端渲染失败：{ledger['failure_message']}", flush=True)
            return 5
        if status == "completed":
            save_ledger()
            break
        save_ledger()
        if time.monotonic() >= deadline:
            ledger["status"] = "wait_timeout"
            save_ledger()
            print(f"[cloud] 等满 {MAX_WAIT_MIN:g} 分钟仍在 {status}；稍后重跑同命令续查。", flush=True)
            return 4
        time.sleep(POLL_INTERVAL)

    # 下载地址是短时签名 URL：绝不写进账本/日志。
    url = detail.get("video_url")
    if not url:
        # 完成回执缺 URL 时不重新渲染；下一次 get 通常会带新的签名地址。
        ledger["status"] = "wait_timeout"
        ledger["last_error"] = "completed 但回执没有 video_url"
        save_ledger()
        print("[cloud] 已完成但本次回执没带 video_url；重跑同命令再取一次。", flush=True)
        return 4
    last_download_err = None
    for attempt in range(1, 4):
        try:
            print(f"[cloud] 完成，下载到 {out}（第 {attempt} 次尝试）…", flush=True)
            nbytes = download_video(url, out)
            last_download_err = None
            break
        except urllib.error.HTTPError as exc:
            last_download_err = exc
            print(f"[cloud] 下载 HTTP {exc.code}；尝试换一个新签名地址…", flush=True)
            try:
                fresh = get_detail(rid)
                url = fresh.get("video_url") or url
            except Exception as fresh_exc:
                print(f"[cloud] 取新地址失败：{fresh_exc}", flush=True)
            time.sleep(min(2 * attempt, 6))
        except Exception as exc:
            last_download_err = exc
            print(f"[cloud] 下载失败：{exc}", flush=True)
            time.sleep(min(2 * attempt, 6))
    if last_download_err is not None:
        ledger["status"] = "download_failed"
        ledger["last_error"] = clean(str(last_download_err), 800)
        save_ledger()
        print("[cloud] 已渲染完成但没下载成功。不会重渲染；稍后重跑同命令只重下。", flush=True)
        return 6

    wall = time.monotonic() - t0
    ledger["status"] = "downloaded"
    ledger["downloaded_at"] = now_text()
    ledger["output_bytes"] = nbytes
    ledger["wall_seconds_this_run"] = round(wall, 1)
    ledger["last_error"] = None
    save_ledger()
    rec = {
        "at": now_text(), "package": pkg, "output": out, "backend": "heygen-hyperframes-cloud",
        "render_id": rid, "wall_seconds": round(wall, 1), "exit_code": 0,
        "estimated_credits": ledger.get("estimated_credits"),
        "quality": args.quality, "resolution": RESOLUTION, "fps": FPS,
        "aspect_ratio": aspect_ratio, "output_mb": round(nbytes / 1048576, 1),
    }
    save_render_rec(out, rec)
    append_times(rec)
    print(f"[cloud] ✓ 下载完成 {nbytes / 1048576:.1f}MB，用时 {wall / 60:.1f} 分钟；"
          f"接下来照旧由本机做响度/4Mbps/验收。", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
