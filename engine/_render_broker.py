#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""全局渲染闸门：限制**本机同时跑几条** `hyperframes render`（默认 2 条）。

历史
----
- 2026-09-19：5–6 条 render 并发会把 Chrome 抢死（CPU 归零、帧不再增长、
  `footage.mp4 ERR_ABORTED` / `Parallel capture timed out`），单条独占时 9.5 分钟正常跑完。
  当时改成「同一时刻只允许一条」的串行闸门。
- 2026-10-10 **实测重标定**（60 秒片子，1080×1920，同一份 package）：

  | 配置 | 单条耗时 | 折算吞吐 |
  |---|---|---|
  | 1 条 × 4 worker（串行） | 209.6s | 1.00× |
  | 1 条 × 4 worker（关 --gpu） | 272.1s | 0.77× |
  | **2 条 × 2 worker（并发）** | **273s 跑完 2 条 → 平均 136.5s** | **1.59×** |

  即：两条并发各让出半个 CPU，总吞吐反而高 59%，且没有触发当年的 Chrome 饥饿。
  所以默认并发度定为 **2**（不是当年的 1，也不是会导致抢死的 5–6）。
  用 `RENDER_SLOTS=1` 可一键回退成老的串行行为。

用法（与原调用完全兼容）
------------------------
    python "E:\\DSH\\自动剪辑DS\\_render_broker.py" "<package 目录>" "<输出 raw.mp4>" [额外参数...]

抢一个空闲槽位（O_EXCL 建锁文件，写入自己的 PID）→ 跑 render（输出直通并旁路解析阶段耗时）
→ 释放槽位。槽位全忙就每 15 秒重试；**持锁 PID 已不存在**或锁 45 分钟没更新 → 判死锁并接管。

阶段耗时落盘（2026-10-10 新增）
-------------------------------
hyperframes 的 `[Render:trace]` 行里带有每个阶段的 `durationMs`，本脚本把它旁路解析出来写进：

- `<输出文件>.render.json`：这一条的 render 总耗时、各阶段耗时、worker 数、槽位等待时间；
- `E:\\DSH\\自动剪辑DS\\_render_times.jsonl`：追加一行汇总，方便一次批次跑完直接看全貌。

`compile` 是**固定约 100–116 秒的死开销**（与片子长短无关，实测 8 秒的片子也要 115.9s），
占短片渲染时间的一半以上 —— 这条日志就是为了让这件事一直可见，别再靠猜。

