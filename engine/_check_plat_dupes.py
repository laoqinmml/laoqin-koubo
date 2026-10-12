# -*- coding: utf-8 -*-
"""分析蚁小二客户端日志里某个平台今天的发布任务：taskId → 结果/publishId，用来查重复发布。

用法: python _check_plat_dupes.py <平台关键词> [日期]
      平台关键词：抖音 / 视频号 / 小红书 / 快手 / 哔哩哔哩
"""
import io
import re
import sys
from collections import Counter

sys.stdout.reconfigure(encoding='utf-8')
plat = sys.argv[1] if len(sys.argv) > 1 else '抖音'
day = sys.argv[2] if len(sys.argv) > 2 else '2026-10-10'
log = (r'C:\Users\NBAMA\AppData\Roaming\蚁小二4.0\platform-service\logs'
       rf'\publish_service_{day}.log')

posts, res, fails = {}, {}, {}
for ln in io.open(log, encoding='utf-8', errors='replace'):
    m = re.search(r'\[(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)\].*?' + plat + r'视频发布\s+([0-9a-f]{24})', ln)
    if m:
        posts.setdefault(m.group(2), m.group(1))
    m = re.search(r'发布结果:([0-9a-f]{24})\s+(\{.*\})', ln)
    if m:
        tid, payload = m.group(1), m.group(2)
        pid = (re.search(r'"publishId":"([^"]+)"', payload) or [None, ''])[1]
        msg = (re.search(r'"msg":"([^"]*)"', payload) or [None, ''])[1]
        res[tid] = ((re.search(r'"code":(-?\d+)', payload) or [None, ''])[1], msg, pid)
    m = re.search(plat + r'视频发布失败\s+([0-9a-f]{24})', ln)
    if m:
        fails.setdefault(m.group(1), 1)

print(f'  平台={plat}  日志={log}')
# `发布结果:` 行本身不带平台 → 只保留**本平台任务**的结果，否则会把别的平台算进来
res = {k: v for k, v in res.items() if k in posts}
print(f'  发布任务 {len(posts)} 个；拿到本平台结果 {len(res)} 个；显式失败 {len(fails)} 个\n')
print('  提交时刻              taskId                    结果                  publishId(前 24 位)')
for tid, t in sorted(posts.items(), key=lambda x: x[1]):
    if tid in res:
        code, msg, pid = res[tid]
        print(f'  {t}  {tid}  code={code:<8} {msg[:12]:<14} {pid[:26]}')
    else:
        print(f'  {t}  {tid}  ✗失败/无结果')

print('\n  === 成功结果的 publishId 前缀重复统计（>1 即重复发布）===')
c = Counter()
for tid, (code, msg, pid) in res.items():
    if pid:
        # 视频号 publishId 很长：前缀（约 26 字符）标识同一条作品，尾串标识不同发布记录
        c[pid[:26]] += 1
dup = {k: v for k, v in c.items() if v > 1}
if dup:
    for k, v in sorted(dup.items(), key=lambda x: -x[1]):
        print(f'  ⚠ {k}…  出现了 {v} 次')
else:
    print('  ✓ 没有重复前缀')
