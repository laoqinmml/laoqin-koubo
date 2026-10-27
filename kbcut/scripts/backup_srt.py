# -*- coding: utf-8 -*-
"""字幕返工前的原稿备份（KB Cut 本地定制）。

为什么需要
----------
字幕断行/纠错经常是**原地覆盖** `复核转写/<stem>_口播优化版.srt`，而修补
脚本又要求「每次从同一份原始断行重算」，否则会在已经改坏的文件上二次加工。
所以改 SRT 之前必须先留一份原件，且原件不能和工件放在同一层目录——修补脚本
用 `os.listdir(复核转写)` 取第一个 .srt 当原稿，放同层会被自己当成原稿。

放在哪
------
    工作目录/
      复核转写/<stem>_口播优化版.srt      ← 工件，会被反复覆盖
      _srt备份/<stem>_口播优化版.srt      ← 原件，只写一次，永不覆盖

备份跟着项目走：项目目录改名/搬走/删除，备份一起走，不会在批次目录旁边留下
游离的 `MMDD_bak_srts/`。

用法
----
    # 改 SRT 之前：备份（可重复执行，已存在则保留最早的原件）
    python backup_srt.py "<项目>/工作文件"

    # 需要从头重算时：把原件还原回 复核转写/
    python backup_srt.py "<项目>/工作文件" --restore

也可以直接传项目目录（自动识别其中的 `工作文件`），或传 `复核转写` 目录。
"""
from __future__ import annotations

import argparse
import io
import os
import shutil
import sys

DEFAULT_SRT_DIR = '复核转写'
BAK_DIRNAME = '_srt备份'


def resolve_workdir(raw: str) -> str:
    """接受 项目目录 / 工作文件 / 复核转写 三种入口，统一成「工作文件」目录。"""
    p = os.path.abspath(raw)
    if not os.path.isdir(p):
        fail('目录不存在：%s' % p)
    if os.path.basename(p) == DEFAULT_SRT_DIR:
        return os.path.dirname(p)
    if os.path.isdir(os.path.join(p, '工作文件')):
        return os.path.join(p, '工作文件')
    return p


def fail(msg: str, code: int = 2) -> None:
    sys.stderr.write('[backup_srt] %s\n' % msg)
    raise SystemExit(code)


def srt_files(srt_dir: str) -> list[str]:
    """只取复核转写这一层的 .srt（非递归，避开 _srt备份 自身）。"""
    return sorted(f for f in os.listdir(srt_dir)
                  if f.lower().endswith('.srt')
                  and os.path.isfile(os.path.join(srt_dir, f)))


def do_backup(srt_dir: str, bak_dir: str) -> int:
    files = srt_files(srt_dir)
    if not files:
        sys.stderr.write('[backup_srt] 复核转写里没有 .srt，跳过：%s\n' % srt_dir)
        return 1
    os.makedirs(bak_dir, exist_ok=True)
    copied, kept = [], []
    for name in files:
        src = os.path.join(srt_dir, name)
        dst = os.path.join(bak_dir, name)
        if os.path.exists(dst):
            kept.append(name)          # 最早那份才是原件，绝不覆盖
            continue
        shutil.copy2(src, dst)
        copied.append(name)
    print('备份 %d 个 SRT → %s（已存在跳过 %d 个）'
          % (len(copied), bak_dir, len(kept)))
    for name in kept:
        print('  保留原件：%s' % name)
    return 0


def do_restore(srt_dir: str, bak_dir: str) -> int:
    if not os.path.isdir(bak_dir):
        fail('没有备份可还原：%s' % bak_dir)
    files = srt_files(bak_dir)
    if not files:
        fail('备份目录是空的：%s' % bak_dir)
    for name in files:
        shutil.copy2(os.path.join(bak_dir, name), os.path.join(srt_dir, name))
        print('还原：%s' % name)
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(
        description='KB Cut 字幕原稿备份/还原（备份到 工作文件/_srt备份/）')
    ap.add_argument('workdir', help='项目目录、工作文件 或 复核转写 目录')
    ap.add_argument('--srt-dir', default=DEFAULT_SRT_DIR,
                    help='复核转写目录名（默认：复核转写）')
    ap.add_argument('--restore', action='store_true',
                    help='把备份的原件还原回复核转写（覆盖工件）')
    ap.add_argument('--dry-run', action='store_true', help='只打印将要做什么')
    args = ap.parse_args()

    workdir = resolve_workdir(args.workdir)
    srt_dir = os.path.join(workdir, args.srt_dir)
    bak_dir = os.path.join(workdir, BAK_DIRNAME)
    if not os.path.isdir(srt_dir):
        fail('找不到复核转写目录：%s' % srt_dir)
    if os.path.normcase(bak_dir) == os.path.normcase(srt_dir):
        fail('备份目录不能等于复核转写目录')

    if args.dry_run:
        print('工作文件：%s' % workdir)
        print('工件目录：%s' % srt_dir)
        print('备份目录：%s' % bak_dir)
        print('待处理：%s' % (', '.join(
            srt_files(bak_dir if args.restore else srt_dir)) or '(无)'))
        return 0

    return do_restore(srt_dir, bak_dir) if args.restore else do_backup(srt_dir, bak_dir)


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
    sys.exit(main())
