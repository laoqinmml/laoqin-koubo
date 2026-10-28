# -*- coding: utf-8 -*-
"""1027 排期（3 选题 × 账号 = 11 条 / 34 个平台任务）。

口径（2026-10-28 用户：开始排期发布；2026-10-24 用户定的一账号一天 3~4 条、发在观看高峰）：
- 今天（10-28）三个选题各占一个高峰：T1 13:00（午休）、T2 19:00（晚饭后）、T3 21:30（睡前）
- 同一选题内四账号错开 +0/+15/+30/+45（大号 → 小号1 → 小号2 → 企业号，满足同平台优先级）
- 跨平台错开 抖音 0 / 小红书 +11 / 视频号 +23；抖音要求定时 ≥2 小时（13:00 离现在 >3h，安全）
- 同一账号同一平台间隔 6 小时 / 2.5 小时，远大于 60 分钟
"""
import datetime
import io
import json
import sys
sys.stdout.reconfigure(encoding='utf-8')

ORDER = ['大号', '小号1', '小号2', '企业号']
TOPICS = ['T%d' % i for i in range(1, 9)]
ACCT_OFF = {'大号': 0, '小号1': 15, '小号2': 30, '企业号': 45}
PLAT_OFF = {'抖音': 0, '小红书': 11, '视频号': 23}
PLATS = {
    '大号': ['抖音', '小红书', '视频号', '哔哩哔哩', '快手'],
    '小号1': ['抖音', '小红书', '视频号', 'Youtube'],
    '小号2': ['抖音', '视频号'],
    '企业号': ['抖音'],
}
BASE = {
    'T1': datetime.datetime(2026, 10, 28, 13, 0),
    'T2': datetime.datetime(2026, 10, 28, 19, 0),
    'T3': datetime.datetime(2026, 10, 28, 21, 30),
}

now = datetime.datetime.now()
slots = []
for a in ORDER:
    for tp in TOPICS:
        t = BASE.get(tp)
        slots.append((t + datetime.timedelta(minutes=ACCT_OFF[a])).strftime('%Y-%m-%d %H:%M')
                     if t else '2026-10-29 03:00')
json.dump(slots, io.open(r'E:\DSH\自动剪辑DS\_1027_slots.json', 'w',
                         encoding='utf-8', newline='\n'), ensure_ascii=False, indent=1)

rows, bad = [], []
for tp in ('T1', 'T2', 'T3'):
    for a in ORDER:
        if tp not in ('T1', 'T2', 'T3'):
            continue
        acct_has = {'T1': ['大号', '小号1', '企业号'],
                    'T2': ['大号', '小号1', '小号2', '企业号'],
                    'T3': ['大号', '小号1', '小号2', '企业号']}[tp]
        if a not in acct_has:
            continue
        for p in PLATS[a]:
            t = BASE[tp] + datetime.timedelta(minutes=ACCT_OFF[a] + PLAT_OFF.get(p, 0))
            rows.append((tp, a, p, t))
            if not (datetime.time(6, 0) <= t.time() <= datetime.time(23, 59)):
                bad.append('超窗口 %s %s %s %s' % (tp, a, p, t))
            if p == '抖音' and (t - now).total_seconds() < 7200:
                bad.append('抖音不足 2 小时 %s %s（%.0f 分）' % (tp, a, (t - now).total_seconds() / 60))
for a in ORDER:
    for p in set(x[2] for x in rows if x[1] == a):
        ts = sorted(x[3] for x in rows if x[1] == a and x[2] == p)
        for x, y in zip(ts, ts[1:]):
            if (y - x).total_seconds() < 3600:
                bad.append('同账号同平台 <60 分 %s %s %s' % (a, p, (y - x).total_seconds() / 60))
for tp in ('T1', 'T2', 'T3'):
    for p in ('抖音', '小红书', '视频号'):
        grp = sorted([(ORDER.index(x[1]), x[3]) for x in rows if x[0] == tp and x[2] == p])
        for (i1, t1), (i2, t2) in zip(grp, grp[1:]):
            if t2 <= t1:
                bad.append('优先级乱序 %s %s: %s → %s' % (tp, p, ORDER[i1], ORDER[i2]))

print('现在', now.strftime('%m-%d %H:%M'), '| 任务', len(rows))
print()
print('%-4s %-6s %-13s %-13s %-13s %s' % ('选题', '账号', '抖音', '小红书', '视频号', '其他'))
for tp in ('T1', 'T2', 'T3'):
    for a in ORDER:
        r = {p: t for (t2, aa, p, t) in rows if t2 == tp and aa == a}
        if not r:
            continue
        oth = [p for p in PLATS[a] if p not in PLAT_OFF]
        print('%-4s %-6s %-13s %-13s %-13s %s' % (
            tp, a,
            r['抖音'].strftime('%m-%d %H:%M') if r.get('抖音') else '-',
            r['小红书'].strftime('%m-%d %H:%M') if r.get('小红书') else '-',
            r['视频号'].strftime('%m-%d %H:%M') if r.get('视频号') else '-',
            ','.join(oth) or '-'))
    print()
per_acct = {}
for tp, a, p, t in rows:
    per_acct.setdefault(a, set()).add(tp)
print('每账号今天条数：', {a: len(v) for a, v in per_acct.items()})
if bad:
    print('!! 不合规', len(bad))
    for b in bad[:10]:
        print('   ', b)
else:
    print('✓ 全部满足：窗口 / 同账号同平台 ≥60 分 / 同平台优先级 / 抖音 ≥2h')
