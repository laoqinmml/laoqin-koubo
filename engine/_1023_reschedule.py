# -*- coding: utf-8 -*-
"""1023 重排：同一账号**一天发 3 条**，分散到观看高峰（用户 2026-10-24 口径）。

背景：原来是一天一条、而且每天同一分钟（06:26），用户反馈「发布时间没有错开」。
现状：T1（10-23）已发；T2（10-24 06:26）已发；**T3~T8 还没发**。

新排法（今天 10-24 起，每天 3 条）：

| 选题 | 时间 | 理由 |
| --- | --- | --- |
| T3 | 10-24 13:00 | 午休前 |
| T4 | 10-24 19:00 | 晚饭后第一波 |
| T5 | 10-24 21:30 | 睡前高峰 |
| T6 | 10-25 07:30 | 早通勤 |
| T7 | 10-25 12:00 | 午休 |
| T8 | 10-25 19:00 | 晚饭后 |

账号错开 +0/+15/+30/+45（大号→小号1→小号2→企业号，满足同平台同选题的优先级），
平台错开 抖音 0 / 小红书 +11 / 视频号 +23。
同一账号同一平台的间隔：7 小时 / 2.5 小时，远大于 60 分钟下限。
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

# 只排 T3~T8；T1/T2 已发，占位即可
BASE = {
    'T1': datetime.datetime(2026, 10, 24, 1, 0),
    'T2': datetime.datetime(2026, 10, 24, 2, 0),
    'T3': datetime.datetime(2026, 10, 24, 13, 0),
    'T4': datetime.datetime(2026, 10, 24, 19, 0),
    'T5': datetime.datetime(2026, 10, 24, 21, 30),
    'T6': datetime.datetime(2026, 10, 25, 7, 30),
    'T7': datetime.datetime(2026, 10, 25, 12, 0),
    'T8': datetime.datetime(2026, 10, 25, 19, 0),
}

slots = []
for a in ORDER:
    for tp in TOPICS:
        slots.append((BASE[tp] + datetime.timedelta(minutes=ACCT_OFF[a])).strftime('%Y-%m-%d %H:%M'))
json.dump(slots, io.open(r'E:\DSH\自动剪辑DS\_1023_slots2.json', 'w',
                         encoding='utf-8', newline='\n'), ensure_ascii=False, indent=1)

now = datetime.datetime.now()
bad = []
rows = []
for tp in TOPICS[2:]:
    for a in ORDER:
        for p in PLATS[a]:
            t = BASE[tp] + datetime.timedelta(minutes=ACCT_OFF[a]) + datetime.timedelta(minutes=PLAT_OFF.get(p, 0))
            rows.append((tp, a, p, t))
            if not (datetime.time(6, 0) <= t.time() <= datetime.time(23, 59)):
                bad.append('超窗口 %s %s %s %s' % (tp, a, p, t))
            if p == '抖音' and (t - now).total_seconds() < 7200:
                bad.append('抖音不足 2 小时 %s %s %s（离现在 %.0f 分）'
                           % (tp, a, p, (t - now).total_seconds() / 60))
for a in ORDER:
    for p in set(x[2] for x in rows if x[1] == a):
        ts = sorted(x[3] for x in rows if x[1] == a and x[2] == p)
        for x, y in zip(ts, ts[1:]):
            if (y - x).total_seconds() < 3600:
                bad.append('同账号同平台 <60 分 %s %s' % (a, p))
for tp in TOPICS[2:]:
    for p in ('抖音', '小红书', '视频号'):
        grp = sorted([(ORDER.index(x[1]), x[3]) for x in rows if x[0] == tp and x[2] == p])
        for (i1, t1), (i2, t2) in zip(grp, grp[1:]):
            if t2 <= t1:
                bad.append('优先级乱序 %s %s: %s → %s' % (tp, p, ORDER[i1], ORDER[i2]))

print('现在', now.strftime('%m-%d %H:%M'), '| 待排任务', len(rows))
print()
print('%-4s %-6s %-13s %-13s %-13s %s' % ('选题', '账号', '抖音', '小红书', '视频号', '其他'))
for tp in TOPICS[2:]:
    for a in ORDER:
        r = {p: t for (t2, aa, p, t) in rows if t2 == tp and aa == a}
        oth = [p for p in PLATS[a] if p not in PLAT_OFF]
        print('%-4s %-6s %-13s %-13s %-13s %s' % (
            tp, a,
            r['抖音'].strftime('%m-%d %H:%M') if r.get('抖音') else '-',
            r['小红书'].strftime('%m-%d %H:%M') if r.get('小红书') else '-',
            r['视频号'].strftime('%m-%d %H:%M') if r.get('视频号') else '-',
            ','.join(oth) or '-'))
    print()
print('每天条数：', {d: sum(1 for tp in TOPICS[2:] if BASE[tp].date() == d) for d in sorted(set(BASE[tp].date() for tp in TOPICS[2:]))})
if bad:
    print('!! 不合规', len(bad))
    for b in bad[:12]:
        print('   ', b)
else:
    print('✓ 全部满足：窗口 / 同账号同平台 ≥60 分 / 优先级 / 抖音 ≥2h')
