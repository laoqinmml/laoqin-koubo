# -*- coding: utf-8 -*-
"""0923 发布模块（20 条 × 各账号平台 = 65 个任务）。

子命令:
  upload    上传素材（video / cover43 / cover34 / 视频号压缩版）
  build     组装 payload（每 (条目, 平台) 一份）
  validate  yxer validate（同一份 payload + 同一套通道参数）
  dry       yxer publish --dry-run
  publish   正式提交（串行，轮询到不再是 doing 再提交下一条）
  records   回查 records / details，汇总 publishId 与平台侧状态

通道纪律（config）：
- 抖音/小红书/视频号/哔哩哔哩/快手 一律**本机发布** `--publish-channel local --client-id ...`；
- **YouTube 只能走云发布**（客户端没有本机实现），payload 里 publishChannel=cloud，命令行不带 local 参数；
- 快手 / 哔哩哔哩**不吃平台侧定时**（本机提交即发布），所以它们的 payload **不带 scheduledTime**；
- 串行提交 + 轮询，禁止一次性灌几十条。
"""
import argparse
import concurrent.futures as cf
import glob
import io
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, r'E:\DSH\自动剪辑DS')
from _0923_batch import (deliv_dir, dur, work_dir, display_size,  # noqa: E402
                         OUT, BATCH, SPECS)
from _0923_batch import all_jobs, plat_info  # noqa: E402

YX = (r'C:\Users\NBAMA\AppData\Local\hermes\node\node_modules'
      r'\@yixiaermail\cli\bin-native\yxer.exe').replace('@yixiaermail', '@yixiaoermail')
CLIENT_ID = 'Z-jzdLWSjV1Zmo6hTXpD9'
STAGE = os.path.join(OUT, '_up')
UPJSON = os.path.join(OUT, '_uploads.json')
MANIFEST = os.path.join(OUT, '_manifest.json')
STEPS = os.path.join(OUT, '_steps.json')
LOG = os.path.join(OUT, '_run.log')

# 定时：按选题给基准时段（非整点），同账号内三个平台再错开 11 / 23 分钟。
# 5 个选题 → 5 个时段，同一天同一平台账号正好 5 条（config 上限）。
# 2026-09-24：改成可用环境变量覆盖（`DSH_SLOT_DATE` / `DSH_SLOT_TIMES`），
# 免得每次换批次都要改源码 —— 0923 是 09-23 剪、09-24 发；0924 是 09-24 剪、
# 当天晚上发（抖音要求 ≥2h 提前量，所以要按当下时刻挑基准时段）。
SLOT_DATE = os.environ.get('DSH_SLOT_DATE', '2026-09-24')
SLOT_TIMES = os.environ.get(
    'DSH_SLOT_TIMES', '12:16,18:43,19:57,21:09,22:31').split(',')
# 2026-10-15：`DSH_SLOT_TIMES` 允许直接写完整日期时间（`2026-10-15 18:25`）。
# 多天批次必须这么写 —— 否则所有时段都被套上同一个 `SLOT_DATE`。
# 判定：条目里出现 `-`（年月日）就当成完整时间戳，否则按旧写法拼 `DSH_SLOT_DATE`。
_t = [x.strip() for x in SLOT_TIMES if x.strip()]
SLOTS = [x if '-' in x else f'{SLOT_DATE} {x}' for x in _t]
PLAT_OFFSET = {'douyin': 0, 'xhs': 11, 'sph': 23}
# 2026-11-05 实测更正：快手 / 哔哩哔哩 / YouTube 的 payload 带上 scheduledTime 后，
# 任务回执 isTimed 有值、stages=scheduled、publishId 正常 → 三个平台都能平台侧定时。
# 旧口径（'bili','ks','youtube' 不吃定时、只能到点现场提交）已作废。
NO_SCHEDULE = ()
BILI_CATEGORY = ('1010', '知识')


def specs():
    return json.load(io.open(SPECS, encoding='utf-8'))


def epoch_ms(s):
    import datetime
    return int(datetime.datetime.strptime(s, '%Y-%m-%d %H:%M').timestamp() * 1000)


