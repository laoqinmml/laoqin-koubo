#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""字幕烧录前的文字校对门（2026-11-18 立，用户要求「把重新检查字幕固定到烧录之前」）。

为什么要有这一步
----------------
ASR 只给「读音」，给不了「这个词到底该是哪个」。2026-11-18 的 1118 批次里，
20 条片子一共查出 46 处错字：`外贸搜索`→`外贸SOHO`、`必要`/`这个药`→`密钥`、
`注册都不会发给你`→`图册…`、`5个的自然流量`→`谷歌…`、`夫妻党`→`夫妻档`、
`Facebook后台`→`FB后台`……这些都不是断行问题，是**词本身错了**，
而 `qc`（偏置/切词/超长）一条都查不出来。字是烧进画面的，渲完再改就要重渲 2 小时，
所以在 `render` 之前加这道门。

用法
----
    # 单条（引擎 stage_render 内部就是这么调的）
    python check_subtitle_text.py --srt <项目>/工作文件/复核转写/T1_口播优化版.srt --cap 13

    # 整批
    python check_subtitle_text.py --root "E:\\自动剪辑\\1118" --match "1118_*"

    # 追加当批自定义错词（错→对），可多次
    python check_subtitle_text.py --srt ... --cap 24 --word "ODEX=Codex" --word "Workbody=WorkBuddy"

退出码
------
    0  没有 FAIL（WARN 只提示）
    1  有 FAIL，**不许烧录**
    2  输入有问题（文件不存在等）

