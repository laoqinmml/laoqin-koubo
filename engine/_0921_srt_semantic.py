#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""字幕生成（严格遵循《断行prompt.md》，2026-09-21 重写）

输入：成片自身转写的逐词稿（文本与时间同源 → 天然对齐）
规范：C:\\Users\\NBAMA\\.codex\\skills\\AI剪口播\\用户习惯\\断行prompt.md
  核心：语义优先（不是字符切分）；每行 ≤16 字；能单行就不拆
  断点优先级：① 句子/从句自然边界 ② 连词前（但是/所以/因为/然后/而且）
              ③ 话题转折处（其实/另外）④ 动词前（主语留上行）
  绝不拆分：动宾搭配、偏正短语、介词短语、数量词+名词、专有名词、"的"字结构（不在"的"前断）
  形态：两行不等时下行更长（梯形）；避免上行只有两三字
  冲突：超 16 字时换断点或加一行，绝不删词
  标点：删所有中英标点（保留 GPT-4 这类连字符）；中英/中数之间不加空格；英文词间保留空格

用法: python _0921_srt_semantic.py --out-words <成片words.tsv> --output <stem>.srt \
        [--max 16] [--shift 0.0]
"""
import argparse, io, re, sys

import jieba

sys.stdout.reconfigure(encoding='utf-8')
PUNCT = re.compile(r'[，。！？、,.!?：:；;“”"\'（）()\[\]【】…—]+')
FILLER = set('呃嗯哦唔诶唉哟')
SOFT = set('啊呢嘛呀')
# 连词（断点优先级 2）与话题转折（优先级 3）
CONJ = ('但是', '所以', '因为', '然后', '而且', '不过', '如果', '或者', '就是', '只是')
TOPIC = ('其实', '另外', '总之', '另外一点', '除此之外')
# 句末/从句边界（优先级 1）：这些字之后可断
SENT_TAIL = set('吧吗呢啊呀哦嘛')
VERB_HINT = set('是 有 要 能 会 把 让 给 做 说 想 去 来 到 用 看 找 挖 拉 写 打通 投 装 决定 输出 分析 筛选'.split())
# 绝不作为行首
BAD_HEAD = set('的是了个着呢吗嘛啊吧与和或而就都也还很太不没在把被给让对从向以为所')
# 绝不拆开的"的"字结构：不在"的"之前断
NO_BREAK_BEFORE = set('的地得')
# 不在这些字的**后面**断行（介词/结构助词要与它的宾语同处一行：把|它、在|跑广告）
NO_BREAK_AFTER = set('把被给让使将对从向为和与跟比按据用以为于在的地得')
# 这些字作行首是**正确的**（介宾结构），不要按「行首虚词」退回上一行
PREP_NO_PUSH = set('把被给让使将对从向为和与跟比按据用以为于在')
# 常见双字动词/动宾短语：不允许在这些词之前断（会把动宾切开）
PROTECT_HEAD = ('做成', '打开', '读取', '输出', '拉取', '绑定', '筛选', '对接', '联系',
                '负责', '注册', '部署', '隐藏', '解决', '安装', '兼容', '翻译', '发送',
                '复制', '粘贴', '决定', '分析', '优化', '汇报', '审核', '想象', '挖掘',
                '作为', '变成', '提高', '降低', '开始', '结束', '完成', '提供', '拿到',
                '找到', '看到', '听到', '说到', '做到', '用到', '用来', '拿去', '拿走')
# 断在这些字之后会显得"半句"（虚词收尾）
WEAK_TAIL = set('了着过把被给让对从向以为所和与或而就都也还')
# 可以安全收尾的虚词（语气词/句末助词）
OK_TAIL = set('吧吗呢啊呀哦嘛的')
# 2026-11-17：这些字符开头的下一行属于「接着上一行的名词/数量/后缀」，
# 不该单独成行（实测「然后做到销售额 / 120万人民币」「…产品是汽配 / 类的有复购」）。
# 只要并起来不超上限就并回上一行。
CONT_HEAD = set('0123456789一二三四五六七八九十百千万亿%％'
                '类们儿化性者型式法量期圈案位种套张条份批年月日块刀个元美欧')


def load(path):
    rows = []
    for k, raw in enumerate(io.open(path, encoding='utf-8-sig')):
        c = raw.rstrip('\n').split('\t')
        if len(c) < 4 or (k == 0 and c[0] == 'start'):
            continue
        try:
            rows.append([float(c[0]), float(c[1]), c[2], c[3]])
        except ValueError:
            pass
    return rows


FIXES = [
    ('ctrlc', 'Ctrl+C'), ('ctrlv', 'Ctrl+V'),
    ('accesstoken', 'AccessToken'), ('developer', 'Developer'),
    ('codex', 'Codex'), ('chatgpt', 'ChatGPT'), ('goodnotes', 'GoodNotes'),
    ('computeruse', 'Computer Use'), ('fb', 'FB'), ('wa', 'WA'), ('ai', 'AI'),
    ('md', 'MD'), ('pdf', 'PDF'), ('app', 'APP'), ('cpa', 'CPA'),
    ('ok', 'OK'), ('api', 'API'),
]


def polish(t):
    """术语/大小写统一。

    2026-10-10 修正：旧版是**子串替换**（`t.replace(a, b)`），实测把
    `token` 改成 `tOKen`（命中 'ok'→'OK'）、`detail` 里也可能被 'ai'→'AI' 改坏。
    现在只在**整词匹配**时替换（FIXES 里本来就是整词口径：accesstoken / computeruse / fb / ok …）。
    """
    low = t.lower().strip()
    for a, b in FIXES:
        if low == a:
            return b
    return t


def is_cjk(ch):
    return '\u4e00' <= ch <= '\u9fff'


def join_text(parts):
    """按规范拼接：**中英/中数之间不加空格**；仅「英文单词之间」保留空格。"""
    out = ''
    for p in parts:
        if not out:
            out = p
            continue
        a, b = out[-1], p[0]
        # 仅当两侧都是拉丁字母/数字，且左侧不是句末时，才补一个空格
        need_space = a.isascii() and b.isascii() and a.isalnum() and b.isalnum()
        out += (' ' if need_space else '') + p
    return out


def ts(x):
    ms = round(x * 1000)
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f'{h:02d}:{m:02d}:{s:02d},{ms:03d}'


def break_score(text, i):
    """返回在 text 的第 i 个字之前断行的分数（越大越好）；None = 禁止。"""
    if i <= 0 or i >= len(text):
        return None
    left, right = text[i - 1], text[i]
    if right in BAD_HEAD:
        return None
    if right in NO_BREAK_BEFORE:            # 不在"的/地/得"前断
        return None
    for c in PROTECT_HEAD:                  # 不把动宾/短语切开
        if text.startswith(c, i):
            return None
    s = 0.0
    # ① 句子/从句自然边界
    if left in SENT_TAIL:
        s += 50
    # ② 连词前
    for c in CONJ:
        if text.startswith(c, i):
            s += 40
            break
    # ③ 话题转折处
    for c in TOPIC:
        if text.startswith(c, i):
            s += 45
            break
    # ④ 动词前（主语留上行）
    if right in VERB_HINT:
        s += 20
    # 左字是"了/着/过"以外的弱收尾 → 减分（避免"投放的技巧都已经 / 做成"）
    if left in WEAK_TAIL and left not in OK_TAIL:
        s -= 25
    # 形态偏好：两行不等时下行更长（梯形）→ 让上行略短
    if i < len(text) / 2:
        s += 6
    return s


def split_tokens(toks, maxlen, joiner, break_at=()):
    """按 token 边界做语义断行：拉丁词/英文缩写整体不可切，每行 ≤maxlen 字。

    2026-09-22 修正：旧版在「当前词放不下」时还要求 can_break 才肯收行，
    导致出现 14 字的超长行（本批实测 3 条各 1 行）。现在只要当前行非空且放不下
    就先收行；can_break 只用于「没超上限时是否因停顿提前断」。

    2026-09-22 二次修正：断点落在**介词/结构助词之后**时（实测「有没有扎根把 /
    它挖出来」「尤其是在 / 跑广告的」），把当前行最后一个 token 挪到下一行，
    让「把/在/给…」与其宾语同处一行（《断行prompt.md》「介词短语不拆」）。

    2026-10-09 三次补充：`break_at` = **强制断行时刻**（输出时间轴，秒）。
    用于「金句提前」的接缝 —— 音轨把金句搬到片头后，金句尾与正文头之间没有停顿
    （实测 gap≈0.12s < 0.55 阈值），断行器会把两句话粘成一行
    （例：「…沟通效率是非常低的做外贸啊」）。传 `--break-at <接缝秒>` 即在接缝处
    强制换行，金句与正文各自成行。
    """
    lines, cur, curlen = [], [], 0
    todo = sorted(break_at)
    n_toks = len(toks)
    for idx, t in enumerate(toks):
        force = bool(todo) and t['s'] >= todo[0] - 1e-6
        if force:
            todo.pop(0)
        if cur and force:
            lines.append(cur)
            cur, curlen = [], 0
        L = len(t['text'])
        if cur:
            head_txt = t['text']
            can_break = (head_txt[0] not in BAD_HEAD
                         and not any(head_txt.startswith(c) for c in PROTECT_HEAD))
            over = curlen + L > maxlen
            # 2026-11-06 用户口径：宁可让字幕和声音有一点时间差，也要保证每行是
            # 完整句子/短语。断点落在**停顿的局部最大处**（比后一个停顿更明显）才断，
            # 这样不会在「产品|图册」这种词中间的弱停顿上切开，而是等到一句话说完。
            nxt_gap = toks[idx + 1]['gap'] if idx + 1 < n_toks else 0.0
            pause_break = (t['gap'] >= 0.40 and curlen >= 4 and nxt_gap < t['gap'])
            # 拉丁词/数字相邻时不要在中间断（B to B、WorkersD1Pages 这类）。
            # 注意：中文也算 isalnum，所以必须限定 ASCII，否则中文句子永远不会断行。
            if over and cur:
                _tail, _head = cur[-1]['text'], t['text']
                if (_tail and _head and _tail[-1].isascii() and _head[0].isascii()
                        and _tail[-1].isalnum() and _head[0].isalnum()):
                    over = False
            if over or (can_break and pause_break):
                broke = False
                if over and len(cur) >= 3:
                    # 2026-11-06：放不下时不要「就地断」，回看最近几个词边界，
                    # 挑停顿最大（更接近一句话说完）的位置断，避免把
                    # 「一本产品|图册」「成本只有一个|域名的费用」这类短语切成两半。
                    lo = max(1, len(cur) - 4)
                    best_k, best_gap = None, -1.0
                    for k in range(lo, len(cur)):
                        if len(''.join(x['text'] for x in cur[:k])) < 4:
                            continue
                        if cur[k]['gap'] > best_gap + 1e-9:
                            best_k, best_gap = k, cur[k]['gap']
                    if best_k and best_gap >= 0.30:
                        moved_toks = cur[best_k:]
                        lines.append(cur[:best_k])
                        cur = list(moved_toks)
                        curlen = sum(len(x['text']) for x in cur)
                        broke = True
                if not broke and over and len(cur) >= 3:
                    # 2026-11-06：放不下时不要「就地断」，回看最近几个词边界，
                    # 挑停顿最大（更接近一句话说完）的位置断，避免把
                    # 「一本产品|图册」「成本只有一个|域名的费用」这类短语切成两半。
                    lo = max(1, len(cur) - 4)
                    best_k, best_gap = None, -1.0
                    for k in range(lo, len(cur)):
                        if len(''.join(x['text'] for x in cur[:k])) < 4:
                            continue
                        if cur[k]['gap'] > best_gap + 1e-9:
                            best_k, best_gap = k, cur[k]['gap']
                    if best_k and best_gap >= 0.30:
                        moved_toks = cur[best_k:]
                        lines.append(cur[:best_k])
                        cur = list(moved_toks)
                        curlen = sum(len(x['text']) for x in cur)
                        broke = True
                if not broke:
                    if (len(cur) > 1 and cur[-1]['text']
                            and cur[-1]['text'][-1] in NO_BREAK_AFTER):
                        moved = cur.pop()
                        lines.append(cur)
                        cur = [moved]
                        curlen = len(moved['text'])
                    else:
                        lines.append(cur)
                        cur, curlen = [], 0
                if cur and curlen + L > maxlen:
                    # 回看断完仍然放不下 → 硬断，保证不超字数
                    lines.append(cur)
                    cur, curlen = [], 0
        cur.append(t)
        curlen += L
    if cur:
        lines.append(cur)
    return lines


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out-words', required=True)
    ap.add_argument('--output', required=True)
    ap.add_argument('--max', type=int, default=16)
    ap.add_argument('--shift', type=float, default=0.0)
    ap.add_argument('--pause', type=float, default=0.55, help='句子/从句边界的最小停顿')
    ap.add_argument('--break-at', default='',
                    help='强制断行时刻（输出时间轴秒，逗号分隔）：金句提前的接缝处必须换行，'
                         '否则金句尾会与正文头粘成一行')
    A = ap.parse_args()
    A.break_at = [float(x) for x in str(A.break_at).replace('，', ',').split(',') if x.strip()]

    rows = load(A.out_words)
    # 去语气词 + 修正 + 成 token
    # 2026-09-22 修正：只去**纯语气词/填充音**（呃/嗯/哦/唔/诶/唉/哟）。
    # 「啊/呢/嘛/呀」是正常虚词（「感兴趣的朋友啊」「怎么说呢这个Skill」），
    # 删掉会变成病句或漏字 —— 本批实测把它们删了 6 处。字幕不删这两类。
    toks, prev_end = [], None
    for i, (s, e, pr, w) in enumerate(rows):
        w2 = PUNCT.sub('', w)
        if not w2 or w2 in FILLER:
            continue
        gap = (s - prev_end) if prev_end is not None else 0.0
        toks.append({'text': polish(w2), 's': s, 'e': e, 'gap': gap})
        prev_end = e

    # 丢掉**真正孤立**的单字填充音（成片 ASR 有时把它们切成独立 token）
    def _isolated(t):
        if len(t['text']) != 1 or t['text'] not in SOFT:
            return False
        return t['gap'] >= 0.3

    toks = [t for i, t in enumerate(toks)
            if not (_isolated(t) and (i + 1 >= len(toks)
                                      or toks[i + 1]['gap'] >= 0.3))]

    # 相邻拉丁 token 合并（避免 access/token、Code/x 这类被切开或拆散）
    # 2026-09-24：合并后**不得超过行宽**。实测「PR 吧 public relationship」被并成
    # `PublicRelationship`（18 字）——一个既放不进一行、又没有词边界可切的死结。
    # 限制在上限内合并，`public` / `relationship` 就能各自成行（切词 0）。
    # ★ 2026-10-10 修正：旧版 `merged[-1]['text'] += w` **把空格也吃掉了** →
    #   字幕出现 `BusinessManagerSuite`、`MadeinChina`、`Developer的accesstoken`
    #   （1009 的 `PRpublicuh` 也是同一处）。现在**带空格合并**：既保持"整个拉丁短语
    #   当成一个不可切的 token"（不会被断行拆开），又保留正常的词间空格。
    merged = []
    for t in toks:
        w = t['text']
        is_lat = bool(w) and all(c.isascii() and (c.isalnum() or c in '+./-') for c in w)
        pw = merged[-1]['text'] if merged else ''
        prev_lat = bool(pw) and all(c.isascii() and (c.isalnum() or c in '+./- ') for c in pw)
        if (merged and is_lat and prev_lat and t['s'] - merged[-1]['e'] < 0.5
                and len(merged[-1]['text']) + len(w) <= A.max):
            merged[-1]['text'] += ' ' + w
            merged[-1]['e'] = t['e']
        else:
            merged.append(dict(t))
    toks = merged

    # ★ 2026-09-22 本轮修复：把 ASR 的**单字 token** 先合并成 **jieba 词**，再断行。
    # 火山 Seed ASR 在本机产出的是**逐字** token（谷/歌/广/告…），旧版直接在单字上
    # 切行，会把「数据」「一个月」「一下」「拿出」「怎么」「一天」从中间切开
    # —— 实测切出「刚有数 / 据」「投一个 / 月」「检查一 / 下」。这违反
    # 《断行prompt.md》「同一行内不拆动宾/偏正/数量词+名词」。合并成词之后
    # split_tokens 只在词边界断，机制上不可能再切词。
    if toks:
        # 逐**字**摊平（保留每字的来源 token 时间），再按 jieba 的词长切回来。
        # 不能按 token 下标去数：polish() 会给拉丁词加空格，个别 token 的
        # len(text) 与字符数不一致，按 token 数对齐会整体错位并退化成「不合并」。
        _flat = []
        _prev_lat = False
        for t in toks:
            # 2026-10-10 修正：旧版直接逐字摊平，**相邻两个拉丁词之间的空格会丢**，
            # jieba 把 "Business" "Manager" "Suite" 当成一个词 → 字幕出现
            # `BusinessManagerSuite`、`MadeinChina`、`Developer的accesstoken` 这种粘连。
            # 这里在两个拉丁 token 之间补一个空格字（时间沿用前一个 token 的末字），
            # 保证 jieba 切回来的词里带空格、join_text 也就能正常处理。
            first = (t['text'] or ' ')[0]
            if _prev_lat and (first.isascii() and first.isalnum()):
                _flat.append((' ', t['s'], t['s'], 0.0))
            for k, ch in enumerate(t['text']):
                _flat.append((ch, t['s'], t['e'], t['gap'] if k == 0 else 0.0))
            last = (t['text'] or ' ')[-1]
            _prev_lat = last.isascii() and last.isalnum()
        _out, _i = [], 0
        for _w in jieba.cut(''.join(c for c, _s, _e, _g in _flat)):
            if not _w:
                continue
            _n = len(_w)
            _grp = _flat[_i:_i + _n]
            if not _grp:
                break
            _out.append({'text': _w, 's': _grp[0][1], 'e': _grp[-1][2], 'gap': _grp[0][3]})
            _i += _n
        if _i < len(_flat):
            _out.append({'text': ''.join(c for c, _s, _e, _g in _flat[_i:]),
                         's': _flat[_i][1], 'e': _flat[-1][2], 'gap': _flat[_i][3]})
        toks = _out
    # 先按「句子/从句边界」切成语义块（停顿 ≥pause 或语气词结尾）
    # 2026-10-09：外加 `--break-at` 的**强制块边界**（金句提前的接缝）
    todo = sorted(A.break_at)
    blocks, cur = [], []
    for t in toks:
        force = bool(todo) and t['s'] >= todo[0] - 1e-6
        if force:
            todo.pop(0)
        if cur and (force or t['gap'] >= A.pause
                    or (cur[-1]['text'] and cur[-1]['text'][-1] in SENT_TAIL)):
            blocks.append(cur)
            cur = []
        cur.append(t)
    if cur:
        blocks.append(cur)

    # 每个语义块内做「token 级」语义断行（不切拉丁词）。
    # 预算比上限小 2 字：给后面的「孤行并入 / 虚词回退」留出空间，保证最终仍 ≤maxlen。
    budget = max(6, A.max - 2)
    out = []
    for blk in blocks:
        rows_of = split_tokens(blk, budget, join_text, A.break_at)
        # 孤行（≤2 字）并入上一行：**不得破坏 maxlen 硬上限**
        merged_rows = []
        for r in rows_of:
            if merged_rows:
                prev = merged_rows[-1]
                pl = len(join_text([x['text'] for x in prev]))
                cl = len(join_text([x['text'] for x in r]))
                if cl <= 2 and pl + cl <= A.max:
                    prev.extend(r)
                    continue
            merged_rows.append(r)
        # 行首虚词退回上一行（同样不破坏上限）
        for i in range(1, len(merged_rows)):
            t_cur = merged_rows[i][0]['text']
            t_pre = join_text([x['text'] for x in merged_rows[i - 1]])
            # 2026-09-22：介词（把/被/给/让/对/从/向…）**不退**回上一行 ——
            # 退回去就成了「…有没有扎根把 / 它挖出来」，把介宾结构从中间切开。
            # 介词留在行首才是对的。
            if (t_cur and t_cur[0] in BAD_HEAD and t_cur[0] not in PREP_NO_PUSH
                    and len(merged_rows[i]) > 1
                    and len(t_pre) + len(t_cur) <= A.max):
                merged_rows[i - 1].append(merged_rows[i].pop(0))
        # 相邻两行都偏窄且能合并到 ≤maxlen → 合并（避免预算收窄造成碎行）
        compact = []
        for r in merged_rows:
            if compact and r:
                pl = len(join_text([x['text'] for x in compact[-1]]))
                cl = len(join_text([x['text'] for x in r]))
                if pl + cl <= A.max and (pl < A.max - 3 or cl < A.max - 3):
                    compact[-1].extend(r)
                    continue
            compact.append(r)
        merged_rows = compact
        # 2026-11-17：数字 / 量词 / 后缀开头的下一行并回上一行（不超上限时）。
        # 用户 2026-11-06 口径「不要把短语拆成两行」，这条专治「销售额 / 120万」这类
        # 名词与其数量被停顿切成两行的情况。
        if len(merged_rows) > 1:
            _rows2 = []
            for r in merged_rows:
                if _rows2 and r:
                    _t2 = join_text([x['text'] for x in r])
                    _p2 = join_text([x['text'] for x in _rows2[-1]])
                    if _t2 and _t2[0] in CONT_HEAD and len(_p2) + len(_t2) <= A.max:
                        _rows2[-1].extend(r)
                        continue
                _rows2.append(r)
            merged_rows = _rows2
        # 仍剩的极短行（≤2 字）：优先并入相邻行，否则丢弃纯语气词行
        # 2026-09-23：这里原先是 `<= A.max + 2`（允许溢出 2 字），实测把 13 字预算
        # 顶到 14~15 字，直接踩 precheck 的竖屏「字幕每行 ≤13 字」硬门（0923 批 3 行）。
        # 并入不得越过上限：宁可多留一个 ≤2 字孤行（config 允许 ≤3），也不许超长。
        final_rows = []
        for r in merged_rows:
            txt = join_text([x['text'] for x in r])
            if len(txt) <= 2:
                if final_rows and len(join_text([x['text'] for x in final_rows[-1]])) + len(txt) <= A.max:
                    final_rows[-1].extend(r)
                    continue
                if txt and all(ch in SOFT or ch == 'OK' for ch in txt):
                    continue                      # 纯语气词/应答词，直接丢弃
                if not final_rows:
                    final_rows.append(r)
                    continue
                final_rows[-1].extend(r)           # 否则并入上一行
                continue
            final_rows.append(r)
        merged_rows = final_rows
        # 时间：按行内 token 的真实起止（不用比例，避免累积误差）
        for r in merged_rows:
            if not r:
                continue
            text = join_text([x['text'] for x in r])
            s0, e0 = r[0]['s'], r[-1]['e']
            cap = max(1.2, min(3.8, 0.42 * len(text) + 0.7))
            if e0 - s0 > cap:
                e0 = s0 + cap
            out.append({'s': max(0.0, s0 + A.shift),
                        'e': max(0.4, max(e0 + A.shift, s0 + A.shift + 0.4)), 't': text})
    # 2026-11-17：跨语义块再并一次 —— 停顿把「销售额 / 120万」「问了 / 这个问题」
    # 切成两句时，把「数字 / 量词 / 后缀」开头的下一行并回来（不超上限才并）。
    _o2 = []
    for x in out:
        if (_o2 and x['t'] and x['t'][0] in CONT_HEAD
                and len(_o2[-1]['t']) + len(x['t']) <= A.max):
            _o2[-1]['t'] += x['t']
            _o2[-1]['e'] = x['e']
            continue
        _o2.append(x)
    out = _o2
    # 2026-11-17：**行尾悬空**修一遍 —— 行末停在「是 / 也 / 就 / 又 / 给 / 从 / 因为 / 就是」
    # 这类字上，说明这句话没说完，只是让停顿切在了半截。把行尾这一截挪到下一行开头
    # （时间按字数比例挪），宁可早出现一点，也不让屏幕上出现半句话。
    CLIFF_CHARS = set('是在与而但就也都又再还把被给对从向为以和')
    CLIFF_WORDS = ('因为', '所以', '但是', '然后', '而且', '如果', '只是', '就是', '可以', '觉得',
                   '他们', '我们', '这个', '那个')

    def _cliff(t):
        return bool(t) and (t[-1] in CLIFF_CHARS or t.endswith(CLIFF_WORDS))

    for i in range(len(out) - 1):
        guard = 0
        while guard < 4 and _cliff(out[i]['t']) and len(out[i]['t']) > 6:
            t_i = out[i]['t']
            # 只在**词边界**挪（2026-11-17：纯字符回退会把「然后」拆成「然/后」、
            # 「复购」拆成「复/购」，必须用 jieba 词边界锁住）
            _b = set()
            _acc = 0
            for _w in jieba.cut(t_i):
                _acc += len(_w)
                _b.add(_acc)
            k = None
            for cand in range(len(t_i) - 1, 3, -1):
                if cand not in _b:
                    continue
                if break_score(t_i, cand) is None:
                    continue
                if len(t_i[:cand]) < 4:
                    break
                k = cand
                break
            if k is None:
                break
            moved = t_i[k:]
            if len(moved) + len(out[i + 1]['t']) > A.max:
                break
            dur = out[i]['e'] - out[i]['s']
            cut = out[i]['s'] + dur * (k / max(1, len(t_i)))
            out[i]['t'] = t_i[:k]
            out[i]['e'] = max(out[i]['s'] + 0.3, cut)
            out[i + 1]['t'] = moved + out[i + 1]['t']
            out[i + 1]['s'] = min(out[i + 1]['s'], out[i]['e'])
            guard += 1
    # 2026-11-17：≤3 字的碎行（因为 / 所以 / 但是 / OK / 另外…）并进**下一行**，
    # 它们本来就跟后一句是同一口气；并起来会略早出现，按用户 2026-11-06 口径
    # 「宁可字幕与声音有轻微时间差，也不要碎行」可以接受。
    _o3 = []
    for x in out:
        if (_o3 and len(_o3[-1]['t']) <= 3 and len(_o3[-1]['t']) + len(x['t']) <= A.max):
            _o3[-1]['t'] += x['t']
            _o3[-1]['e'] = x['e']
            continue
        _o3.append(x)
    if (len(_o3) > 1 and len(_o3[-1]['t']) <= 3
            and len(_o3[-2]['t']) + len(_o3[-1]['t']) <= A.max):
        _o3[-2]['t'] += _o3[-1]['t']
        _o3[-2]['e'] = _o3[-1]['e']
        _o3.pop()
    out = _o3
    for i in range(1, len(out)):
        if out[i]['s'] < out[i - 1]['e']:
            out[i]['s'] = out[i - 1]['e']
        if out[i]['s'] >= out[i]['e']:
            out[i]['e'] = out[i]['s'] + 0.6

    with io.open(A.output, 'w', encoding='utf-8', newline='\n') as fh:
        for i, x in enumerate(out, 1):
            fh.write(f'{i}\n{ts(x["s"])} --> {ts(x["e"])}\n{x["t"]}\n\n')

    over = [x for x in out if len(x['t']) > A.max]
    bh = [x for x in out if x['t'] and x['t'][0] in BAD_HEAD]
    sh = [x for x in out if len(x['t']) <= 2]
    print(f'字幕 {len(out)} 行  超{A.max}字 {len(over)}  虚词开头 {len(bh)}  ≤2字 {len(sh)}')
    print(f'覆盖 {out[0]["s"]:.2f}s → {out[-1]["e"]:.2f}s（成片 {rows[-1][1]:.2f}s）')
    for x in over[:5]:
        print(f'   超长 {len(x["t"])} 「{x["t"]}」')
    for x in bh[:5]:
        print(f'   虚词开头 「{x["t"]}」')
    for x in sh[:5]:
        print(f'   孤行 「{x["t"]}」')


if __name__ == '__main__':
    main()
