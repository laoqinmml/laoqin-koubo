# -*- coding: utf-8 -*-
"""1013：封面标题统一成「与大号同义、只换表述」。

用户 2026-10-13 口径：「标题 只有大号还可以 其他的 不对 意思要和大号一致
只是换个表述方式」。

每个选题**先定大号那句意思**，其余账号只换说法 → 三条讲的是同一件事：
  T2 = 普通人做外贸，先看三件事
  T3 = 带娃的同时做外贸

| 选题 | 账号 | 封面（两行） | 条数验算 |
| --- | --- | --- | --- |
| T2 | 大号 | 普通人做外贸 / 先看三件事 | 6+5=11 |
| T2 | 小号1 | 外贸的普通人 / 先看三件 | 6+4=10 |
| T2 | 小号2 | 普通人的外贸 / 就看三件 | 6+4=10 |
| T3 | 大号 | 带娃中 / 做外贸 | 3+3=6（既有确定版式，保留） |
| T3 | 小号1 | 带着娃 / 边做外贸 | 3+4=7（同上） |
| T3 | 小号2 | 带娃的时候 / 做外贸 | 5+3=8 |

T3 三条都在 6–8 字（低于模板 8 字下限），但**意思一致**优先；
且 T3|大号 的 3:4 封面走 AI 生图、不受模板「按字数定字号」约束。
"""
import io
import json
import sys
sys.stdout.reconfigure(encoding='utf-8')
SPECS = r'E:\DSH\自动剪辑DS\_1013_specs.json'

TITLES = {
    'T2|大号':  ['普通人做外贸', '先看三件事'],
    'T2|小号1': ['外贸的普通人', '先看三件'],
    'T2|小号2': ['普通人的外贸', '就看三件'],
    'T3|大号':  ['带娃中', '做外贸'],
    'T3|小号1': ['带着娃', '边做外贸'],
    'T3|小号2': ['带娃的时候', '做外贸'],
}
EMPH = {
    'T2|大号': ['先看三件事'], 'T2|小号1': ['先看三件'], 'T2|小号2': ['就看三件'],
    'T3|大号': ['做外贸'], 'T3|小号1': ['边做外贸'], 'T3|小号2': ['做外贸'],
}
LOCK = {
    'T2|小号1': ([('外贸的普通人', 'strong'), ('先看三件', 'light')],
                 [('心态 选品 获客', 'accent')]),
    'T2|小号2': ([('普通人的外贸', 'strong'), ('就看三件', 'light')],
                 [('心态 选品 获客', 'accent')]),
    'T3|小号1': ([('带娃的同时', 'strong'), ('做外贸', 'light')],
                 [('先看这三件', 'accent')]),
    'T3|小号2': ([('带娃的同时', 'strong'), ('做外贸', 'light')],
                 [('先看这三点', 'accent')]),
}


def norm(s):
    return s.replace(' ', '').replace('\n', '').replace('「', '').replace('」', '')


d = json.load(io.open(SPECS, encoding='utf-8'))
bad = 0
for k, lines in TITLES.items():
    s = d[k]
    s['cover_title'] = lines
    s['cover_emphasis'] = EMPH[k]
    if k in LOCK:
        l1, l2 = LOCK[k]
        s['topic_line_1'] = [{'text': t, 'weight': w} for t, w in l1]
        s['topic_line_2'] = [{'text': t, 'weight': w} for t, w in l2]
    n1, n2 = len(norm(lines[0])), len(norm(lines[1]))
    ok = 4 <= n1 <= 6 and 4 <= n2 <= 6 and 8 <= n1 + n2 <= 12
    lock = ''.join(x['text'] for x in s['topic_line_1'] + s['topic_line_2'])
    lock_ok = not any(c in lock for c in '·•‧・|')
    if not ok or not lock_ok:
        bad += 1
    print('%-10s %-9s+%-8s = %2d 字 %-11s | 话题锁 %s %s'
          % (k, lines[0], lines[1], n1 + n2, 'OK' if ok else '低于8字(保留)',
             lock, '' if lock_ok else '**有分隔符**'))
json.dump(d, io.open(SPECS, 'w', encoding='utf-8', newline='\n'),
          ensure_ascii=False, indent=1)
print('分隔符问题条目:', bad)
