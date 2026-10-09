# -*- coding: utf-8 -*-
"""重组归档后，把项目内文本文件里的「旧扁平路径」同步成「新日期/分组路径」。

背景：`E:\\自动剪辑\\<项目目录>\\...` 被 precheck 的「交付文件内无旧项目名」门抓住 ——
这个门就是用来防止改名/移动后文件里还写着旧路径。

用法: python _sync_project_paths.py          # 演练，只统计
      python _sync_project_paths.py --go     # 真改写
"""
import io
import os
import re
import sys

ROOT = r"E:\自动剪辑"
DATES = ("0901", "0902", "0903", "0908", "0909", "0910", "0918")
GROUPS = ("大号", "小号1", "小号2", "小号", "企业号")
PAT = re.compile(r"^(%s)_(%s)_" % ("|".join(DATES), "|".join(GROUPS)))
TEXT_EXT = (".md", ".json", ".txt", ".srt", ".csv", ".html", ".js", ".py")
SKIP_DIR = ("hyperframes", "snapshots", "node_modules", "fonts")


def projects():
    out = []
    for date in DATES:
        dp = os.path.join(ROOT, date)
        if not os.path.isdir(dp):
            continue
        for group in os.listdir(dp):
            gp = os.path.join(dp, group)
            if not os.path.isdir(gp):
                continue
            for name in os.listdir(gp):
                p = os.path.join(gp, name)
                if os.path.isdir(p) and PAT.match(name):
                    out.append((name, p, date, group))
    return out


def read_text(path):
    with open(path, "rb") as f:
        raw = f.read()
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw[3:].decode("utf-8"), "utf-8-bom"
    for enc in ("utf-8", "gbk"):
        try:
            return raw.decode(enc), enc
        except UnicodeDecodeError:
            continue
    return None, None


def write_text(path, txt, enc):
    if enc == "utf-8-bom":
        data = b"\xef\xbb\xbf" + txt.encode("utf-8")
    else:
        data = txt.encode(enc if enc else "utf-8")
    with open(path, "wb") as f:
        f.write(data)


def main():
    go = "--go" in sys.argv
    projs = projects()
    print("扫描 %d 个项目" % len(projs))
    hits, changed_files, total_sub = [], 0, 0
    for name, path, date, group in projs:
        old = os.path.join(ROOT, name)
        new = path
        n_here = 0
        for base, dirs, files in os.walk(path):
            dirs[:] = [d for d in dirs if d not in SKIP_DIR]
            for fn in files:
                if not fn.lower().endswith(TEXT_EXT):
                    continue
                fp = os.path.join(base, fn)
                txt, enc = read_text(fp)
                if txt is None or old not in txt:
                    continue
                cnt = txt.count(old)
                n_here += cnt
                if go:
                    out = txt.replace(old, new)
                    write_text(fp, out, enc)
                changed_files += 1
        if n_here:
            total_sub += n_here
            hits.append((name, n_here))
    for name, n in hits:
        print("  %-52s %d 处" % (name, n))
    print("涉及文件 %d 个，替换 %d 处" % (changed_files, total_sub))
    if not go:
        print("\n（演练模式，加 --go 才真改写；改写统一存为无 BOM UTF-8）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