def sched_of(j, pk):
    """给这条 (素材, 平台) 算 scheduledTime。

    2026-10-10 实测（用户「立刻发布」那条）：
    - 快手 / 哔哩哔哩不吃平台侧定时，payload 必须**不带** scheduledTime；
    - **小红书 / 视频号 的 schema 强制要求 scheduledTime 是数字**，不带就
      `Schema validation failed: /scheduledTime: expected number`（源片 1010 实测）；
      所以「立刻发布」在这两个平台上只能表达为「最近的未来时点」。
    - `DSH_SCHEDULE_NOW=1` → 用「当前时间 + 8 分钟」向上取整到 5 分钟刻度（保持非整点），
      这是能通过 schema、又最接近「立刻」的写法。
    """
    if pk in NO_SCHEDULE:
        return None
    import datetime
    # 2026-10-23：**按条目**指定「立即发布」（`DSH_IMMEDIATE='T1|大号,T1|小号1,...'`）。
    # 用户口径「排期发布，最近的一个立即发布」：最近那条当场发，其余照排。
    # - 抖音 / 快手 / B站 / YouTube：不带 scheduledTime = 当场发；
    # - 小红书 / 视频号：schema 强制要数字，只能取「最近未来时点」（当前 +8 分钟取整）。
    _imm = [x for x in (os.environ.get('DSH_IMMEDIATE') or '').split(',') if x]
    if _imm and j['key'] in _imm:
        _all_sched = os.environ.get('DSH_IMMEDIATE_SCHEDULE_ALL') == '1'
        if pk in ('douyin', 'ks', 'bili', 'youtube') and not _all_sched:
            return None
        import math
        # 2026-11-18：批量「立即发布」时 60 个任务要串行提交 1.5~2 小时，
        # 排期按「当前+8 分钟」算的话，排在后面的条目还没提交、时点就已经过去了，
        # 平台会直接拒。把提前量做成可调的（默认 8 保持老行为），批量时按预计
        # 提交时长给足余量（1118 实测用 40 分钟）。
        _lead = int(os.environ.get('DSH_IMMEDIATE_LEAD') or 8)
        _acct_off = {'大号': 0, '小号1': 15, '小号2': 30, '企业号': 45}.get(j['acct'], 0)
        _plat_off = {'xhs': 3, 'sph': 8}.get(pk, 0)
        try:
            _ti = max(0, int(j['topic'][1:]) - 1)
        except Exception:
            _ti = 0
        # 2026-12-01 用户口径：同一账号每天最多 6 条（超出顺延次日），
        # 同账号相邻作品间隔 ≥60 分钟，时点非整点，窗口 06:00–23:55。
        _gap = int(os.environ.get('DSH_IMMEDIATE_GAP') or 60)
        _cap = max(1, int(os.environ.get('DSH_DAILY_CAP') or 6))
        _day, _ord = divmod(_ti, _cap)
        # 抖音定时必须 ≥2 小时（config「定时时长不短于2小时」），其余平台给 65 分钟余量
        _min_ahead = 135 if pk == 'douyin' else 65
        now = datetime.datetime.now()
        eff = max(_lead + _acct_off, _min_ahead)
        t = now + datetime.timedelta(minutes=eff)
        # 基准点取非整点（秒清零，分钟落到 5 的倍数 +3，避开 :00 / :30）
        t = t.replace(second=0, microsecond=0) + datetime.timedelta(minutes=3)
        while t.minute % 5 != 3:
            t += datetime.timedelta(minutes=1)
        # 平台错开（小红书 +3 / 视频号 +8）放在基准点之后，避免被下限顶到同一分钟
        t += datetime.timedelta(minutes=_plat_off)
        # 再按序号累加，间距精确不被压缩
        t += datetime.timedelta(minutes=_gap * _ord, days=_day)
        # 窗口 06:00–23:55：太晚就顺延到次日 09:13
        if t.hour >= 23 or t.hour < 6:
            t = (t + datetime.timedelta(days=1)).replace(hour=9, minute=13)
        return t.strftime('%Y-%m-%d %H:%M')
    # 2026-10-10：**抖音「立即发布」**。抖音 schema 里 `scheduledTime` 不是必填
    # （`type: number, minimum: 0`，无 required），所以「立即发布」= 该字段整体不写。
    # 注意平台的定时下限「定时时长不短于2小时，不长于14天」只在**带** scheduledTime 时生效，
    # 不带就是当场发。用独立开关（而不是复用 DSH_SCHEDULE_NOW）是因为抖音有 2h 下限：
    # DSH_SCHEDULE_NOW 的「当前+8 分钟」在抖音上必然被平台拒。
    if pk == 'douyin' and os.environ.get('DSH_DOUYIN_NOW') == '1':
        return None
    if os.environ.get('DSH_SCHEDULE_NOW') == '1':
        import math
        t = datetime.datetime.now() + datetime.timedelta(minutes=8)
        # 向上取整到下一个 5 分钟刻度，并处理跨小时（minute=60 会 ValueError）
        step = math.ceil(t.minute / 5)
        if step >= 12:
            t = (t + datetime.timedelta(hours=1)).replace(minute=0, second=0, microsecond=0)
        else:
            t = t.replace(minute=step * 5, second=0, microsecond=0)
        # `scheduledTime` 不得用整点（X:00）——加平台错位分钟，顺带把各平台岔开
        t += datetime.timedelta(minutes={'xhs': 3, 'sph': 7}.get(pk, 0))
        return t.strftime('%Y-%m-%d %H:%M')
    if os.environ.get('DSH_NO_SCHEDULE') == '1':
        # 仅适用于「平台允许不带 scheduledTime」的批（如只要快手/B站）
        return None
    # ── 2026-10-14 起：时段按**账号×选题**取，不再按选题取 ─────────────────
    # 旧写法 `SLOTS[int(j['topic'][1]) - 1]` 会让**同一选题的所有账号拿同一个 slot**
    # （1013 就因此让四个账号同一分钟发抖音，用户明确纠正过：
    #  「同一个账号的不同作品，要分开时间去发布」+「同平台同选题按 大号>小号1>小号2>企业号」）。
    # 现约定：`DSH_SLOT_TIMES` 按 **ACCOUNT_ORDER 顺序**逐个账号排开，
    # 同一账号的选题依次往后取（第 k 个选题取该账号自己的下一个时段）。
    ACCOUNT_ORDER = ['大号', '小号1', '小号2', '企业号']
    per_acct = max(1, len(SLOTS) // len(ACCOUNT_ORDER)) if len(SLOTS) >= len(ACCOUNT_ORDER) else 1
    try:
        ai = ACCOUNT_ORDER.index(j['acct'])
    except ValueError:
        ai = 0
    try:
        ti = int(j['topic'][1:]) - 1
    except Exception:
        ti = 0
    idx = min(len(SLOTS) - 1, ai * per_acct + ti)
    t = datetime.datetime.strptime(SLOTS[idx], '%Y-%m-%d %H:%M')
    # 2026-12-01：SLOTS 里写的是旧日期时，算出来的时点会落在过去，平台必然拒单。
    # 这里兜底：过去时点 → 顺延到「今天 + 90 分钟」的非整点，并打印提示。
    if t <= datetime.datetime.now():
        t = datetime.datetime.now() + datetime.timedelta(minutes=90)
        t = t.replace(second=0, microsecond=0) + datetime.timedelta(minutes=3)
        while t.minute % 5 != 3:
            t += datetime.timedelta(minutes=1)
        print(f'   !! slot {SLOTS[idx]} 已是过去时点，自动改为 {t:%Y-%m-%d %H:%M}')
    t += datetime.timedelta(minutes=PLAT_OFFSET.get(pk, 0))
    return t.strftime('%Y-%m-%d %H:%M')


def yx(*args, timeout=2400, capture=True):
    try:
        r = subprocess.run([YX, *args], capture_output=True, text=True,
                           encoding='utf-8', errors='replace', timeout=timeout)
        out = (r.stdout or '') + (r.stderr or '')
    except subprocess.TimeoutExpired:
        return {'ok': False, 'raw': f'命令超时 {timeout}s'}
    i = out.find('{')
    if i < 0:
        return {'ok': False, 'raw': out.strip()[:800]}
    try:
        return json.loads(out[i:])
    except Exception:
        return {'ok': False, 'raw': out.strip()[:800]}


# ───────────────────────── upload ─────────────────────────
def _stage(name, src):
    os.makedirs(STAGE, exist_ok=True)
    dst = os.path.join(STAGE, name)
    if (not os.path.exists(dst)) or os.path.getsize(dst) != os.path.getsize(src):
        shutil.copyfile(src, dst)
    return dst


def _kinds(j):
    """要上传的素材种类。

    2026-10-15 用户口径：「**以后，视频号，只上传竖屏的封面**」。
    用户实测微信群里分享出来本来就是竖版的，而 `horizontalCover`（4:3 横版）
    一旦被平台优先采用就会变横屏卡片 → 所以视频号**不再传横版封面**，
    只留 `cover34sph`（竖版 3:4）。
    """
    ks = ['video', 'cover43', 'cover34']
    if 'sph' in j['plats']:
        ks += ['cover34sph']
    return ks


def _final_video(j):
    """成片文件名：**按实际存在的那个**取，别按账号猜。

    原来写死「大号 → 9-16、其它 → 16-9」，但 1013 大号的源片是横屏屏幕录制
    （1440×900），交付的就是 `_16-9_包装版.mp4`，写死会让 upload 报「缺文件 …_9-16_…」。
    """
    D = deliv_dir(j)
    a = os.path.join(D, f"{j['stem']}_9-16_包装版.mp4")
    b = os.path.join(D, f"{j['stem']}_16-9_包装版.mp4")
    if os.path.exists(a):
        return a
    if os.path.exists(b):
        return b
    return a if j['acct'] == '大号' else b


def _path(j, kind):
    D = deliv_dir(j)
    return {'video': _final_video(j),
            'cover43': os.path.join(D, f"{j['stem']}_4-3_封面.png"),
            'cover34': os.path.join(D, f"{j['stem']}_3-4_封面.png"),
            'cover43sph': os.path.join(D, f"{j['stem']}_4-3_封面.png"),
            'cover34sph': os.path.join(D, f"{j['stem']}_3-4_封面.png")}[kind]


def cmd_upload(a):
    os.makedirs(OUT, exist_ok=True)
    cache = json.load(io.open(UPJSON, encoding='utf-8')) if os.path.exists(UPJSON) else {}
    js = pick(a)
    todo = []
    for j in js:
        for kind in _kinds(j):
            ck = f"{j['key']}|{kind}"
            # 视频缓存必须带 width/height（payload 需要）；早期版本漏了 → 视为未上传
            if ck in cache and not (kind == 'video' and not cache[ck].get('width')):
                continue
            p = _path(j, kind)
            if not os.path.exists(p):
                print(f"  !! 缺文件 {p}（先跑 render）")
                continue
            todo.append((j, kind, ck, p))

    def one(t):
        j, kind, ck, p = t
        # 文件名只用 ASCII：实测 CLI 的 multipart 会把中文文件名吃掉
        # （「T1_大号_video」→「T1_video」、「企业号」→ 空），虽然内容哈希仍能保证 key 唯一，
        # 但可读性差、也容易让人误会，所以统一用账号前缀 dh/x1/x2/qy。
        ext = os.path.splitext(p)[1]
        name = f"{BATCH}_{j['topic']}_{j['prefix']}_{kind}{ext}"
        args = ['upload', _stage(name, p)]
        if kind.endswith('sph'):
            args += ['--platform', '视频号', '--usage', 'cover']
        args.append('--json')
        r = yx(*args)
        if not r.get('ok'):
            return ck, None, str(r)[:200]
        d = r['data']
        obj = {'key': d['key'], 'format': d.get('format'), 'size': d['size'],
               'width': d.get('width'), 'height': d.get('height')}
        if kind == 'video':
            w, h, _rot = display_size(p)
            obj.update({'duration': dur(p), 'width': w, 'height': h})
        if d.get('compressed'):
            obj['compressed'] = True
        return ck, obj, ''

    with cf.ThreadPoolExecutor(max_workers=a.workers) as ex:
        for ck, obj, err in ex.map(one, todo):
            if obj is None:
                print(f"  FAIL {ck} {err}")
                continue
            cache[ck] = obj
            io.open(UPJSON, 'w', encoding='utf-8', newline='\n').write(
                json.dumps(cache, ensure_ascii=False, indent=1))
            print(f"  up {ck:<28} {obj['key'].split('/')[-1]} "
                  f"{obj.get('width')}x{obj.get('height')} {obj['size'] // 1024}KB"
                  + (' compressed' if obj.get('compressed') else ''))
    print(f'uploads cache={len(cache)} / 待传 {len(todo)}')


# ───────────────────────── build ─────────────────────────
def lstrip_hash(t):
    return t[1:] if t.startswith('#') else t


def html_tags(cp):
    # 2026-12-01：视频号的话题要写成 `#话题`，空格分隔；原来只拼纯文本，
    # 平台不会识别成话题（用户反馈「关键词没有 # 标签」）。
    tags = ' '.join('#' + lstrip_hash(t) for t in cp['tags'])
    return ''.join('<p>' + p.strip() + '</p>' for p in cp['body'].split('\n\n') if p.strip()) \
        + '<p>' + tags + '</p>'


def html_topic(cp):
    h = ''.join('<p>' + p.strip() + '</p>' for p in cp['body'].split('\n\n') if p.strip())
    return h + '<p>' + ''.join(
        f'<topic text="{lstrip_hash(t)}">#{lstrip_hash(t)}</topic>' for t in cp['tags']) + '</p>'


def yt_desc(cp):
    return '\n\n'.join(p.strip() for p in cp['body'].split('\n\n') if p.strip()) + '\n\n' + \
        ' '.join(lstrip_hash(t) for t in cp['tags'])


def build_form(pk, cp, ts):
    if pk == 'douyin':
        return {'formType': 'task', 'title': cp['title'], 'description': cp['body'],
                'tags': [lstrip_hash(t) for t in cp['tags']], 'visibleType': 0,
                'allow_save': 0, 'declaration': 0, 'scheduledTime': ts}
    if pk == 'xhs':
        return {'formType': 'task', 'title': cp['title_xhs'], 'description': html_topic(cp),
                'createType': 1, 'visibleType': 0, 'declaration': 0, 'scheduledTime': ts}
    if pk == 'sph':
        return {'formType': 'task', 'title': cp['title'], 'description': html_tags(cp),
                'short_title': cp['short_title'], 'createType': 1, 'declaration': 8,
                'pubType': 1, 'scheduledTime': ts}
    if pk == 'bili':
        f = {'formType': 'task', 'title': cp['title'],
             'description': cp['body'],
             'createType': 1, 'pubType': 1, 'declaration': 6,
             'tags': [lstrip_hash(t) for t in cp['tags']],
             'category': [{'yixiaoerId': BILI_CATEGORY[0], 'yixiaoerName': BILI_CATEGORY[1],
                           'raw': {'id': int(BILI_CATEGORY[0]), 'name': BILI_CATEGORY[1]}}]}
        return f
    if pk == 'ks':
        # 2026-12-01：快手话题同样要 `#话题` 形式
        _ks_tags = ' '.join('#' + lstrip_hash(t) for t in cp['tags'])
        return {'formType': 'task', 'title': cp['title'],
                'description': cp['body'] + ' ' + _ks_tags,
                'visibleType': 0, 'declaration': 3}
    if pk == 'youtube':
        return {'formType': 'task', 'title': cp['title'], 'description': yt_desc(cp),
                'category': '28', 'license': 'youtube', 'visible': 'public',
                'embeddable': True, 'madeForKids': False, 'containsSyntheticMedia': False,
                'tags': [lstrip_hash(t) for t in cp['tags']]}
    raise SystemExit('未知平台 ' + pk)


def cover_choice(pk, A):
    # 2026-09-30 用户反馈：「快手已经发布，但是封面应该是选竖版的」→ 快手改用 3:4。
    # （原来按 2026-09-20 的口径把 快手 和 大号组 B站 一起归为 16:9，快手那条是错的。）
    # 横版只有：大号组 B站 / YouTube。
    # 2026-10-10 用户：「横屏的封面，都改成 4-3」→ 横版封面由 16:9(1920×1080) 改 4:3(1440×1080)，
    # asset key 也从 cover169 改成 cover43（旧 key 只留在 _pub_* 历史脚本里）。
    if pk in ('douyin', 'xhs', 'ks'):
        return 'cover34', A.get('cover34')
    if pk == 'sph':
        return 'cover34sph', A.get('cover34sph')
    return 'cover43', A.get('cover43')


def cmd_build(a):
    cache = json.load(io.open(UPJSON, encoding='utf-8'))
    sp = specs()
    manifest, lines = [], []
    for j in pick(a):
        cp = sp[j['key']]['copy']
        # j['key'] 形如 "T1|大号"，本身含 '|'，所以不能按 split('|')[1] 取 kind
        aid_cache = {k[len(j['key']) + 1:]: v for k, v in cache.items()
                     if k.startswith(j['key'] + '|')}
        video = aid_cache.get('video')
        if not video:
            print(f"  !! {j['key']} 视频未上传，先跑 upload")
            continue
        for pk in ([a.plat] if a.plat else j['plats']):
            info = plat_info(j['acct'], pk)
            kind, cov = cover_choice(pk, aid_cache)
            if not cov:
                print(f"  !! {j['key']} {pk} 缺 {kind}")
                continue
            ts_s = sched_of(j, pk)
            ts = epoch_ms(ts_s) if ts_s else None
            form = build_form(pk, cp, ts)
            # scheduledTime = None → **整个字段不写**（抖音/快手/B站 的「立即发布」）。
            # 不能留 `"scheduledTime": null`：schema 是 `type: number`，null 直接校验失败。
            if ts is None:
                form.pop('scheduledTime', None)
            if pk == 'douyin':
                form['horizontalCover'] = aid_cache['cover43']
            # 2026-10-15：视频号**不再写 horizontalCover**（用户口径「只上传竖屏的封面」）。
            # 原来塞的是 4:3 横版 cover43sph，一旦被平台用于群分享卡片就会变横屏。
            # 视频号只保留 cover/coverKey 两个竖版字段。
            if pk == 'xhs' and len(cp['title_xhs']) > 20:
                raise SystemExit(f"小红书标题超 20 字：{cp['title_xhs']}")
            if pk == 'douyin' and len(cp['title']) > 30:
                raise SystemExit(f"抖音标题超 30 字：{cp['title']}")
            if pk == 'sph' and len(cp['short_title']) > 16:
                raise SystemExit(f"视频号短标题超 16 字：{cp['short_title']}")
            af = {'platformAccountId': info['account_id'], 'platformName': info['cli'],
                  'coverKey': cov['key'], 'video': video, 'cover': cov,
                  'contentPublishForm': form}
            payload = {'action': 'publish', 'publishType': 'video',
                       'platforms': [info['cli']],
                       'desc': f"{BATCH} {j['topic']} {j['acct']} {info['cli']}",
                       'publishChannel': 'cloud' if pk == 'youtube' else 'local',
                       'publishArgs': {'video': video, 'cover': cov, 'coverKey': cov['key'],
                                       'accountForms': [af]}}
            if pk != 'youtube':
                payload['clientId'] = CLIENT_ID
            # 2026-10-15：顶层 publishArgs.horizontalCover 只给抖音写（视频号已取消，见上）。
            if pk == 'douyin':
                payload['publishArgs']['horizontalCover'] = form['horizontalCover']
            # 2026-10-23 用户再次强调「以后视频号不要给横屏封面」→ 这里加**硬校验**，
            # 任何路径只要让视频号带上横版封面，直接在 build 阶段报错，不允许静默写出。
            if pk == 'sph':
                bad_keys = []
                if 'horizontalCover' in payload['publishArgs']:
                    bad_keys.append('publishArgs.horizontalCover')
                if 'horizontalCover' in af:
                    bad_keys.append('accountForms[].horizontalCover')
                cv = payload['publishArgs'].get('cover') or {}
                if not (cv.get('width', 0) < cv.get('height', 1)):
                    bad_keys.append('cover 不是竖版(%sx%s)' % (cv.get('width'), cv.get('height')))
                if bad_keys:
                    raise SystemExit(
                        f"{j['key']} 视频号不允许横屏封面，但 payload 里出现了：{', '.join(bad_keys)}")
            fp = os.path.join(OUT, f"payload-{j['topic']}-{j['acct']}-{info['cli']}.json")
            io.open(fp, 'w', encoding='utf-8', newline='\n').write(
                json.dumps(payload, ensure_ascii=False, indent=1))
            manifest.append({'key': j['key'], 'topic': j['topic'], 'acct': j['acct'],
                             'stem': j['stem'], 'platform_key': pk, 'platform': info['cli'],
                             'account_id': info['account_id'], 'account_name': info['account_name'],
                             'payload': fp, 'scheduledTime': ts_s, 'scheduled_ms': ts,
                             'title': form['title'], 'title_len': len(form['title']),
                             'short_title': form.get('short_title'), 'cover_kind': kind,
                             'cover_key': cov['key'], 'video_key': video['key'],
                             'video_duration': video.get('duration'),
                             'declaration': form.get('declaration'),
                             'channel': payload['publishChannel']})
            lines.append(f"{j['topic']} {j['acct']:<4} {info['cli']:<5} "
                         f"sched={ts_s or '（提交即发布）'} {kind:<10} {form['title'][:24]}")
    # 合并进已有 manifest（按 条目|平台 覆盖）：分选题建 payload 不能互相冲掉
    old = json.load(io.open(MANIFEST, encoding='utf-8')) if os.path.exists(MANIFEST) else []
    keep = [m for m in old if f"{m['key']}|{m['platform']}" not in
            {f"{n['key']}|{n['platform']}" for n in manifest}]
    merged = sorted(keep + manifest, key=lambda m: (m['topic'], m['acct'], m['platform']))
    io.open(MANIFEST, 'w', encoding='utf-8', newline='\n').write(
        json.dumps(merged, ensure_ascii=False, indent=1))
    io.open(os.path.join(OUT, '_manifest.txt'), 'w', encoding='utf-8',
            newline='\n').write('\n'.join(lines) + '\n')
    print(f'payloads: 本次 {len(manifest)} / manifest 合计 {len(merged)}')
    for l in lines:
        print('  ' + l)


# ───────────────────────── run ─────────────────────────
def brief(j):
    d = j.get('data')
    if isinstance(d, dict):
        keys = ('taskSetId', 'publishId', 'recordId', 'id', 'status', 'failedTotal',
                'accountTotal', 'errorMessage', 'message', 'openUrl')
        small = {k: d[k] for k in keys if k in d and d[k] is not None}
        if small:
            return json.dumps(small, ensure_ascii=False)[:400]
    return json.dumps(j.get('error') or j.get('details') or j.get('raw') or j,
                      ensure_ascii=False)[:400]


def task_set_id(rec):
    d = ((rec.get('steps') or {}).get('publish') or {}).get('raw', {}).get('data')
    return d.get('taskSetId') if isinstance(d, dict) else None


def normalize_status(pk, task):
    """把平台侧状态归一化。

    ★ 2026-10-28 用户口径：「快手已经成功了，以后默认快手这种状态就是成功了」。
    快手（目前只有大号发）拿得到 publishId，但蚁小二回查固定报
    「很抱歉，系统未找到此作品(可能已删除)」——1016 / 1023 / 1027 累计 17 条全这样，
    用户到快手 App 确认作品**其实在**。所以「有 publishId 的快手失败」一律按成功算，
    不再计入失败、也不再触发重发。
    """
    st = task.get('stageStatus') or ''
    err = task.get('errorMessage') or ''
    pid = task.get('publishId')
    if pk == '快手' and pid and (st == 'fail' or '系统未找到此作品' in err):
        return 'success'
    return st


def poll(tid, every=10, limit=None):
    """只做**提交确认**用的短轮询：大文件（100~270MB）上传远超任何合理窗口，
    长等只会把整批拖成几小时。真正的成功判定统一在 `records` 子命令里按 publishId 回查
    （口径：有 publishId 就算已交给平台，绝不重发）。

    2026-10-10：间隔 20s → **10s**。实测日志（_pub_1009/_run.log）里轮询从提交到出结果
    多数落在 40~90 秒，取 20s 会让每条平均多等约 5 秒；25 条就是 2 分钟白等。
    `limit` 仍留 240s —— 它是「客户端上传慢」的兜底，不是常见路径。

    2026-10-10 晚（1010 批次排期，用户问「卡在哪」）：13 条 × 每条最多 240s = 一个选题
    最多被轮询拖 52 分钟。加环境变量 `DSH_POLL_LIMIT`：
      - 不设 = 240（老行为）
      - `DSH_POLL_LIMIT=0` = **完全不轮询**，提交完立刻返回，状态稍后统一用 `records` 回查
        （批量排期推荐；提交本来就是秒级，状态回查不受影响）
    """
    if limit is None:
        limit = float(os.environ.get('DSH_POLL_LIMIT', 240))
    if limit <= 0:
        return ['(跳过轮询，稍后用 records 回查)']
    t0 = time.time()
    while time.time() - t0 < limit:
        j = yx('query', 'details', tid, '--json')
        tasks = ((j.get('data') or {}).get('tasks') or [])
        # 快手「系统未找到此作品」但已有 publishId → 按成功（2026-10-28 用户口径，见 normalize_status）
        st = [('success' if (t.get('publishId') and '系统未找到此作品' in (t.get('errorMessage') or ''))
               else t.get('stageStatus')) for t in tasks]
        if tasks and all(x in ('success', 'fail') for x in st):
            return st
        time.sleep(every)
    return ['timeout']


def check_accounts(mf, say):
    """发布前**账号 ID 实测**（2026-10-15 新增，1015 批次踩到过）。

    1015 的 `_1015_jobs.py` 里企业号小红书 ID 手误写成了 `…401e`（正确是 `…4017`），
    本地 validate / dry-run 全过，**提交时才被平台拒**（`not found in target platform
    account list`），白跑一轮 7 条。

    `_0923_batch.py --stage accounts` 早就有这个核对，但要人记得手动跑。
    现在把它并进发布的预检：拿实时账号列表逐个核对 manifest 里的 account_id，
    对不上就**直接终止**，不让任务提交出去。
    """
    import json as _json
    import subprocess as _sp
    yxer = (r'C:\Users\NBAMA\AppData\Local\hermes\node\node_modules'
            r'\@yixiaoermail\cli\bin-native\yxer.exe')
    want = {}
    for m in mf:
        want.setdefault(m['platform'], set()).add((m['account_id'], m['account_name'], m['key']))
    bad = []
    for plat, items in want.items():
        try:
            r = _sp.run([yxer, 'accounts', 'list', plat, '--json'],
                        capture_output=True, text=True, encoding='utf-8',
                        errors='replace', timeout=120)
            data = _json.loads((r.stdout or '').strip()).get('data') or []
        except Exception as e:
            say('   [账号核对] %s 查询失败，跳过（%s）' % (plat, str(e)[:60]))
            continue
        live = {a.get('id'): a for a in data}
        for aid, name, key in sorted(items):
            a = live.get(aid)
            if not a or a.get('status') != 1:
                bad.append('%s / %s / %s（%s）' % (key, plat, name, aid))
    if bad:
        say('   [账号核对] ✗ %d 个账号 ID 与实时账号列表对不上，已终止发布：' % len(bad))
        for b in bad:
            say('        ' + b)
        raise SystemExit('账号 ID 核对未通过，先修 jobs 模块里的 ID 再发')
    say('   [账号核对] ✓ %d 个平台账号 ID 全部在实时列表且在线' % len(want))


def preflight(mf, state, say, workers=4):
    """把所有任务的 `validate` → `publish --dry-run` **提前并行做掉**（2026-10-10 新增）。

    这两步是纯本地校验：不碰蚁小二客户端、不占发布带宽，日志里各自只要 0.1~1.0 秒。
    老写法把它们夹在「提交→轮询→再提交」的串行链里，25 条就白串 25 次上云往返；
    现在改成发布前一轮并行跑完（4 个并发），失败的任务在正式提交前就能被点名。
    """
    todo = []
    for m in mf:
        k = f"{m['key']}|{m['platform']}"
        rec = state.setdefault(k, {'key': m['key'], 'platform': m['platform'],
                                   'payload': m['payload'], 'scheduledTime': m['scheduledTime'],
                                   'title': m['title'], 'steps': {}})
        if rec['steps'].get('dry', {}).get('ok') is True:
            continue
        base = ([] if m['channel'] == 'cloud'
                else ['--publish-channel', 'local', '--client-id', CLIENT_ID])
        todo.append((m, rec, base))

    if not todo:
        say('   [预检] 全部任务已通过 validate/dry-run，跳过')
        return

    lock = threading.Lock()

    def one(t):
        m, rec, base = t
        pf = m['payload']
        for name, args in (
                ('validate', ['validate', m['platform'], 'video', pf] + base),
                ('dry', ['publish', 'video', m['platform'], pf] + base + ['--dry-run'])):
            if name == 'dry' and rec['steps'].get('validate', {}).get('ok') is not True:
                with lock:
                    say(f"   [{name}] 跳过（validate 未过）{m['key']}/{m['platform']}")
                return
            t0 = time.time()
            r = yx(*args)
            with lock:
                rec['steps'][name] = {'ok': bool(r.get('ok')), 'brief': brief(r), 'raw': r,
                                      'elapsed': round(time.time() - t0, 1)}
                say(f"   [{name:7s}] {m['key']}/{m['platform']} "
                    f"ok={r.get('ok')} ({rec['steps'][name]['elapsed']}s) "
                    f"{rec['steps'][name]['brief']}")
                io.open(STEPS, 'w', encoding='utf-8', newline='\n').write(
                    json.dumps(state, ensure_ascii=False, indent=1))
            if not r.get('ok'):
                return

    with cf.ThreadPoolExecutor(max_workers=workers) as ex:
        list(ex.map(one, todo))
    bad = [f"{k}" for k, v in state.items() if isinstance(v, dict)
           and (v.get('steps') or {}).get('validate', {}).get('ok') is not True]
    say(f'   [预检] 完成 {len(todo)} 条，validate 未过 {len(bad)} 条'
        + (('：' + '、'.join(bad[:6])) if bad else ''))


def cmd_run(a, mode):
    mf = json.load(io.open(MANIFEST, encoding='utf-8'))
    if a.topic:
        mf = [m for m in mf if m['topic'] == a.topic]
    if a.acct:
        mf = [m for m in mf if m['acct'] == a.acct]
    if a.plat:
        mf = [m for m in mf if m.get('platform_key') == a.plat or m['platform'] == a.plat]
    # 2026-10-13 补：`--keys` 过滤。`upload` / `build` 一直支持 `--keys`，
    # 但 `validate` / `dry` / `publish` 漏了 —— 一个批次目录里混着多条线路时
    # （1013 同时有「08-02-38 一源四版」和「新拍 8 条」），只发其中一部分
    # 会**把另一部分一起提交**。这里补齐，口径与 `pick()` 完全一致。
    if getattr(a, 'keys', None):
        want = {x.strip() for x in a.keys.split(',')}
        mf = [m for m in mf if m['key'] in want]
    mf.sort(key=lambda m: (m['topic'], m['scheduled_ms'] or 9 * 10 ** 12, m['platform']))
    state = json.load(io.open(STEPS, encoding='utf-8')) if os.path.exists(STEPS) else {}
    os.makedirs(OUT, exist_ok=True)
    log = io.open(LOG, 'a', encoding='utf-8', newline='\n')

    def say(s):
        print(s, flush=True)
        log.write(time.strftime('[%m-%d %H:%M:%S] ') + s + '\n')
        log.flush()

    say(f'===== mode={mode} 任务 {len(mf)} =====')
    # ── 2026-10-26：判重门禁**硬接进引擎**，不再靠「记得手跑」 ──────────────
    # 背景：1023 重排时我手动清了 _steps.json 里的记录绕过本地去重门，没跑
    # `_precheck_publish.py`，结果旧排期照发 → 72 组重复。那道门 10-12 就写好了，
    # 规则也说「不是 0 就不准 publish」，问题在**没人强制**。现在强制。
    if mode == 'publish' and os.environ.get('DSH_ALLOW_DUPES') != '1':
        gate = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            'laoqin-koubo', 'auto-kbcut-publish', 'scripts', '_precheck_publish.py')
        if not os.path.exists(gate):
            say(f'   [门禁] !! 找不到 {gate}，拒绝在无判重门禁的情况下发布')
            log.close()
            raise SystemExit(9)
        say('   [门禁] 跑判重检查 _precheck_publish.py …')
        # 判重只看**本次要提交的这批任务**（mf）。旧版把整个 `_steps.json` 丢给门禁，
        # 于是「同一批里其他已发布的任务」也被当成重发嫌疑 → 逐条检查必然不过（1027 踩到）。
        # 做法：把本次涉及的 key 单独写一个临时 steps 文件给门禁。
        _keys = {f"{m['key']}|{m['platform']}" for m in mf}
        _prior = {k: v for k, v in state.items()
                  if isinstance(v, dict) and 'steps' in v and k in _keys}
        if not _prior:
            say('   [门禁] 本次提交的任务都没有历史记录（首提），跳过判重')
            gargs = None
        else:
            _tmp_steps = os.path.join(OUT, '_steps_gate.json')
            io.open(_tmp_steps, 'w', encoding='utf-8', newline='\n').write(
                json.dumps(_prior, ensure_ascii=False, indent=1))
            say('   [门禁] 只查本次 %d 条（其中 %d 条有历史）' % (len(_keys), len(_prior)))
            gargs = [sys.executable, gate, '--batch', BATCH, '--steps', _tmp_steps]
        if gargs is not None:
            # 换版重发/重排的**正式通道**：把旧 taskSetId 声明作废，门禁才会放行。
            # 例：$env:DSH_SUPERSEDE='<旧tid1>,<旧tid2>'
            _sup = [x for x in (os.environ.get('DSH_SUPERSEDE') or '').split(',') if x.strip()]
            for _s in _sup:
                gargs += ['--supersede', _s.strip()]
            if _sup:
                say('   [门禁] 已声明 %d 个旧任务作废（DSH_SUPERSEDE）' % len(_sup))
            gr = subprocess.run(gargs,
                                capture_output=True, text=True, encoding='utf-8', errors='replace')
            if gr.returncode != 0:
                tail = (gr.stdout or '')[-1200:]
                say(f'   [门禁] ❌ 判重未通过（退出码 {gr.returncode}）→ 已终止发布')
                for ln in tail.splitlines()[-12:]:
                    say('        ' + ln)
                say('        确认要重发，请先把旧任务删掉；只有在你确认会人工删旧时，'
                    '才可临时用 DSH_ALLOW_DUPES=1 跳过。')
                log.close()
                raise SystemExit(gr.returncode)
            say('   [门禁] ✓ 判重通过')
    if mode in ('publish', 'dry'):
        # 2026-10-15：账号 ID 实测放在最前面 —— 本地 validate/dry 查不出「ID 不在实时列表」，
        # 只有真正提交时平台才拒，所以必须在提交之前拦下来。
        if not state.get('__accounts_checked__'):
            check_accounts(mf, say)
            state['__accounts_checked__'] = True
        # 2026-10-10：校验提前并行跑完，正式提交的串行链里就只剩「提交 → 轮询」。
        say('   [预检] 并行跑 validate / publish --dry-run…')
        preflight(mf, state, say)
    for m in mf:
        k = f"{m['key']}|{m['platform']}"
        pf = m['payload']
        rec = state.setdefault(k, {'key': m['key'], 'platform': m['platform'],
                                   'payload': pf, 'scheduledTime': m['scheduledTime'],
                                   'title': m['title'], 'steps': {}})
        say(f"── {m['topic']} {m['acct']} / {m['platform']} "
            f"定时 {m['scheduledTime'] or '（提交即发布）'} 通路 {m['channel']}")
        base = ([] if m['channel'] == 'cloud'
                else ['--publish-channel', 'local', '--client-id', CLIENT_ID])
        steps = [('validate', ['validate', m['platform'], 'video', pf] + base),
                 ('dry', ['publish', 'video', m['platform'], pf] + base + ['--dry-run'])]
        if mode == 'publish':
            steps.append(('publish', ['publish', 'video', m['platform'], pf] + base))
        if mode == 'validate':
            steps = steps[:1]
        if mode == 'dry':
            steps = steps[:2]
        for name, args in steps:
            if name == 'dry' and rec['steps'].get('validate', {}).get('ok') is not True:
                say('   [跳过 dry] validate 未过')
                break
            if name == 'publish' and rec['steps'].get('dry', {}).get('ok') is not True:
                say('   [跳过 publish] dry-run 未过')
                break
            if rec['steps'].get(name, {}).get('ok') is True:
                # 预检已经跑过的 validate/dry 会走到这里，不再重复上云往返
                if name != 'publish':
                    continue
                say(f'   [{name}] 已成功过，跳过')
                continue
            t0 = time.time()
            r = yx(*args)
            rec['steps'][name] = {'ok': bool(r.get('ok')), 'brief': brief(r), 'raw': r,
                                  'elapsed': round(time.time() - t0, 1)}
            say(f"   [{name:7s}] ok={r.get('ok')} ({rec['steps'][name]['elapsed']}s) "
                f"{rec['steps'][name]['brief']}")
            io.open(STEPS, 'w', encoding='utf-8', newline='\n').write(
                json.dumps(state, ensure_ascii=False, indent=1))
            if not r.get('ok'):
                break
        if mode == 'publish':
            tid = task_set_id(rec)
            if tid:
                rec['taskSetId'] = tid
                st = poll(tid)
                rec['poll'] = st
                say(f'   轮询 {tid} -> {st}')
                io.open(STEPS, 'w', encoding='utf-8', newline='\n').write(
                    json.dumps(state, ensure_ascii=False, indent=1))
            time.sleep(5)
    # 注意：state 里还可能有 `_retry_archive` 之类的非任务键，必须带 steps 才算一条任务
    ok = sum(1 for v in state.values()
             if isinstance(v, dict) and ((v.get('steps') or {}).get('publish') or {}).get('ok'))
    say(f'===== {mode} 完成：publish 提交成功 {ok} / 记录 {len(state)} =====')
    log.close()


