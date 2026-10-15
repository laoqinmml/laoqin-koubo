# -*- coding: utf-8 -*-
"""1015 排期表：T1 立刻发，T2~T7 往后铺；并按三条硬规则自检。

用户口径
  「排期发布 最近的一期立刻发布」→ **T1 立刻发**，其余选题依次往后排。

遵循 2026-10-13 定的三条规则
  ① 窗口 06:00–24:00
  ② 同一账号的不同作品分开（同账号+同平台，作品之间 ≥60 分钟）
  ③ 同一平台同一选题按 大号 → 小号1 → 小号2 → 企业号 的先后
  附加：抖音 `定时时长不短于2小时`，所以 T1 的大号抖音排到「现在 + 2h 往上取整」。

同一作品的跨平台只错开 PLAT_OFFSET（小红书 +11、视频号 +23），符合「同一作品跨平台可同时发」。
"""
import datetime
import io
import json
import sys
sys.stdout.reconfigure(encoding='utf-8')

ORDER = ['大号', '小号1', '小号2', '企业号']
TOPICS = ['T1', 'T2', 'T3', 'T4', 'T5', 'T6', 'T7']
OFF = {'抖音': 0, '小红书': 11, '视频号': 23}

now = datetime.datetime.now()
# 抖音下限：现在 + 2 小时，**再留 20 分钟安全余量**（排期到提交之间还要花时间），
# 然后向上取整到 5 分钟。上次没留余量，重算时就不够了。
t = now + datetime.timedelta(hours=2, minutes=20)
base = (t + datetime.timedelta(minutes=(5 - t.minute % 5) % 5)).replace(second=0, microsecond=0)
# T1 大号抖音 = base；同一账号+平台的作品间隔 90 分钟
STEP = 90

# 每个账号的「抖音基准」：T1 全部落在今天，T2~T7 各占一天
raw = {}
for i, a in enumerate(ORDER):
    for ti, tp in enumerate(TOPICS):
        if ti == 0:
            raw[(a, tp)] = base + datetime.timedelta(minutes=STEP * i)
        else:
            raw[(a, tp)] = (base + datetime.timedelta(days=ti)).replace(hour=6, minute=0) \
                + datetime.timedelta(minutes=45 * i)

# 抖音相邻必须 ≥60 分钟：按 (选题, 账号优先级) 排序做一次单调抬升
seq = sorted(raw, key=lambda k: (k[1], ORDER.index(k[0])))
prev = None
for k in seq:
    if prev is not None and raw[k] - raw[prev] < datetime.timedelta(minutes=60):
        raw[k] = raw[prev] + datetime.timedelta(minutes=75)
    prev = k

slots = []      # 按 engine 的取法：slots[账号序*7 + 选题序]
for a in ORDER:
    for tp in TOPICS:
        slots.append(raw[(a, tp)].strftime('%Y-%m-%d %H:%M'))

json.dump(slots, io.open(r'E:\DSH\自动剪辑DS\_1015_slots.json', 'w',
                         encoding='utf-8', newline='\n'), ensure_ascii=False, indent=1)

# ── 自检 ──────────────────────────────────────────────────────────
PLATS = {'大号': ['抖音', '小红书', '视频号', '哔哩哔哩', '快手'],
         '小号1': ['抖音', '小红书', '视频号', 'Youtube'],
         '小号2': ['抖音', '小红书', '视频号'],
         '企业号': ['抖音', '小红书']}
HAVE = {  # 每个账号实际存在的选题（机位不全）
    '大号': TOPICS, '小号1': ['T1', 'T2', 'T3', 'T4', 'T5'],
    '小号2': ['T1', 'T2', 'T3', 'T5'], '企业号': TOPICS,
}
rows = []
for a in ORDER:
    for tp in HAVE[a]:
        for p in PLATS[a]:
            if p in OFF:
                tt = raw[(a, tp)] + datetime.timedelta(minutes=OFF[p])
            else:
                tt = raw[(a, tp)]          # B站/快手/Youtube 提交即发
            rows.append((tp, a, p, tt))

bad = []
for tp, a, p, tt in rows:
    if not (datetime.datetime.combine(tt.date(), datetime.time(6, 0)) <= tt
            <= datetime.datetime.combine(tt.date(), datetime.time(23, 59))):
        bad.append('超出 06:00–24:00 窗口: %s %s %s %s' % (tp, a, p, tt))

# 规则②：同一账号 + 同一平台，作品之间 ≥60 分钟
for a in ORDER:
    for p in PLATS[a]:
        ts = sorted(tt for (tp, aa, pp, tt) in rows if aa == a and pp == p and p in OFF)
        for x, y in zip(ts, ts[1:]):
            if (y - x).total_seconds() < 3600:
                bad.append('同账号同平台间隔不足: %s %s %s → %s（%d 分钟）'
                           % (a, p, x.strftime('%m-%d %H:%M'), y.strftime('%m-%d %H:%M'),
                              (y - x).total_seconds() / 60))

# 规则③：同一平台同一选题，账号优先级必须递增
for tp in TOPICS:
    for p in OFF:
        ts = [(ORDER.index(a), tt) for (t2, a, pp, tt) in rows if t2 == tp and pp == p]
        ts.sort()
        for (i1, t1), (i2, t2) in zip(ts, ts[1:]):
            if t2 <= t1:
                bad.append('同平台同选题优先级乱序: %s %s %s(%s) → %s(%s)'
                           % (tp, p, ORDER[i1], t1.strftime('%H:%M'),
                              ORDER[i2], t2.strftime('%H:%M')))

# 抖音下限
for (tp, a, p, tt) in rows:
    if p == '抖音' and (tt - now).total_seconds() < 7200:
        bad.append('抖音不足 2 小时: %s %s %s' % (tp, a, tt))

print('现在 %s' % now.strftime('%Y-%m-%d %H:%M'))
print('任务总数', len(rows), '（含 B站/快手/Youtube 提交即发）')
print()
print('%-4s %-6s %-9s %-9s %-9s %s' % ('选题', '账号', '抖音', '小红书', '视频号', '其他'))
for tp in TOPICS:
    for a in ORDER:
        if tp not in HAVE[a]:
            continue
        r = {p: tt for (t2, aa, p, tt) in rows if t2 == tp and aa == a}
        oth = [p for p in PLATS[a] if p not in OFF]
        print('%-4s %-6s %-9s %-9s %-9s %s' % (
            tp, a,
            r.get('抖音', '').strftime('%m-%d %H:%M') if '抖音' in r else '-',
            r.get('小红书', '').strftime('%m-%d %H:%M') if '小红书' in r else '-',
            r.get('视频号', '').strftime('%m-%d %H:%M') if '视频号' in r else '-',
            ','.join(oth) or '-'))
print()
if bad:
    print('!! 不合规', len(bad), '条')
    for b in bad[:15]:
        print('   ', b)
else:
    print('✓ 三条规则全部满足（窗口 / 同账号同平台 ≥60 分钟 / 同平台同选题优先级递增），抖音均 ≥2 小时')
print()
print('SLOT_TIMES:')
print(','.join(slots))
