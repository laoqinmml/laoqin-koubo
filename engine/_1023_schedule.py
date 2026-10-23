# -*- coding: utf-8 -*-
"""1023 排期表（8 选题 × 4 账号 = 112 个平台任务）。

规则（2026-10-13 三条）：窗口 06:00–24:00；同账号同平台 ≥60 分钟；
同平台同选题 = 大号 → 小号1 → 小号2 → 企业号。抖音定时需 ≥2 小时。

结构：T1 立即发布（当场发），T2~T8 一天一个选题（06:00 起），
每个选题内四账号偏移 +0/+15/+30/+45，跨平台偏移 抖音 0 / 小红书 +11 / 视频号 +23。
"""
import datetime
import io
import json
import sys
sys.stdout.reconfigure(encoding='utf-8')

ORDER = ['大号', '小号1', '小号2', '企业号']
TOPICS = ['T%d' % i for i in range(1, 9)]
IMMEDIATE = {'T1'}   # 2026-10-23：最近一个选题当场发（不写 scheduledTime）
OFF = {'抖音': 0, '小红书': 11, '视频号': 23}
SCHED_PLATS = ('抖音', '小红书', '视频号')
PLATS = {
    '大号': ['抖音', '小红书', '视频号', '哔哩哔哩', '快手'],
    '小号1': ['抖音', '小红书', '视频号', 'Youtube'],
    '小号2': ['抖音', '小红书', '视频号'],
    '企业号': ['抖音', '小红书'],
}
ACCT_OFF = {'大号': 0, '小号1': 15, '小号2': 30, '企业号': 45}

_now = datetime.datetime.now()
# 2026-10-23 用户：「排期发布，最近的一个立即发布」→ T1 当场发（DSH_IMMEDIATE），
# 这里的 slot 只是占位，引擎会走立即发布分支。
BASE_T1 = (_now + datetime.timedelta(minutes=10)).replace(second=0, microsecond=0)
DAY0 = (_now + datetime.timedelta(days=1)).date()

TOPIC_START = {'T1': BASE_T1}
for ti, tp in enumerate(TOPICS[1:], start=1):
    TOPIC_START[tp] = datetime.datetime.combine(DAY0 + datetime.timedelta(days=ti - 1),
                                                datetime.time(6, 0))


def base_of(tp, a):
    return TOPIC_START[tp] + datetime.timedelta(minutes=ACCT_OFF[a])


slots = []
for a in ORDER:
    for tp in TOPICS:
        slots.append(base_of(tp, a).strftime('%Y-%m-%d %H:%M'))
json.dump(slots, io.open(r'E:\DSH\自动剪辑DS\_1023_slots.json', 'w',
                         encoding='utf-8', newline='\n'), ensure_ascii=False, indent=1)

rows = []
for tp in TOPICS:
    for a in ORDER:
        for p in PLATS[a]:
            rows.append((tp, a, p,
                         base_of(tp, a) + datetime.timedelta(minutes=OFF[p])
                         if p in SCHED_PLATS else None))

bad = []
for tp, a, p, tt in rows:
    if tt is None or tp in IMMEDIATE:
        continue
    if not (datetime.time(6, 0) <= tt.time() <= datetime.time(23, 59)):
        bad.append('超窗口 %s %s %s %s' % (tp, a, p, tt.strftime('%m-%d %H:%M')))
for a in ORDER:
    for p in SCHED_PLATS:
        ts = sorted(tt for (tp, aa, pp, tt) in rows if aa == a and pp == p and tt)
        for x, y in zip(ts, ts[1:]):
            if (y - x).total_seconds() < 3600:
                bad.append('同账号同平台 <60 分 %s %s' % (a, p))
for tp in TOPICS:
    for p in SCHED_PLATS:
        grp = sorted([(ORDER.index(a), tt) for (t2, a, pp, tt) in rows
                      if t2 == tp and pp == p and tt])
        for (i1, t1), (i2, t2) in zip(grp, grp[1:]):
            if t2 <= t1:
                bad.append('优先级乱序 %s %s: %s → %s' % (tp, p, ORDER[i1], ORDER[i2]))
for tp, a, p, tt in rows:
    if tp in IMMEDIATE:
        continue
    if p == '抖音' and tt and (tt - _now).total_seconds() < 7200:
        bad.append('抖音不足 2 小时 %s %s' % (tp, a))

print('现在', _now.strftime('%m-%d %H:%M'), '| 任务', len(rows),
      '（提交即发', sum(1 for r in rows if r[3] is None), '个）')
print()
print('%-4s %-6s %-13s %-13s %-13s %s' % ('选题', '账号', '抖音', '小红书', '视频号', '其他'))
for tp in TOPICS:
    for a in ORDER:
        r = {p: tt for (t2, aa, p, tt) in rows if t2 == tp and aa == a}
        oth = [p for p in PLATS[a] if p not in SCHED_PLATS]
        if tp in IMMEDIATE:
            print('%-4s %-6s 立即发布（抖音/快手/B站不带定时；小红书/视频号取最近时点）' % (tp, a))
            continue
        print('%-4s %-6s %-13s %-13s %-13s %s' % (
            tp, a,
            r['抖音'].strftime('%m-%d %H:%M') if r.get('抖音') else '-',
            r['小红书'].strftime('%m-%d %H:%M') if r.get('小红书') else '-',
            r['视频号'].strftime('%m-%d %H:%M') if r.get('视频号') else '-',
            ','.join(oth) or '-'))
    print()
if bad:
    print('!! 不合规', len(bad))
    for b in bad[:12]:
        print('   ', b)
else:
    print('✓ 四条规则全部满足（窗口 / 同账号同平台 ≥60 分 / 优先级 / 抖音 ≥2h）')
