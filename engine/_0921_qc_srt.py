# -*- coding: utf-8 -*-
"""字幕质量核对（时间同步 + 断句 + 文本）一次跑完。

时间：用成片逐词稿的实际发音时间 vs 字幕时间，统计偏置与残差；
断句：① 行首虚词 ② ≤2 字孤行 ③ **切词**（拉丁词/英文缩写被从中间切开）
      ④ 超长（>max+1）⑤ 与上一行时间重叠
文本：与成片转写做字符级比对，列出疑似错字行。

用法: python _0921_qc_srt.py <SRT> <成片words.tsv> [--max 13]
"""
import argparse, difflib, io, re, sys

sys.stdout.reconfigure(encoding='utf-8')
PUNCT = re.compile(r'[\s，。！？、,.!?：:；;]')
BAD_HEAD = set('的是了个着呢吗嘛啊吧')
LATIN = set('abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789')


def load_srt(p):
    out = []
    for blk in io.open(p, encoding='utf-8-sig').read().strip().split('\n\n'):
        L = [l for l in blk.splitlines() if l.strip()]
        if len(L) < 3:
            continue
        m = re.match(r'(\d\d):(\d\d):(\d\d,\d\d\d) --> (\d\d):(\d\d):(\d\d,\d\d\d)', L[1])
        if not m:
            continue
        f = lambda t: int(t[0]) * 3600 + int(t[1]) * 60 + float(t[2].replace(',', '.'))
        # 多行条目：保留每一行（字幕在屏上是分行的），另存拼合文本供匹配用
        raw_lines = [PUNCT.sub('', x) for x in L[2:] if x.strip()]
        out.append({'s': f(m.group(1, 2, 3)), 'e': f(m.group(4, 5, 6)),
                    'lines': raw_lines,
                    't': ''.join(raw_lines)})
    return out


def load_words(p):
    rows = []
    for k, raw in enumerate(io.open(p, encoding='utf-8-sig')):
        c = raw.rstrip('\n').split('\t')
        if len(c) < 4 or (k == 0 and c[0] == 'start'):
            continue
        try:
            rows.append((float(c[0]), float(c[1]), c[3]))
        except ValueError:
            pass
    return rows


ap = argparse.ArgumentParser()
ap.add_argument('srt'); ap.add_argument('words'); ap.add_argument('--max', type=int, default=13)
A = ap.parse_args()
srt = load_srt(A.srt)
words = load_words(A.words)

# ---------- 时间同步 ----------
chars, owner = [], []
for i, (s, e, w) in enumerate(words):
    for ch in PUNCT.sub('', w):
        chars.append(ch); owner.append(i)
full = ''.join(chars)
biases = []
# ★ 2026-09-22 换口径：用「**该条首字的词起点** − 字幕起点」。
#
# 旧口径是「窗口内最佳匹配的首词起点 − 字幕起点」，实测自带约 +1.0s 系统误差
# （曾在 shift=0、字幕起点与首字词起点严格相等时仍报 −1.00s），
# 拿它做标定就会把字幕整体提前 1 秒（循环论证）。新口径直接对应
# 用户要求「字幕出现的那一刻 = 说这句话第一个字的那一刻」。
chars_all, times_all = [], []
for s, e, w in words:
    for ch in PUNCT.sub('', w):
        chars_all.append(ch)
        times_all.append(s)
stream = ''.join(chars_all)
pos = 0
for line in srt:
    t = line['t']
    if len(t) < 2:
        continue
    j = stream.find(t[:4], max(0, pos - 20))
    if j < 0:
        continue
    pos = j
    biases.append(times_all[j] - line['s'])
