# -*- coding: utf-8 -*-
"""1022 排期表（36 条 × 平台 = 126 个任务）。

规则（2026-10-13 用户定的三条）
  ① 窗口 06:00–24:00
  ② 同一账号 + 同一平台，作品之间 ≥60 分钟
  ③ 同一平台 + 同一选题，账号先后 = 大号 → 小号1 → 小号2 → 企业号
附加：抖音「定时时长不短于2小时」，所以 T1 排到「现在 + 2h20m」向上取整到 5 分钟。

结构
  T1 今天立刻发，T2~T9 一天一个选题（06:00 起）。
  每个选题内 4 个账号固定偏移 +0/+15/+30/+45 分钟（严格对应优先级）。
  同一条作品的跨平台只错开 PLAT_OFFSET（小红书 +11、视频号 +23）。
"""
import datetime
import io
import json
import sys
sys.stdout.reconfigure(encoding='utf-8')

ORDER = ['大号', '小号1', '小号2', '企业号']
TOPICS = ['T%d' % i for i in range(1, 10)]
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
_t = _now + datetime.timedelta(hours=2, minutes=20)
BASE_T1 = (_t + datetime.timedelta(minutes=(5 - _t.minute % 5) % 5)).replace(second=0, microsecond=0)
DAY0 = (_now + datetime.timedelta(days=1)).date()

TOPIC_START = {'T1': BASE_T1}
for ti, tp in enumerate(TOPICS[1:], start=1):
    TOPIC_START[tp] = datetime.datetime.combine(
        DAY0 + datetime.timedelta(days=ti - 1), datetime.time(6, 0))


def base_of(tp, a):
    return TOPIC_START[tp] + datetime.timedelta(minutes=ACCT_OFF[a])


# engine 取法：idx = 账号序 * 9 + 选题序
slots = []
for a in ORDER:
    for tp in TOPICS:
        slots.append(base_of(tp, a).strftime('%Y-%m-%d %H:%M'))
json.dump(slots, io.open(r'E:\DSH\自动剪辑DS\_1022_slots.json', 'w',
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
    if tt is None:
        continue
    if not (datetime.time(6, 0) <= tt.time() <= datetime.time(23, 59)):
        bad.append('超窗口 %s %s %s %s' % (tp, a, p, tt.strftime('%m-%d %H:%M')))
for a in ORDER:
    for p in SCHED_PLATS:
        ts = sorted(tt for (tp, aa, pp, tt) in rows if aa == a and pp == p and tt)
        for x, y in zip(ts, ts[1:]):
            if (y - x).total_seconds() < 3600:
                bad.append('同账号同平台 <60 分 %s %s: %s → %s (%.0f 分)'
                           % (a, p, x.strftime('%m-%d %H:%M'), y.strftime('%m-%d %H:%M'),
                              (y - x).total_seconds() / 60))
for tp in TOPICS:
    for p in SCHED_PLATS:
        grp = sorted([(ORDER.index(a), tt) for (t2, a, pp, tt) in rows if t2 == tp and pp == p and tt])
        for (i1, t1), (i2, t2) in zip(grp, grp[1:]):
            if t2 <= t1:
                bad.append('优先级乱序 %s %s: %s(%s) → %s(%s)'
                           % (tp, p, ORDER[i1], t1.strftime('%H:%M'), ORDER[i2], t2.strftime('%H:%M')))
for tp, a, p, tt in rows:
    if p == '抖音' and tt and (tt - _now).total_seconds() < 7200:
        bad.append('抖音不足 2 小时 %s %s %s' % (tp, a, tt.strftime('%m-%d %H:%M')))

print('现在', _now.strftime('%m-%d %H:%M'), '| 任务', len(rows),
      '（提交即发', sum(1 for r in rows if r[3] is None), '个）')
print()
print('%-4s %-6s %-13s %-13s %-13s %s' % ('选题', '账号', '抖音', '小红书', '视频号', '其他'))
for tp in TOPICS:
    for a in ORDER:
        r = {p: tt for (t2, aa, p, tt) in rows if t2 == tp and aa == a}
        oth = [p for p in PLATS[a] if p not in SCHED_PLATS]
        print('%-4s %-6s %-13s %-13s %-13s %s' % (
            tp, a,
            r['抖音'].strftime('%m-%d %H:%M') if r.get('抖音') else '-',
            r['小红书'].strftime('%m-%d %H:%M') if r.get('小红书') else '-',
            r['视频号'].strftime('%m-%d %H:%M') if r.get('视频号') else '-',
            ','.join(oth) or '-'))
    print()
if bad:
    print('!! 不合规', len(bad))
    for b in bad[:15]:
        print('   ', b)
else:
    print('✓ 四条规则全部满足（窗口 / 同账号同平台 ≥60 分 / 同平台同选题优先级 / 抖音 ≥2h）')