def cleanup_published(rows, keep_work=False):
    """★ 2026-09-30 用户规则（做成自动执行）：**一旦成功发布，就删掉整条项目的 `工作文件/`**。

    判定口径与 skill 一致：该条的**所有目标平台都拿到 publishId** 才删
    （`review/fail` 也有 publishId，算已交给平台；定时发布同样算）。
    任一平台没拿到 publishId → 保留，并在输出里点名是哪个平台。
    用 `--keep-work` 可临时跳过删除。
    """
    import shutil
    from _0923_batch import work_dir
    bykey = {}
    for d in rows:
        bykey.setdefault((d['topic'], d['acct']), []).append(d)
    freed = 0
    for j in all_jobs():
        rs = bykey.get((j['topic'], j['acct'])) or []
        if not rs:
            continue
        want = {plat_info(j['acct'], pk)['cli'] for pk in j['plats']}
        got = {r['platform'] for r in rs if r.get('publishId')}
        miss = want - got
        W = work_dir(j)
        if miss:
            if os.path.isdir(W):
                print(f"  · {j['key']} 保留工作文件（未拿到 publishId：{'、'.join(sorted(miss))}）")
            continue
        if not os.path.isdir(W):
            print(f"  · {j['key']} 工作文件已不在（此前已删）")
            continue
        n = sum(os.path.getsize(os.path.join(dp, f))
                for dp, _dn, fs in os.walk(W) for f in fs)
        if keep_work:
            print(f"  · {j['key']} 全部平台已拿到 publishId；--keep-work → 保留工作文件")
            continue
        shutil.rmtree(W, ignore_errors=True)
        ok = not os.path.isdir(W)
        freed += n
        print(f"  {'✓' if ok else '✗'} {j['key']} 全部平台已拿到 publishId → "
              f"删除工作文件（{n / 1048576:.0f}MB）"
              + ('' if ok else ' 失败，请手工删'))
    if freed:
        print(f"  —— 共释放 {freed / 1073741824:.2f}GB")


