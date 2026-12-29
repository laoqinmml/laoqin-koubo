#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""在 E 盘真源与 `laoqin-koubo/engine/` 镜像之间同步引擎脚本，并检测漂移。

真源：`E:\\DSH\\自动剪辑DS\\`（技能文档里命令指向的那份，**改这里**）
镜像：`<repo>/engine/`（入库留痕的那份，**不要直接改**）

默认按 SHA-256 比对，只复制内容有差异的文件；内容一致跳过。

用法
----
    python engine/sync.py            # 同步真源 → 镜像
    python engine/sync.py --check    # 只检查不写入；有漂移时退出码 1，并打印差异清单

为什么用 Python 而不是 .ps1：本机 PowerShell 执行策略是 Restricted
（`running scripts is disabled`），`.ps1` 得靠 `-ExecutionPolicy Bypass` 才能跑；
而引擎本来就是 Python，用它更省事。
"""
import argparse
import hashlib
import os
import shutil
import sys

# Windows 上输出被重定向时 Python 会退回 GBK，打印 ✓ 会 UnicodeEncodeError
# （2026-10-10 实测踩到，与 _render_broker.py 同一类坑）。强制 UTF-8 并容错。
try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_SOURCE = r'E:\DSH\自动剪辑DS'

# ── 镜像清单：新增引擎脚本时在这里加一行 ──────────────────────────────
FILES = [
    '_0923_batch.py',
    '_0923_publish.py',
    '_render_broker.py',
    # 2026-12-29：整片渲染可选 HeyGen 官方云适配器 + 离线模拟测试（默认仍本机）。
    '_cloud_render.py',
    '_test_cloud_render.py',
    # 2026-12-29：默认整片渲染改为 FFmpeg 原生/混合合成直出（用户决定，不回退）。
    '_ffmpeg_hybrid.py',
    '_ffmpeg_hybrid_capture.cjs',
    '_test_ffmpeg_hybrid.py',
    '_0921_srt_semantic.py',
    '_0921_qc_srt.py',
    '_0923_jobs.py',
    '_0924_jobs.py',
    '_0930_jobs.py',
    '_1009_jobs.py',
    '_1010_jobs.py',
    # 2026-10-13：1013 批次（当天新拍 8 条 + 08-02-38 一源四版）一起入库留痕。
    # `_1013_specs_new.py` 是新拍 6 条的 specs 生成器，`_1013_retitle.py` 是
    # 「与大号同义、只换表述」的封面标题批量改写脚本（2026-10-13 用户口径）。
    '_1013_jobs.py',
    '_1013_specs.json',
    '_1013_specs_new.py',
    '_1013_retitle.py',
    # 2026-10-10：1010 这个名字先被「单条批次」（IMG_7206）占用过，后来归档成下面这两个；
    # 一起入库留痕（要补发那条抖音时按 `_1010_批次记录.md` 的说明改回名字即可）。
    '_1010_单条_jobs.py',
    '_1010_单条_specs.json',
    # 2026-10-14：1014 批次（一条选题四个账号）
    '_1014_jobs.py',
    '_1014_specs.json',
    '_1014_specs_src.py',
    # 2026-10-15：1015 批次（七个选题 × 四账号，23 条）
    '_1015_jobs.py',
    '_1015_specs.json',
    '_1015_specs_src.py',
    '_1015_schedule.py',
    # 2026-10-22：1022 批次（9 选题 × 4 账号）
    '_1022_jobs.py',
    '_1022_specs.json',
    '_1022_specs_src.py',
    '_1022_add_qy.py',
    '_1022_add_dahao.py',
    '_1022_make_mirror.py',
    '_1022_schedule.py',
    # 2026-10-23：1023 批次（8 选题 × 4 账号）
    '_1023_jobs.py',
    '_1023_specs.json',
    '_1023_specs_src.py',
    '_1023_schedule.py',
    '_1023_insert.py',
    '_1023_reschedule.py',
    # 2026-10-27：1027 批次（3 选题 × 账号）
    '_1027_jobs.py',
    '_1027_specs.json',
    '_1027_specs_src.py',
    '_1027_schedule.py',
    '_1027_insert.py',
    '_1027_rename.py',
    '_0923_specs.json',
    '_0924_specs.json',
    '_0930_specs.json',
    '_1009_specs.json',
    '_1010_specs.json',
    '_use_colored.py',
    '_sync_project_paths.py',
    '_test_publish_preflight.py',
    '_render_times.jsonl',
    # 2026-10-10：重复发布排查用（技能文档 references/config.md 引用了它）
    '_check_plat_dupes.py',
]


def sha(path):
    if not os.path.isfile(path):
        return None
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser(description='同步/校验引擎脚本镜像')
    ap.add_argument('--check', action='store_true', help='只检查漂移，不写入（有漂移退出码 1）')
    ap.add_argument('--source', default=DEFAULT_SOURCE, help=f'真源目录，默认 {DEFAULT_SOURCE}')
    a = ap.parse_args()

    src_root, mirror = a.source, HERE
    if not os.path.isdir(src_root):
        print(f'真源目录不存在：{src_root}', file=sys.stderr)
        return 2

    print(f'真源：{src_root}')
    print(f'镜像：{mirror}')
    print(f"模式：{'只检查（--check）' if a.check else '同步'}\n")

    same, drift, missing = 0, [], []
    for name in FILES:
        s, d = os.path.join(src_root, name), os.path.join(mirror, name)
        if not os.path.isfile(s):
            missing.append(name)
            print(f'  ? {name:<30} 真源里没有这个文件')
            continue
        hs, hd = sha(s), sha(d)
        if hs == hd:
            same += 1
            print(f'  = {name:<30} 一致')
            continue
        drift.append(name)
        if a.check:
            print(f'  ! {name:<30} 漂移（{"镜像缺失" if hd is None else "内容不同"}）')
        else:
            shutil.copyfile(s, d)
            print(f'  → {name:<30} 已同步')

    print(f'\n一致 {same} / 漂移 {len(drift)} / 真源缺失 {len(missing)}')
    if a.check and drift:
        print('\n有漂移：真源改了但镜像没跟上。先把改动同步进镜像再一起提交：')
        for n in drift:
            print(f'  {n}')
        return 1
    if a.check:
        print('无漂移 ✓')
    return 0


if __name__ == '__main__':
    sys.exit(main())
