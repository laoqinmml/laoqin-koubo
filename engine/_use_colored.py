# -*- coding: utf-8 -*-
"""使用「用户提供的正常颜色文件」作为打包源：**不做任何色调映射/调色**。

2026-09-20 用户决定：颜色由他自己给正常色彩的成片，流程里所有 HDR→SDR / tone-map /
标定 动作全部取消。本脚本只做三件事：
  1. 从投放目录里按 stem 匹配文件；
  2. 原样复制成 `<项目>/工作文件/<stem>_包装用_sdr.mp4`（仅重命名，不转码、不改色）；
  3. 重跑 make-package 把新源打进 package。

投放目录（任一）：
  E:\\DSH\\自动剪辑DS\\_colored_in\\     ← 推荐
  E:\\DSH\\自动剪辑DS\\_jianying_out\\
  E:\\DSH\\自动剪辑DS\\_handbrake_out\\
文件名需以 stem 开头（080734 / 081231 / 082216 / 082552 / 082923）。

用法: python _use_colored.py [--go] [--stems 082216]
"""
import argparse
import glob
import os
import shutil
import subprocess
import sys

sys.path.insert(0, r"E:\DSH\自动剪辑DS")
from _materials_small import COPY, proj_of  # noqa: E402

KBCUT = r"E:\DSH\自动剪辑DS\laoqin-koubo\kbcut\scripts"
DROP_DIRS = [r"E:\DSH\自动剪辑DS\_colored_in",
             r"E:\DSH\自动剪辑DS\_jianying_out",
             r"E:\DSH\自动剪辑DS\_handbrake_out"]
STEMS = ["080734", "081231", "082216", "082552", "082923"]


def find(stem):
    for d in DROP_DIRS:
        if not os.path.isdir(d):
            continue
        hits = [f for f in sorted(glob.glob(os.path.join(d, "*")))
                if os.path.isfile(f) and os.path.basename(f).startswith(stem)
                and os.path.splitext(f)[1].lower() in (".mp4", ".mov", ".mkv", ".m4v")]
        if hits:
            return hits[0]
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--go", action="store_true")
    ap.add_argument("--stems", default=None)
    a = ap.parse_args()
    stems = a.stems.split(",") if a.stems else STEMS
    found = {s: find(s) for s in stems}
    for s in stems:
        print("%-8s %s" % (s, found[s] or "（没找到文件）"))
    if not a.go:
        print("\n（演练模式，加 --go 才复制并重新打包）")
        return 0
    for s in stems:
        src = found[s]
        if not src:
            continue
        for acc in ("小号1", "小号2"):
            proj = proj_of(acc, s)
            w = os.path.join(proj, "工作文件")
            if not os.path.isdir(w):
                print("跳过（无工作文件）", proj, flush=True)
                continue
            dst = os.path.join(w, "%s_包装用_sdr.mp4" % s)
            shutil.copyfile(src, dst)
            r = subprocess.run(["node", os.path.join(KBCUT, "make-package.cjs"),
                                "--input-choices", os.path.join(w, "input_choices.json"),
                                "--srt", os.path.join(w, "复核转写", "%s_口播优化版.srt" % s),
                                "--video", dst,
                                "--output", os.path.join(w, "hyperframes", "package")],
                               capture_output=True, text=True, encoding="utf-8",
                               errors="replace")
            print("%s 用 %s 重新打包 %s/%s" % ("✓" if r.returncode == 0 else "✗",
                                              os.path.basename(src), acc, s), flush=True)
    print("\n完成（未做任何颜色处理）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