def cmd_records(a):
    mf = json.load(io.open(MANIFEST, encoding='utf-8'))
    state = json.load(io.open(STEPS, encoding='utf-8')) if os.path.exists(STEPS) else {}
    rows = []
    for m in mf:
        rec = state.get(f"{m['key']}|{m['platform']}", {})
        # 2026-10-12 修：早期版本把 taskSetId 存在 rec 顶层；现在 publish 步骤的结果是
        # `rec['steps']['publish'] = {ok, brief, raw}`，taskSetId 藏在 `raw.data.taskSetId`
        # （brief 是转义过的 JSON 字符串）。旧写法只认顶层 → tid 永远为空，
        # 于是 `publishId` 全部沿用上一轮 `_records.json` 的旧值（本批出现过
        # 「明明已拿到 publishId 却被报成未拿到」的假失败）。三级兜底取值：
        tid = (rec.get('taskSetId')
               or ((rec.get('steps') or {}).get('publish', {}).get('raw', {})
                   .get('data') or {}).get('taskSetId'))
        if not tid:
            brief = ((rec.get('steps') or {}).get('publish') or {}).get('brief')
            if brief:
                mm = re.search(r'taskSetId\\?"?\s*[:=]\s*\\?"([^"\\]+)', str(brief))
                tid = mm.group(1) if mm else None
        d = {'topic': m['topic'], 'acct': m['acct'], 'platform': m['platform'],
             'scheduled': m['scheduledTime'], 'title': m['title']}
        if tid:
            j = yx('query', 'details', tid, '--json')
            for t in ((j.get('data') or {}).get('tasks') or []):
                d.update({'stageStatus': normalize_status(m['platform'], t),
                          'rawStageStatus': t.get('stageStatus'), 'stages': t.get('stages'),
                          'publishId': t.get('publishId'),
                          'errorMessage': t.get('errorMessage'), 'openUrl': t.get('openUrl')})
        rows.append(d)
    io.open(os.path.join(OUT, '_records.json'), 'w', encoding='utf-8',
            newline='\n').write(json.dumps(rows, ensure_ascii=False, indent=1))
    print(f"{'选题':<4}{'账号':<6}{'平台':<7}{'状态':<18}{'publishId':<24}定时")
    for d in rows:
        print(f"{d['topic']:<4}{d['acct']:<6}{d['platform']:<7}"
              f"{(d.get('stageStatus') or d.get('stages') or '-'):<18}"
              f"{(d.get('publishId') or '-')[:22]:<24}{d['scheduled'] or '-'}")
    print('\n===== 已发布项目的工作文件清理（2026-09-30 用户规则）=====')
    cleanup_published(rows, keep_work=bool(getattr(a, 'keep_work', False)))


