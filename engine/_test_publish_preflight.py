# -*- coding: utf-8 -*-
"""发布侧优化（2026-10-10）的离线自测：不连蚁小二、不碰任何真实账号。

验证三件事：
1. `preflight` 会为每个任务跑 validate → publish --dry-run，并写进 `_steps.json`；
2. validate 失败的任务不会被继续跑 dry-run；
3. `preflight` 只读本地校验，**从不**下发 `publish`（正式提交仍留在串行链里）。

用法：python _test_publish_preflight.py
"""
import io
import json
import os
import sys
import tempfile
import threading

sys.path.insert(0, r'E:\DSH\自动剪辑DS')
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
import _0923_publish as P  # noqa: E402

# ── 桩：拦截所有 yxer 调用 ────────────────────────────────────────────────
calls = []
lock = threading.Lock()


def fake_yx(*args, **kw):
    with lock:
        calls.append(list(args))
    if args and args[0] == 'validate':
        # 让 T2（p2.json）的 validate 故意失败，验证「失败即止、不跑 dry」
        bad = 'p2.json' in ' '.join(args)
        return {'ok': not bad, 'data': {'platform': args[1]}, 'error': '桩：故意失败' if bad else None}
    if args and args[0] == 'publish':
        assert '--dry-run' in args, 'preflight 里出现了正式 publish！'
        return {'ok': True, 'data': {'dry': True}}
    return {'ok': True, 'data': {}}


P.yx = fake_yx
tmp = tempfile.mkdtemp(prefix='pubtest_')
P.STEPS = os.path.join(tmp, '_steps.json')

mf = [
    {'key': 'T1|大号', 'platform': '抖音', 'channel': 'local', 'payload': 'p1.json',
     'scheduledTime': '2026-10-10 18:23', 'title': 'a'},
    {'key': 'T2|大号', 'platform': '抖音', 'channel': 'local', 'payload': 'p2.json',
     'scheduledTime': '2026-10-10 20:41', 'title': 'b'},
    {'key': 'T1|小号1', 'platform': 'Youtube', 'channel': 'cloud', 'payload': 'p3.json',
     'scheduledTime': None, 'title': 'c'},
]
state, lines = {}, []
P.preflight(mf, state, lines.append)

ok = True


def check(name, cond, extra=''):
    global ok
    ok = ok and bool(cond)
    print(f"  {'✓' if cond else '✗'} {name}" + (f"  {extra}" if extra else ''))


names = [(c[0], c[1] if len(c) > 1 else '') for c in calls]
print('调用序列：', names)
check('validate 每条都跑了', sum(1 for c in calls if c[0] == 'validate') == 3,
      f"({sum(1 for c in calls if c[0] == 'validate')} 次)")
check('dry-run 跑了（2 条 validate 通过的）', sum(1 for c in calls if c[0] == 'publish') == 2,
      f"({sum(1 for c in calls if c[0] == 'publish')} 次)")
check('validate 失败的 T2 没有被继续跑 dry',
      not any(c[0] == 'publish' and 'p2.json' in c for c in calls))
check('云端任务不带 --publish-channel local',
      not any(c[0] == 'validate' and 'Youtube' in c and '--publish-channel' in c for c in calls))
check('本地任务带 --publish-channel local',
      any(c[0] == 'validate' and '--publish-channel' in c and 'local' in c for c in calls))
check('validate 全部通过时不会跳过后续任务',
      state.get('T1|小号1|Youtube', {}).get('steps', {}).get('dry', {}).get('ok') is True)
check('失败态被记录', state.get('T2|大号|抖音', {}).get('steps', {}).get('validate', {}).get('ok') is False)
check('_steps.json 已落盘', os.path.exists(P.STEPS))
saved = json.load(io.open(P.STEPS, encoding='utf-8'))
check('落盘的 state 含 3 条任务', len([k for k, v in saved.items() if 'steps' in v]) == 3,
      f"({len(saved)} 个键)")
check('poll 间隔已改成 10s', P.poll.__defaults__[0] == 10, f"every={P.poll.__defaults__[0]}")

print('\n' + ('全部通过 ✓' if ok else '有失败项 ✗'))
sys.exit(0 if ok else 1)
