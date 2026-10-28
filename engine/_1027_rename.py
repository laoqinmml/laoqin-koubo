# -*- coding: utf-8 -*-
"""1027：改封面标题后，把项目目录名与内部绝对路径一起改过去。

改 `cover_title` 会改项目目录名（`..._KBcut_<封面标题>`），而 `input_choices*.json`
/ `edit_plan.json` 里存的是**绝对路径**（JSON 里是双反斜杠转义），不修就会
`frame.md not found` / `cannot read input_choices.json`。
"""
import io
import json
import os
import shutil
import sys
sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, r'E:\DSH\自动剪辑DS')
import _1027_jobs as J

SPECS = json.load(io.open(r'E:\DSH\自动剪辑DS\_1027_specs.json', encoding='utf-8'))
EXTS = ('.json', '.md', '.txt', '.cjs', '.html', '.js')


def vars_(p):
    return [p, p.replace('\\', '\\\\'), p.replace('\\', '/')]


moved = []
for j in J.jobs():
    sp = SPECS.get(j['key'])
    if not sp:
        continue
    want = '1027_%s_%s_KBcut_%s' % (j['acct'], j['stem'], ''.join(sp['cover_title']))
    cur = [x for x in os.listdir(J.ROOT)
           if x.startswith('1027_%s_%s_KBcut' % (j['acct'], j['stem']))]
    if not cur or cur[0] == want:
        continue
    old_p, new_p = os.path.join(J.ROOT, cur[0]), os.path.join(J.ROOT, want)
    if os.path.isdir(new_p):
        files = [f for _, _, fs in os.walk(new_p) for f in fs]
        if files:
            print('!! 目标目录非空，跳过：', want)
            continue
        shutil.rmtree(new_p)
    shutil.move(old_p, new_p)
    moved.append((cur[0], want, old_p, new_p))
    print('改名 %s\n  →  %s' % (cur[0], want))

fixed = 0
for _old, _new, old_p, new_p in moved:
    for base, _d, fs in os.walk(new_p):
        for f in fs:
            if not f.lower().endswith(EXTS):
                continue
            p = os.path.join(base, f)
            try:
                t = io.open(p, encoding='utf-8').read()
            except Exception:
                continue
            o = t
            for a, b in zip(vars_(old_p), vars_(new_p)):
                if a != b:
                    t = t.replace(a, b)
            if t != o:
                io.open(p, 'w', encoding='utf-8', newline='\n').write(t)
                fixed += 1
print('改名 %d 个目录，修正 %d 个文件路径' % (len(moved), fixed))