环境变量
--------
- `RENDER_SLOTS`        并发槽位数，默认 2
- `RENDER_TIMES_JSONL`  阶段耗时的追加日志路径，默认 `<脚本目录>/_render_times.jsonl`
- 其余参数原样透传给 `hyperframes render`（大号要 `--hdr` 等）。
"""
import json
import os
import re
import subprocess
import sys
import time

# hyperframes 的进度条用了 ░▒▓ 这类字符；Windows 上 stdout 被重定向时 Python 会退回
# GBK，直通打印会 UnicodeEncodeError 崩在渲染中途（2026-10-10 实测踩到）。
try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass

DS = os.path.dirname(os.path.abspath(__file__))
LOCK_BASE = os.path.join(DS, '_render')
SLOTS = max(1, int(os.environ.get('RENDER_SLOTS') or 2))
STALE = 45 * 60
POLL = 15
MAXWAIT = 180 * 60
TIMES_JSONL = os.environ.get('RENDER_TIMES_JSONL') or os.path.join(DS, '_render_times.jsonl')

# hyperframes 的 trace 行；只关心阶段结束那一条（带 durationMs）
TRACE_RE = re.compile(r'"phase":"(?P<phase>[a-z_]+)","status":"end".*?"durationMs":(?P<ms>\d+)')
WORKERS_RE = re.compile(r'"workerCount":(\d+)')


def _alive(pid):
    """PID 是否还活着（Windows，不依赖 psutil）。"""
    try:
        out = subprocess.run(["tasklist", "/FI", f"PID eq {int(pid)}", "/NH"],
                             capture_output=True, text=True, errors="replace").stdout or ""
        return str(int(pid)) in out
    except Exception:
        return True          # 查不了就当它还活着，走超时兜底


def _lock_path(slot):
    return f"{LOCK_BASE}.{slot}.lock"


def _holder(slot):
    """返回 (pid, 锁年龄秒)；读不到就 (0, age)。"""
    p = _lock_path(slot)
    try:
        age = time.time() - os.path.getmtime(p)
    except OSError:
        return None
    try:
        with open(p) as f:
            pid = int((f.read() or "0").strip() or 0)
    except (OSError, ValueError):
        pid = 0
    return pid, age


def acquire():
    """抢任意一个空闲槽位，返回 (槽位号, 等待秒数)；超时返回 (None, 等待秒数)。"""
    t0 = time.time()
    while True:
        for slot in range(SLOTS):
            try:
                fd = os.open(_lock_path(slot), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(fd, str(os.getpid()).encode())
                os.close(fd)
                return slot, time.time() - t0
            except FileExistsError:
                pass
        # 全忙：看看有没有死锁可接管
        for slot in range(SLOTS):
            h = _holder(slot)
            if h is None:
                continue
            pid, age = h
            if pid and not _alive(pid):
                print(f"[broker] 槽位 {slot} 持锁进程已不存在，接管锁", flush=True)
            elif age > STALE:
                print(f"[broker] 槽位 {slot} 锁已 {age/60:.0f} 分钟未更新，判为死锁，接管", flush=True)
            else:
                continue
            try:
                os.remove(_lock_path(slot))
            except OSError:
                pass
            break
        else:
            if time.time() - t0 > MAXWAIT:
                print("[broker] 等槽位超时，放弃", flush=True)
                return None, time.time() - t0
            busy = "；".join(
                f"槽位{s}=pid {(_holder(s) or (0, 0))[0]}"
                f"（{(_holder(s) or (0, 0))[1]/60:.1f} 分钟）" for s in range(SLOTS))
            print(f"[broker] {SLOTS} 个槽位都忙（{busy}），{POLL}s 后重试…", flush=True)
            time.sleep(POLL)
            continue
        continue


def _phase_table(text):
    """从 hyperframes 输出里提取各阶段耗时（取每个阶段最后一次 end）。"""
    phases, workers = {}, None
    for m in TRACE_RE.finditer(text):
        phases[m.group("phase")] = round(int(m.group("ms")) / 1000.0, 1)
    w = WORKERS_RE.search(text)
    if w:
        workers = int(w.group(1))
    return phases, workers


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        return 2
    pkg, out, extra = sys.argv[1], sys.argv[2], sys.argv[3:]

    # 调用方已经传了 `--gpu -q high`（_0923_batch.py 就是这么调的），
    # 这里只补缺、不覆盖、不重复，避免命令行里出现两遍同名参数。
    if '--gpu' not in extra:
        extra = extra + ['--gpu']
    if '-q' not in extra and '--quality' not in extra:
        extra = extra + ['-q', 'high']

    slot, waited = acquire()
    if slot is None:
        return 3
    t0 = time.time()
    try:
        cmd = ["cmd", "/c", "npx", "--yes", "hyperframes", "render", pkg] + extra + ["-o", out]
        print(f"[broker] 槽位 {slot}/{SLOTS} 开跑（等了 {waited:.0f}s）："
              + " ".join(cmd[2:]), flush=True)
        # 输出直通（保留原来的进度条体验），同时旁路收集 trace 行做阶段计时
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             text=True, encoding='utf-8', errors='replace', bufsize=1)
        buf = []
        for line in p.stdout:
            sys.stdout.write(line)
            buf.append(line)
        p.wait()
        rc = p.returncode
        wall = time.time() - t0
        print(f"[broker] render 退出码 {rc}；耗时 {wall/60:.1f} 分钟；"
              f"输出存在={os.path.exists(out)}", flush=True)

        text = "".join(buf)
        phases, workers = _phase_table(text)
        compile_s = phases.get('compile')
        aborted = ('ERR_ABORTED' in text) or ('Parallel capture timed out' in text)
        rec = {
            'at': time.strftime('%Y-%m-%d %H:%M:%S'),
            'package': pkg,
            'output': out,
            'slot': slot,
            'slots_total': SLOTS,
            'wait_seconds': round(waited, 1),
            'wall_seconds': round(wall, 1),
            'exit_code': rc,
            'workers': workers,
            'phases_seconds': phases,
            'output_mb': round(os.path.getsize(out) / 1048576, 1) if os.path.exists(out) else None,
            'chrome_abort': aborted,
        }
        try:
            with open(out + '.render.json', 'w', encoding='utf-8', newline='\n') as f:
                json.dump(rec, f, ensure_ascii=False, indent=1)
            with open(TIMES_JSONL, 'a', encoding='utf-8', newline='\n') as f:
                f.write(json.dumps(rec, ensure_ascii=False) + '\n')
        except OSError as e:
            print(f"[broker] 阶段耗时写盘失败（不影响成片）：{e}", flush=True)

        if phases:
            print("[broker] 阶段耗时：" + "  ".join(
                f"{k}={v}s" for k, v in phases.items()), flush=True)
        if compile_s and compile_s > 60:
            print(f"[broker] 注意：compile 固定开销 {compile_s}s（与片长无关，短片也照付）",
                  flush=True)
        if aborted:
            print("[broker] 检测到 Chrome 中止字样 —— 可能并发过高，"
                  f"可改用 RENDER_SLOTS=1 串行重跑这条", flush=True)
        return rc
    finally:
        try:
            os.remove(_lock_path(slot))
        except OSError:
            pass


if __name__ == "__main__":
    sys.exit(main())