biases.sort()
print('===== 时间同步（口径：首字词起点 − 字幕起点）=====')
if biases:
    n = len(biases)
    print(f'样本 {n} 条  偏置中位 {biases[n//2]:+.3f}s  均值 {sum(biases)/n:+.3f}s  '
          f'25%~75% {biases[n//4]:+.3f}~{biases[3*n//4]:+.3f}s')
    res = sorted(abs(b) for b in biases)
    print(f'绝对偏差：中位 {res[n//2]:.2f}s  90分位 {res[int(n*0.9)]:.2f}s  最大 {res[-1]:.2f}s')
    print('判定：', '✓ 字幕起点与首字发音对齐（中位 ≤0.15s）'
          if res[n//2] <= 0.15 else '✗ 起点未对齐')
else:
    print('✗ 无样本')

# ---------- 断句 ----------
# 注意：**按行**检查（一条字幕可以有多行，行才是观众看到的宽度单位）
print('\n===== 断句（按行）=====')
flat = [(i, ln) for i, l in enumerate(srt, 1) for ln in l.get('lines', [l['t']])]
bad_head = [(i, ln) for i, ln in flat if ln and ln[0] in BAD_HEAD]
short = [(i, ln) for i, ln in flat if len(ln) <= 2]
over = [(i, ln) for i, ln in flat if len(ln) > A.max + 1]
# 切词：某行结尾是拉丁且下一行开头也是拉丁。
# 例外：两侧都是**完整术语**时不算切词（例如 「…Ctrl+C」+「Ctrl+V…」是断在两个术语之间，
# 不是把一个词切开）。
# 2026-09-24 扩充：口播里正常出现、且**两个完整英文词**被排在相邻两行的用例
# （「PR 吧 / Public / Relationship」）。补语料的英文词，避免把「两个完整词换行」
# 误报成「把一个词切开」。2026-09-30 再加 DeepSeek / Harness / Cloudflare / Worker。
KNOWN_TERMS = ('Ctrl+C', 'Ctrl+V', 'Computer Use', 'AccessToken', 'ChatGPT', 'GoodNotes',
               'Developer', 'Codex', 'Skill', 'FB', 'WA', 'AI', 'MD', 'PDF', 'OK', 'API',
               'CPA', 'APP', 'Colab',
               'Public', 'Relationship', 'Branding', 'Community', 'YouTube', 'Google',
               'Brand', 'Marketing', 'PublicRelations',
               'DeepSeek', 'Harness', 'Cloudflare', 'Worker', 'DeepSeekHarness')
split_word = []
for i in range(len(srt) - 1):
    a, b = srt[i].get('lines', [srt[i]['t']])[-1], srt[i + 1].get('lines', [srt[i + 1]['t']])[0]
    if not (a and b and a[-1] in LATIN and b[0] in LATIN):
        continue
    if any(a.endswith(t) for t in KNOWN_TERMS) and any(b.startswith(t) for t in KNOWN_TERMS):
        continue
    split_word.append((i + 1, a, b))
# 条内跨行是否把拉丁词切开
for i, l in enumerate(srt, 1):
    ls = l.get('lines', [])
    for k in range(len(ls) - 1):
        a, b = ls[k], ls[k + 1]
        if a and b and a[-1] in LATIN and b[0] in LATIN:
            if any(a.endswith(t) for t in KNOWN_TERMS) and any(b.startswith(t) for t in KNOWN_TERMS):
                continue
            split_word.append((i, a, b))
# 时间重叠
overlap = [(i + 1, srt[i]['e'] - srt[i + 1]['s']) for i in range(len(srt) - 1)
           if srt[i]['e'] > srt[i + 1]['s'] + 0.001]
print(f'行首虚词 {len(bad_head)}   ≤2字孤行 {len(short)}   超长(>{A.max+1}) {len(over)}   '
      f'切词 {len(split_word)}   时间重叠 {len(overlap)}')
for i, l in bad_head[:8]:
    print(f'  虚词开头 #{i:3d} 「{l[:22]}」')
for i, l in short[:8]:
    print(f'  孤行    #{i:3d} 「{l}」')
for i, l in over[:8]:
    print(f'  超长    #{i:3d} ({len(l)}) 「{l}」')
for i, a, b in split_word[:8]:
    print(f'  切词    #{i:3d} 「…{a[-6:]}」+「{b[:6]}…」')
for i, d in overlap[:6]:
    print(f'  重叠    #{i:3d} {d:.2f}s')

# ---------- 文本 ----------
print('\n===== 文本（与成片转写比对）=====')
out_all = ''.join(PUNCT.sub('', w) for _, _, w in words)
mis = []
for i, l in enumerate(srt, 1):
    t = l['t']
    if len(t) < 4:
        continue
    sm = difflib.SequenceMatcher(None, t, out_all, autojunk=False)
    blk = sm.find_longest_match(0, len(t), 0, len(out_all))
    if blk.size / len(t) < 0.6:
        mis.append((i, t, blk.size / len(t)))
print(f'与成片转写差异大的行 {len(mis)} 条（可能是同音字/断句差异，需人工看）')
for i, t, r in mis[:12]:
    print(f'  #{i:3d} 匹配 {r:.2f} 「{t[:24]}」')