判定分级
--------
FAIL（阻塞烧录）：品牌全称、内置误听表命中、行宽超上限、时间重叠 / 块结构损坏。
WARN（提示但放行）：≥3 连叠字口吃、英文术语小写、"谷歌"这类待确认写法。
"""
import argparse
import fnmatch
import glob
import io
import os
import re
import sys

try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass

# ── 内置误听表：(错的写法, 正确写法, 说明) ─────────────────────────────
# 只收「跨批次反复出现、且上下文不会误伤」的。同一读音在不同语境可能是对的
# （例如「搜索量」「搜不出来」里的「搜索」就是对的），所以这里只写**整段短语**。
KNOWN_WRONG = [
    ('搜索有没有机会', '外贸SOHO有没有机会', 'SOHO 被听成「搜索」'),
    ('销售有没有机会', '外贸SOHO有没有机会', 'SOHO 被听成「销售」'),
    ('售后有没有机会', '外贸SOHO有没有机会', 'SOHO 被听成「售后」'),
    ('或者说售后来讲', '或者说SOHO来讲', 'SOHO 被听成「售后」'),
    ('夫妻党', '夫妻档', '「档」被听成「党」'),
    ('必要但是', '密钥但是', '「密钥」被听成「必要」'),
    ('这个药', '这个密钥', '「密钥」被听成「药」'),
    ('注册都不会发给你', '图册都不会发给你', '「图册」被听成「注册」'),
    ('5个的自然流量', '谷歌的自然流量', '「谷歌」被听成「5个」'),
    ('来后就是', '然后就是', '「然后」被听成「来后」'),
    ('对后就是', '然后就是', '「然后」被听成「对后」'),
    ('Workbody', 'WorkBuddy', '工具名大小写'),
    ('整体装一下', '本体装一下', '「本体」被听成「整体」'),
    ('其实其实', '其实', '口头重复'),
    ('还有马阿里巴巴', '还有阿里巴巴', '多了一个「马」'),
    ('可尽可能', '尽可能', '多了一个「可」'),
    ('很尽可能', '尽可能', '多了一个「很」'),
    ('大部分的经历', '大部分的精力', '「精力」被听成「经历」'),
]

# 品牌全称（文案红线里就有，字幕同样不该出现全称）
BRAND_FULL = [('Facebook', 'FB'), ('Instagram', 'IG'), ('WhatsApp', 'WA')]
BRAND_WARN = [('Youtube', '油^管'), ('YouTube', '油^管'), ('谷歌', '谷^哥'), ('Google', '谷^哥')]

# 英文术语：出现小写即提示（大小写不规范）
TERMS = ['Codex', 'Skill', 'Agent', 'Cloudflare', 'ChatGPT', 'Notion', 'Figma']
# 合法叠词白名单（不进 WARN）
DUP_OK = set('忙碌七八一步点想看试说哈慢天人好常往轻大小太巴啊呢嘛呀得地了的'
             'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789')


def parse_srt(path):
    raw = io.open(path, encoding='utf-8-sig').read().replace('\r\n', '\n').strip()
    blocks = []
    for blk in raw.split('\n\n'):
        lines = [l for l in blk.split('\n') if l.strip()]
        if not lines:
            continue
        if len(lines) < 3:
            blocks.append({'bad': True, 'raw': blk})
            continue
        m = re.match(r'(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)',
                     lines[1].strip())
        if not m:
            blocks.append({'bad': True, 'raw': blk})
            continue
        g = [int(x) for x in m.groups()]
        st = g[0] * 3600 + g[1] * 60 + g[2] + g[3] / 1000.0
        en = g[4] * 3600 + g[5] * 60 + g[6] + g[7] / 1000.0
        blocks.append({'st': st, 'en': en, 'lines': lines[2:]})
    return blocks


def nchars(s):
    return len([c for c in s if not c.isspace()])


def proj_name(p):
    """从路径里取项目目录名（…/<项目>/工作文件/复核转写/xxx.srt）。"""
    parts = os.path.normpath(p).split(os.sep)
    if '复核转写' in parts:
        i = parts.index('复核转写')
        if i >= 2:
            return parts[i - 2]
        if i >= 1:
            return parts[i - 1]
    return os.path.basename(p)


def check_one(path, cap, extra_words):
    fails, warns = [], []
    blocks = parse_srt(path)
    if not blocks:
        fails.append('字幕为空')
        return fails, warns, 0
    text_all = ''
    prev_en = -1.0
    for i, b in enumerate(blocks, 1):
        if b.get('bad'):
            fails.append(f'#{i} 块结构损坏（缺时间码或文本行）')
            continue
        if b['en'] <= b['st']:
            fails.append(f'#{i} 结束时间不大于开始时间')
        if b['st'] < prev_en - 0.05:
            fails.append(f'#{i} 时间重叠（起点早于上一条终点）')
        prev_en = max(prev_en, b['en'])
        for ln in b['lines']:
            if nchars(ln) > cap:
                fails.append(f'#{i} 超 {cap} 字（{nchars(ln)} 字）：{ln}')
            text_all += ln

    # 1. 内置误听表
    for bad, good, why in KNOWN_WRONG + list(extra_words):
        if bad in text_all:
            fails.append(f'误听「{bad}」应作「{good}」（{why}）')

    # 2. 品牌全称
    for bad, good in BRAND_FULL:
        if bad in text_all:
            fails.append(f'品牌用了全称「{bad}」，字幕统一写 {good}')
    for bad, good in BRAND_WARN:
        if bad in text_all:
            warns.append(f'品牌「{bad}」建议按红线写 {good}（字幕可保留，人工确认）')

    # 3. ≥3 连叠字口吃
    for m in re.finditer(r'([\u4e00-\u9fff])\1{2,}', text_all):
        ch = m.group(1)
        if ch not in DUP_OK:
            fails.append(f'口吃重复「{m.group(0)}」（应只留一个）')

    # 4. 英文术语小写
    low = text_all.lower()
    for t in TERMS:
        if t.lower() in low and t not in text_all:
            # 只提示，且排除「Terminal」这类包含关系
            if re.search(r'(?<![A-Za-z])' + re.escape(t.lower()) + r'(?![A-Za-z])', text_all):
                warns.append(f'术语「{t}」写成小写')

    return fails, warns, len(blocks)


def main():
    ap = argparse.ArgumentParser(description='字幕烧录前文字校对')
    ap.add_argument('--srt', default=None, help='单条 SRT')
    ap.add_argument('--cap', type=int, default=None, help='每行字数上限（竖屏 13 / 横屏 24）')
    ap.add_argument('--root', default=None, help='批量：项目根目录')
    ap.add_argument('--match', default='*', help='批量：目录名匹配（默认全部）')
    ap.add_argument('--word', action='append', default=[],
                    help='追加错词「错=对」，可多次')
    ap.add_argument('--quiet', action='store_true')
    a = ap.parse_args()

    extra = []
    for w in a.word:
        if '=' not in w:
            print(f'--word 格式应为 错=对，收到 {w!r}', file=sys.stderr)
            return 2
        bad, good = w.split('=', 1)
        extra.append((bad.strip(), good.strip(), '当批指定'))

    targets = []
    if a.srt:
        if not os.path.isfile(a.srt):
            print(f'找不到 {a.srt}', file=sys.stderr)
            return 2
        cap = a.cap or (13 if '大号' in proj_name(a.srt) else 24)
        targets.append((a.srt, cap))
    elif a.root:
        for p in sorted(glob.glob(os.path.join(a.root, '**', '复核转写', '*_口播优化版.srt'), recursive=True)):
            proj = proj_name(p)
            if not fnmatch.fnmatch(proj, a.match) and a.match != '*':
                continue
            cap = a.cap or (13 if '_大号_' in proj else 24)
            targets.append((p, cap))
    else:
        print('要么 --srt，要么 --root', file=sys.stderr)
        return 2

    if not targets:
        print('没有找到字幕文件', file=sys.stderr)
        return 2

    total_fail = total_warn = 0
    for p, cap in targets:
        fails, warns, n = check_one(p, cap, extra)
        name = proj_name(p)
        total_fail += len(fails)
        total_warn += len(warns)
        if fails or warns:
            print(f'\n── {name}（{n} 段，上限 {cap} 字）')
            for f in fails:
                print(f'  ✗ {f}')
            for w in warns:
                print(f'  ! {w}')
        elif not a.quiet:
            print(f'  ✓ {name}（{n} 段）')

    print(f'\n合计 {len(targets)} 条：FAIL {total_fail} / WARN {total_warn}')
    if total_fail:
        print('字幕有硬错误，**不许烧录**：先按上面的提示改 SRT，再重跑 package → render。')
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