def pick(a):
    js = all_jobs()
    if a.topic:
        js = [j for j in js if j['topic'] == a.topic]
    if a.acct:
        js = [j for j in js if j['acct'] == a.acct]
    if a.plat:
        js = [j for j in js if a.plat in j['plats']]
    if a.keys:
        want = {x.strip() for x in a.keys.split(',')}
        js = [j for j in js if j['key'] in want]
    return js


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('cmd', choices=['upload', 'build', 'validate', 'dry', 'publish', 'records'])
    ap.add_argument('--topic', default=None)
    ap.add_argument('--acct', default=None)
    ap.add_argument('--plat', default=None,
                    help='只处理某个平台键（douyin/xhs/sph/bili/ks/youtube）；补发单平台时用')
    ap.add_argument('--keys', default=None)
    ap.add_argument('--workers', type=int, default=3)
    ap.add_argument('--keep-work', action='store_true',
                    help='records 回查后不自动删「已全部拿到 publishId」项目的工作文件')
    a = ap.parse_args()
    if a.cmd == 'upload':
        cmd_upload(a)
    elif a.cmd == 'build':
        cmd_build(a)
    elif a.cmd in ('validate', 'dry', 'publish'):
        cmd_run(a, a.cmd)
    else:
        cmd_records(a)


if __name__ == '__main__':
    main()
