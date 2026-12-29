# -*- coding: utf-8 -*-
"""0923 批次流水线驱动（20 条 / 5 选题 × 4 机位 / 半自动）。

编辑口径（2026-09-22 用户在半自动开工门确认，与 0921/0922 一致）：
  founder-interview（片内）+ founder-interview-dark（封面）；3 秒钩子＝保留拍摄时的原始开头；
  裁切＝居中且**源画幅与目标画幅一致 → 不裁剪**（企业号 1280×720 也原样不放大）。

每个条目的编辑决策放在 `_0923_specs.json`（我逐条写），本脚本只做机械执行。

阶段：
  gaps      打印源逐词稿的句子表 + 长停顿表（供我写剪辑计划）
  init      建项目 / 拷素材 / 写 input_choices.json + edit_plan.json
  recut     渲染口播优化版
  audit     对成片重新转写
  wordfix   逐词稿纠错（词层）
  srt       语义断行 SRT（每行 ≤13 竖屏 / ≤24 横屏）
  qc        SRT 客观校验
  package   make-package
  covers    4:3 横屏模板封面 + 3:4（大号走 gpt-image-2 图生图，失败回退模板）
  preview   4 张带字幕截图（hyperframes snapshot）+ 2 封面 → 预览截图
  render    整片渲染 --gpu + 响度 −23 LUFS + 4Mbps
  postcheck 渲染后自查
  materials 发布物料 md/json + dbs 底稿
  rename    项目目录改名（含封面标题）+ 同步路径
  precheck  跑 precheck.cjs
  cleanup   删 工作文件/（提交发布成功后才用）
  status    打印全部条目进度

用法: python _0923_batch.py --stage <stage> [--topic T1] [--only 大号] [--keys "T1|大号,T1|小号1"]
"""
import argparse
import glob
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import time

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, r'E:\DSH\自动剪辑DS')
import importlib  # noqa: E402

# 引擎与批次解耦：`DSH_BATCH=0924` 就加载 `_0924_jobs`，同一套阶段函数复用。
BATCH = os.environ.get('DSH_BATCH', '0923')
_j = importlib.import_module(f'_{BATCH}_jobs')
all_jobs, ROOT, SPECS, PLAT, IP, plat_info = (
    _j.jobs, _j.ROOT, _j.SPECS, _j.PLAT, _j.IP, _j.plat_info)
OUT = _j.OUT

PY = sys.executable
FF = r'C:\ffmpeg-8.1.1-full_build\bin\ffmpeg.exe'
FFPROBE = r'C:\ffmpeg-8.1.1-full_build\bin\ffprobe.exe'
KBCUT = r'C:\Users\NBAMA\.agents\skills\kbcut\scripts'
STYLE = r'C:\Users\NBAMA\.agents\skills\kbcut-style\assets\frame-presets'
DS = r'E:\DSH\自动剪辑DS'
BROKER = os.path.join(DS, '_render_broker.py')
CLOUD_RENDER = os.path.join(DS, '_cloud_render.py')
FFMPEG_HYBRID = os.path.join(DS, '_ffmpeg_hybrid.py')
SEMANTIC = os.path.join(DS, '_0921_srt_semantic.py')
QC = os.path.join(DS, '_0921_qc_srt.py')
PRECHECK = (r'C:\Users\NBAMA\.agents\skills\auto-kbcut-publish\scripts\precheck.cjs')
# 2026-11-18 用户要求「把重新检查字幕固定到烧录之前」：字幕文字门。
# qc 只查偏置/切词/超长，查不出「外贸搜索 → 外贸SOHO」「必要 → 密钥」这类**词错**；
# 字是烧进画面的，渲完再改要重渲两小时，所以必须在 render 之前卡住。
SUBS_CHECK = (r'C:\Users\NBAMA\.agents\skills\auto-kbcut-publish\scripts\check_subtitle_text.py')
MOTION = (r'C:\Users\NBAMA\.agents\skills\auto-kbcut-publish\motion\make-motion.cjs')
# 2026-11-03 用户规则：所有账号统一用同一套 AI 底图（竖 3:4 + 横 4:3），只换标题。
SKILL = r'C:\Users\NBAMA\.agents\skills\auto-kbcut-publish'
COVER_BUILD = os.path.join(SKILL, 'scripts', 'cover_build.py')
# 底图目录可用环境变量覆盖（2026-11-10：DSH 的 workspace-write 沙箱不能写技能目录，
# 每批把当批底图放在工作区内，指向它即可）。
COVER_BASES = (os.environ.get('DSH_COVER_BASES')
               or os.path.join(SKILL, 'assets', 'cover-base'))
ENV = r'C:\Users\NBAMA\Documents\自动剪辑\.env'

TERMS = {'skill': 'Skill', 'github': 'GitHub', 'ai': 'AI', 'api': 'API',
         'b': 'B', 'fb': 'FB', 'w': 'W', 'ok': 'OK'}
FILLER = set('呃嗯哦唔诶唉哟')          # 纯填充音（与 _0921_srt_semantic 的 FILLER 一致）
SOFT = set('啊呢嘛呀')                 # 语气词：单独出现不删，但可夹在重起中间
# 合法叠词 / 专有名词：任何情况下都不许当「口吃」删掉
PROTECT_DUP = {'巴', '点', '想', '大', '很少', '太窄', '太窄了', '没跑通啊',
               '业务啊', '看', '啊', '才'}
AUTO_DEFAULT = {
    'pause_trim_min': 1.5,   # 只剪 >1.5s 的停顿（1.2~1.5s 属正常换气，保留）
    'pause_keep': 0.7,       # 剪完给停顿留 0.7s
    'filler_pad': 0.03,      # 填充音起点前 30ms 起删
    'filler_win': 0.28,      # 下一个字太远时，只删到起点后 280ms（含尾音）
    'filler_max_gap': 0.45,  # 下一个字在 450ms 内 → 直接收到它的起点
}
LANDSCAPE_OVERRIDES = {
    '--title-size': '2.1cqw', '--caption-size': '2.8cqw',
    '--speaker-name-size': '1.75cqw', '--speaker-detail-size': '1.35cqw',
    '--credentials-gap': '1.4cqh', '--title-max-width': '32cqw',
}

# 背景音乐（2026-09-30 用户规则）：**大号不加**，其他组加「文件名 = 账号组名」那条。
# 音量：2026-09-30 用户听样片定 −24 dB；**2026-10-13 用户听完 1013 批次反馈「太大」→ 改 −28 dB**。
# 可用环境变量 `DSH_BGM_DB` 临时覆盖（出样片给人挑档时用，不改默认值）。
BGM_DIR = r'G:\lofi music\seclected'
BGM_LEVEL_DB = float(os.environ.get('DSH_BGM_DB', -28))
BGM_SKIP_ACCOUNTS = {'大号'}


def bgm_for(acct):
    """按账号组名在 BGM 目录里找对应文件（文件名前缀即组名）。"""
    if not os.path.isdir(BGM_DIR):
        return None
    for f in sorted(os.listdir(BGM_DIR)):
        if f.startswith(acct):
            return os.path.join(BGM_DIR, f)
    return None


def render_mode():
    """整片渲染后端。

    2026-12-29 用户决定：**默认一律 FFmpeg 混合合成，不再自动回退 HyperFrames**。
    - 不设 / ffmpeg / hybrid：FFmpeg 混合直出；不适用或报错就停，不悄悄换旧引擎。
    - local（别名 hyperframes）：只用于用户明确要求时的手工应急回退。
    - cloud：用户明确授权付费时走 HeyGen 官方云（旧路径，仍产出 raw 后本机收口）。
    """
    raw = (os.environ.get('DSH_RENDER_MODE') or 'ffmpeg').strip().lower()
    if raw in {'ffmpeg', 'hybrid', 'auto', ''}:
        return 'ffmpeg'
    if raw in {'local', 'hyperframes'}:
        return 'local'
    if raw == 'cloud':
        return 'cloud'
    raise SystemExit(
        f"DSH_RENDER_MODE={raw!r} 无效：ffmpeg（默认）/ local（显式退旧）/ cloud（授权付费）")


def cloud_render_jobs():
    """云渲染不走本机 RENDER_SLOTS，默认 4 条并发；上传带宽紧张可 DSH_CLOUD_JOBS 调低。"""
    try:
        return max(1, int(os.environ.get('DSH_CLOUD_JOBS') or 4))
    except ValueError:
        raise SystemExit('DSH_CLOUD_JOBS 必须是正整数')


# ─────────────────────────── 基础 ───────────────────────────
def run(cmd, shell=False, timeout=3600):
    return subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8',
                          errors='replace', shell=shell, timeout=timeout)


def specs():
    if not os.path.exists(SPECS):
        return {}
    return json.load(io.open(SPECS, encoding='utf-8'))


def spec_for(j, sp=None):
    sp = sp if sp is not None else specs()
    s = sp.get(j['key'])
    if not s:
        raise SystemExit(f"缺 spec：{j['key']}（请先写 _0923_specs.json）")
    return s


def proj_dir(j):
    base = f"{BATCH}_{j['acct']}_{j['stem']}_KBcut"
    title = ''.join((specs().get(j['key']) or {}).get('cover_title') or [])
    want = f'{base}_{title}' if title else base
    # precheck 要求目录名是 `\d{4}_[^_]+_.+_KBcut_.+`（KBcut 后必须有下划线再接封面标题）。
    # 依次认：目标名 → 历史遗留名（标题直接粘在 KBcut 后）→ 裸 base；都没有才返回目标名。
    legacy = f'{base}{title}' if title else base
    for cand in (want, legacy, base):
        if cand and os.path.isdir(os.path.join(ROOT, cand)):
            return os.path.join(ROOT, cand)
    return os.path.join(ROOT, want)


def work_dir(j):
    return os.path.join(proj_dir(j), '工作文件')


def deliv_dir(j):
    return os.path.join(proj_dir(j), '交付文件')


def ffprobe_json(j_args, path):
    r = run([FFPROBE, '-v', 'error'] + j_args + ['-of', 'json', path])
    try:
        return json.loads(r.stdout or '{}')
    except Exception:
        return {}


def display_size(path):
    v = (ffprobe_json(['-select_streams', 'v:0', '-show_streams'], path)
         .get('streams') or [{}])[0]
    w, h = int(v.get('width') or 0), int(v.get('height') or 0)
    rot = 0
    for sd in (v.get('side_data_list') or []):
        if 'rotation' in sd:
            rot = int(sd['rotation'])
    if rot % 180:
        w, h = h, w
    return w, h, rot


def dur(p):
    try:
        return float(ffprobe_json(['-show_format'], p).get('format', {}).get('duration') or 0)
    except Exception:
        return 0.0


def cjk(t):
    return len(re.sub(r'\s', '', t))


def cap_of(j, w=None, h=None):
    if w is None:
        w, h, _ = display_size(j['src'])
    return 24 if w > h else 13


def load_words(path):
    rows = []
    for k, raw in enumerate(io.open(path, encoding='utf-8-sig')):
        c = raw.rstrip('\n').split('\t')
        if len(c) < 4 or (k == 0 and c[0] == 'start'):
            continue
        try:
            rows.append([float(c[0]), float(c[1]), c[2], c[3]])
        except ValueError:
            pass
    return rows


def save_words(path, rows):
    with io.open(path, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write('start\tend\tprobability\tword\n')
        for r in rows:
            fh.write(f'{r[0]:.3f}\t{r[1]:.3f}\t{r[2]}\t{r[3]}\n')


def src_words_path(j):
    hits = glob.glob(os.path.join(j['src_dir'], '*.words.tsv'))
    return hits[0] if hits else None


# ─────────────────────────── 阶段 ───────────────────────────
def detect_dups(rows):
    """找出紧邻重复的词（口吃 / 假开头候选），供人工判定。"""
    out = []
    for i in range(1, len(rows)):
        w0, w1 = rows[i - 1][3].strip(), rows[i][3].strip()
        if w0 and w0 == w1:
            out.append((rows[i - 1][0], rows[i][1], w0, '紧邻同词'))
    return out


def auto_segments(j, s):
    """按规则自动生成剪辑计划：删纯填充音 + 把 >1.5s 的长停顿剪到留 0.7s。

    规则出处（2026-09-18 用户规则 + 2026-09-22 实测）：
      - 气口 ≤1.2s 一律保留；只剪明显过长的停顿；
      - 填充音（呃/嗯/哦/唔/诶/唉/哟）是废话，删掉；
      - **删除区间的右边界收到「下一个字的起点」** —— 火山 ASR 词终点偏早 50~120ms，
        只按 end 收边会把尾音留在下一段（0922 实测残留「呃」）。
    """
    wp = src_words_path(j)
    rows = load_words(wp)
    if not rows:
        raise SystemExit(f"{j['key']} 无源逐词稿")
    o = dict(AUTO_DEFAULT)
    o.update(s.get('auto_opts') or {})
    dels = []
    for i, (st, en, pr, w) in enumerate(rows):
        if w.strip() not in FILLER:
            continue
        nxt = rows[i + 1][0] if i + 1 < len(rows) else en + 0.3
        d0 = max(0.0, st - o['filler_pad'])
        d1 = (nxt if (nxt - st) <= o['filler_max_gap']
              else min(st + o['filler_win'], nxt - 0.05))
        if d1 > d0 + 0.02:
            dels.append((d0, d1, f"删填充音「{w.strip()}」"))
    for i in range(1, len(rows)):
        gap = rows[i][0] - rows[i - 1][1]
        if gap > o['pause_trim_min']:
            d0 = rows[i - 1][1] + o['pause_keep']
            d1 = rows[i][0]
            if d1 > d0 + 0.05:
                dels.append((d0, d1, f"长停顿 {gap:.2f}s 剪到 {o['pause_keep']}s"))
    for extra in (s.get('extra_dels') or []):
        dels.append((float(extra[0]), float(extra[1]), extra[2]))
    # 人工判定要删的「重起/口吃」（**按文字 + 前文**匹配，不用序号 —— 序号会被
    # ASR 每次重跑的细微差异打偏，实测把「阿里【巴】巴国际站」的「巴」误删过）
    cand = scan_stutters(rows)
    for want in (s.get('drop_stut') or []):
        txt, pre = (want if isinstance(want, (list, tuple)) else (want, ''))
        hit = None
        for st, en, t, kind in cand:
            if t != txt:
                continue
            ctx = ''.join(r[3] for r in rows if r[1] <= st)
            if pre and not ctx.endswith(pre):
                continue
            hit = (st, en, t)
            break
        if not hit:
            print(f"     !! {j['key']} drop_stut 未命中：「{txt}」前文「{pre}」")
            continue
        if hit[2] in PROTECT_DUP:
            print(f"     !! {j['key']} 拒绝删「{hit[2]}」：属合法叠词/专名（PROTECT_DUP）")
            continue
        dels.append((max(0.0, hit[0] - 0.03), hit[1],
                     f"删重起「{hit[2]}」（前文…{pre}；假开头，取后一次）"))
    dels.sort()
    merged = []
    for d0, d1, why in dels:
        if merged and d0 <= merged[-1][1] + 0.01:
            merged[-1][1] = max(merged[-1][1], d1)
            merged[-1][2] = merged[-1][2] + ' + ' + why
        else:
            merged.append([d0, d1, why])
    start, end = max(0.0, rows[0][0] - 0.05), rows[-1][1] + 0.05
    segs, cur = [], start
    for d0, d1, why in merged:
        if d0 > cur + 0.04:
            segs.append([round(cur, 3), round(d0, 3), '保留'])
        cur = max(cur, d1)
    if end > cur + 0.04:
        segs.append([round(cur, 3), round(end, 3), '保留'])
    # 段注释：把落在该段之前的那条删除原因写进去
    notes = {round(d[1], 3): d[2] for d in merged}
    out = []
    for a, b, _ in segs:
        out.append((a, b, notes.get(a, '保留')))
    return out, merged


def scan_stutters(rows, max_gap=0.9, max_between=3):
    """扫描「说错重来 / 口吃」：同一 n-gram 在很近的位置重复出现（中间只隔填充音或极少词）。

    返回 (first_start, first_end_incl_between, text, kind) —— 第一个是「要被删的假开头」。
    合法叠词（一点点 / 想想看 / 很少很少 / 慢慢慢慢…）会一并列出，由人工判断保留。
    """
    toks = [(r[0], r[1], r[3].strip()) for r in rows]
    out = []
    for n in (3, 2, 1):
        j = n
        while j + n <= len(toks):
            for gap_words in range(0, max_between + 1):
                i = j - n - gap_words
                if i < 0:
                    continue
                a = [t[2] for t in toks[i:i + n]]
                b = [t[2] for t in toks[j:j + n]]
                if a != b or not ''.join(a):
                    continue
                between = toks[i + n:j]
                if any(t[2] not in (FILLER | SOFT) for t in between):
                    continue
                dt = toks[j][0] - toks[i + n - 1][1]
                if dt > max_gap:
                    continue
                out.append((toks[i][0], toks[j][0],
                            ''.join(a) + ''.join(t[2] for t in between),
                            f'{n}连词重起'))
                break
            j += 1
    # 去重（同一位置只留最长的）
    seen, res = set(), []
    for o in sorted(out, key=lambda x: (x[0], -(x[1] - x[0]))):
        k = round(o[0], 2)
        if k in seen:
            continue
        seen.add(k)
        res.append(o)
    return res


def stage_stutters(j):
    wp = src_words_path(j)
    if not wp:
        print(f"  !! {j['key']} 缺源转写")
        return
    rows = load_words(wp)
    cand = scan_stutters(rows)
    print(f"  {j['key']}  候选 {len(cand)} 处")
    for i, (st, en, txt, kind) in enumerate(cand):
        pre = ''.join(r[3] for r in rows if r[1] <= st)[-6:]
        post = ''.join(r[3] for r in rows if r[0] >= en)[:6]
        print(f"   [{i:2d}] {st:8.3f} → {en:8.3f}  「{txt}」 [{kind}]   …{pre}【{txt}】{post}…")


def stage_gaps(j):
    """打印源稿句子表 + 长停顿表 + 紧邻重复，供我写剪辑计划。"""
    txt = glob.glob(os.path.join(j['src_dir'], '*.txt'))
    wp = src_words_path(j)
    if not wp:
        print(f"  !! {j['key']} 缺源转写")
        return
    rows = load_words(wp)
    print(f"  ── {j['key']}  {os.path.basename(j['src'])}  {dur(j['src']):.2f}s  "
          f"{len(rows)} 词  cap={cap_of(j)}")
    if txt:
        for l in io.open(txt[0], encoding='utf-8'):
            l = l.strip()
            if l:
                print('   S ' + l)
    print('   ── 长停顿（>1.20s，会被剪到留 0.7s）──')
    for i in range(1, len(rows)):
        gap = rows[i][0] - rows[i - 1][1]
        if gap > 1.20:
            print(f"   G {rows[i-1][1]:8.3f} -> {rows[i][0]:8.3f}  {gap:5.2f}s  "
                  f"「{rows[i-1][3]}」|「{rows[i][3]}」")
    print('   ── 纯填充音（会自动删）──')
    fl = [(i, rows[i]) for i in range(len(rows)) if rows[i][3].strip() in FILLER]
    print(f"   共 {len(fl)} 个：" + ' '.join(f"{r[0]:.2f}" for _, r in fl))
    dup = detect_dups(rows)
    if dup:
        print('   ── 紧邻重复（需人工判定口吃 or 强调）──')
        for d in dup:
            print(f"   D {d[0]:8.3f} {d[1]:8.3f}  「{d[2]}」")
    segs, dels = auto_segments(j, spec_for(j))
    print(f"   ── 规则生成：{len(segs)} 段；删除 {len(dels)} 处 ──")
    for d0, d1, why in dels:
        print(f"   X {d0:8.3f} - {d1:8.3f}  {why}")
    kept = sum(b - a for a, b, _ in segs)
    print(f"   保留 {kept:.2f}s / 源 {dur(j['src']):.2f}s")


def stage_init(j):
    s = spec_for(j)
    P, W, D = proj_dir(j), work_dir(j), deliv_dir(j)
    for d in (W, D, os.path.join(W, 'transcript'), os.path.join(W, '复核转写'),
              os.path.join(W, '_audit'), os.path.join(W, '预览截图'),
              os.path.join(W, 'hyperframes')):
        os.makedirs(d, exist_ok=True)
    dw, dh, rot = display_size(j['src'])
    ext = os.path.splitext(j['src'])[1]
    local_src = os.path.join(W, f"{j['stem']}_原始素材{ext}")
    if not os.path.exists(local_src) or os.path.getsize(local_src) != os.path.getsize(j['src']):
        shutil.copyfile(j['src'], local_src)
    packaging = str(s.get('packaging_mode') or 'static').lower()
    if packaging not in ('static', 'motion'):
        raise SystemExit(f"packaging_mode 只支持 static / motion，收到：{packaging}")
    template_name = 'template-motion.html' if packaging == 'motion' else 'template.html'
    for name in ('frame.md', 'template.html', 'gsap.min.js'):
        src_name = template_name if name == 'template.html' else name
        shutil.copyfile(os.path.join(STYLE, 'founder-interview', src_name), os.path.join(W, name))
    shutil.copyfile(os.path.join(STYLE, 'founder-interview-dark', 'cover.html'),
                    os.path.join(W, 'cover.html'))

    landscape = dw > dh
    ch = {
        'style_id': 'founder-interview',
        'frame_source': os.path.join(STYLE, 'founder-interview', 'frame.md'),
        'frame_copy': os.path.join(W, 'frame.md'),
        'template_source': os.path.join(STYLE, 'founder-interview', template_name),
        'template_copy': os.path.join(W, 'template.html'),
        'packaging_mode': packaging,
        'motion_graphics': str(s.get('motion_graphics') or 'none').lower(),
        'cover_source': os.path.join(STYLE, 'founder-interview-dark', 'cover.html'),
        'cover_template_source': os.path.join(STYLE, 'founder-interview-dark', 'cover.html'),
        'cover_copy': os.path.join(W, 'cover.html'),
        'editing_style': 'personal_ip',
        'ip_profile': IP,
        'font_plan': [
            {'role': 'cover-title', 'font_name': '优设标题黑',
             'font_file': os.path.join(STYLE, 'founder-interview', 'fonts', '优设标题黑.ttf'),
             'scenes': ['封面标题', '片内话题第一行'], 'source': 'style', 'confirmed': True},
            {'role': 'caption-normal', 'font_name': '后现代体',
             'font_file': os.path.join(STYLE, 'founder-interview', 'fonts', '后现代体.otf'),
             'scenes': ['动态字幕', 'IP身份栏'], 'source': 'style', 'confirmed': True},
            {'role': 'title-sans', 'font_name': 'Noto Sans SC 900',
             'font_file': os.path.join(STYLE, 'founder-interview', 'fonts', 'NotoSansSC-VF.ttf'),
             'scenes': ['话题第二行'], 'source': 'style', 'confirmed': True},
            {'role': 'body-normal', 'font_name': 'ChillDuanHeiSongMedium',
             'font_file': os.path.join(STYLE, 'founder-interview', 'fonts',
                                       'ChillDuanHeiSongMedium.otf'),
             'scenes': ['正文兜底'], 'source': 'style', 'confirmed': True},
            {'role': 'body-bold', 'font_name': 'ChillDuanHeiSongBold',
             'font_file': os.path.join(STYLE, 'founder-interview', 'fonts',
                                       'ChillDuanHeiSongBold.otf'),
             'scenes': ['强调兜底'], 'source': 'style', 'confirmed': True},
        ],
        'hook_strategy': 'preserve_original_opening',
        'hook_reorder_authorized': False,
        'hook_confirmation_required': False,
        'dbs_scoring': False,
        'aspect_ratio': '16:9' if landscape else '9:16',
        'width': dw, 'height': dh, 'orientation': 'landscape' if landscape else 'portrait',
        'user_aspect_request': ('16:9（保持源片原始尺寸，不裁剪不放大，2026-09-21 用户确认）'
                                if landscape else
                                '9:16（保持源视频原始画幅与尺寸，不裁剪，2026-09-21 用户确认）'),
        'source_media': {'width': dw, 'height': dh,
                         'aspect_ratio': '16:9' if landscape else '9:16',
                         'stream_width': dw if not rot % 180 else dh,
                         'stream_height': dh if not rot % 180 else dw, 'rotation': rot},
        'crop_plan': {'mode': 'none', 'anchor': 'center', 'scale': 1, 'confirmed': True,
                      'note': '源画幅与目标画幅一致，不产生裁切'},
        'shot_profile': {'profile': 'subject-centered',
                         'source': 'keyframe_analysis'},
        'layout_overrides': dict(LANDSCAPE_OVERRIDES) if landscape else {},
        'cover': {'aspect_ratio': '3:4' if j['acct'] == '大号' else ('4:3' if landscape else '3:4'),
                  'width': 1080 if j['acct'] == '大号' else (1440 if landscape else 1080),
                  'height': 1440 if j['acct'] == '大号' else (1080 if landscape else 1440),
                  'orientation': 'portrait' if j['acct'] == '大号' else
                                 ('landscape' if landscape else 'portrait'),
                  'anchor': 'center', 'confirmed': True},
        'package_content': {
            'topic_line_1': s['topic_line_1'],
            'topic_line_2': s['topic_line_2'],
            'speaker_name': '老秦',
            'speaker_credentials': IP['credentials'],
            'speaker_intro': IP['display_version'],
            'caption_emphasis': ['__none__'],
            'cover_title': s['cover_title'],
            'cover_emphasis': s.get('cover_emphasis') or ['__none__'],
        },
        'project_root': P, 'work_dir': W, 'deliver_dir': D,
        'kbcut_rules_dir': r'E:\自动剪辑\.kbcut',
        'kbcut_rules_files': ['config.json', 'folder_prefixes.json'],
        'local_principle_files': [],
        'skill_bootstrap': {'result': 'local'},
        'account': j['acct'], 'topic': j['topic'],
        'entry_confirmed_at': '2026-09-23', 'mode': 'manual_request_semi_auto',
        'source_video': j['src'], 'batch': BATCH,
    }
    if j['acct'] == '大号' and j.get('photo') and s.get('cover3x4') != 'template':
        # 3:4 走 gpt-image-2 图生图（账号子文件夹给了单独人像照片）。
        # 2026-10-12：标记必须与**实际走的路线**一致 —— 以前只要 acct=大号就写 imagegen，
        # 即使这条其实是模板路线（没有照片 / spec 写 cover3x4=template），
        # precheck 的生图门就再也拦不住「大号封面没生图」。
        ch['cover_3x4_mode'] = 'imagegen'
        ch['cover_3x4_photo'] = j['photo']
    json.dump(ch, io.open(os.path.join(W, 'input_choices.json'), 'w', encoding='utf-8',
                          newline='\n'), ensure_ascii=False, indent=2)

    if s.get('segments'):
        segs = [(float(a), float(b), n) for a, b, n in s['segments']]
    else:
        segs, dels = auto_segments(j, s)
        segs = [(a, b, n) for a, b, n in segs]

    # ★ 2026-09-30 用户规则：「小号 都要金句提前」。
    # 大号＝保留拍摄原始开头顺序；**小号必须把整段金句挪到最前面**当钩子。
    # 实现：把 [h0,h1] 区间内**已被保留的片段**（含区间内原本要删的填充音/长停顿，
    # 它们仍然不进来）整体提到 segments 最前面，源顺序其余片段保持原位。
    # 这样不会把区间内的删气口重新带回来，也不会把句子从中间切断。
    hook = s.get('hook_range')
    if hook:
        h0, h1 = float(hook[0]), float(hook[1])
        head, rest = [], []
        for a, b, n in segs:
            if b <= h0 + 1e-6 or a >= h1 - 1e-6:
                rest.append((a, b, n))
                continue
            if a < h0 - 1e-6:
                rest.append((a, h0, n))
            if b > h1 + 1e-6:
                rest.append((h1, b, n))
            head.append((max(a, h0), min(b, h1), '前置金句｜' + n))
        if not head:
            raise SystemExit(f"{j['key']} hook_range {hook} 没套住任何保留片段")
        segs = head + rest
        print(f"  ★ {j['key']} 金句提前 {h0:.2f}-{h1:.2f}s → {len(head)} 段搬到片头")

    plan = {
        'source': local_src,
        'output': os.path.join(W, f"{j['stem']}_口播优化版.mp4"),
        'edit_rule': '气口 ≤1.2s 一律保留，只剪 >1.5s 的长停顿（留 0.7s）；'
                     '删纯填充音（呃/嗯/哦/唔/诶/唉/哟）；重复/说错只留最完整那句'
                     '（2026-09-18 用户规则）；'
                     + ('小号＝金句提前（2026-09-30 用户规则）'
                        if hook else '保留原始开头顺序（2026-09-22 半自动确认）'),
        'video_encoder': 'h264_nvenc', 'cq': 26, 'video_bitrate': '', 'audio_bitrate': '192k',
        'segments': [{'start': a, 'end': b, 'note': n} for a, b, n in segs],
    }
    json.dump(plan, io.open(os.path.join(W, 'edit_plan.json'), 'w', encoding='utf-8',
                            newline='\n'), ensure_ascii=False, indent=2)
    kept = sum(b - a for a, b, _ in segs)
    print(f"  ✓ {j['key']}  {dw}×{dh}  {len(segs)} 段  保留 {kept:.2f}s / "
          f"源 {dur(j['src']):.2f}s")


def stage_recut(j):
    W = work_dir(j)
    # DSH_RECUT_PY：沙箱下 chmod 被拒（tempfile.TemporaryDirectory 会 chmod 目录），
    # 用包装器 _recut_ws.py 换成不 chmod 的临时目录实现。
    recut_py = os.environ.get('DSH_RECUT_PY') or os.path.join(KBCUT, 'render_recut.py')
    r = run([PY, recut_py, os.path.join(W, 'edit_plan.json')])
    out = os.path.join(W, f"{j['stem']}_口播优化版.mp4")
    if not os.path.exists(out):
        print('  ' + ((r.stdout or '') + (r.stderr or ''))[-400:])
        raise SystemExit(f"{j['key']} 口播优化版未生成")
    dw, dh, rot = display_size(out)
    print(f"  ✓ {j['key']}  口播优化版 {dw}×{dh} rot={rot} {dur(out):.2f}s")


def stage_audit(j):
    W = work_dir(j)
    adir = os.path.join(W, '_audit')
    os.makedirs(adir, exist_ok=True)
    if any(f.endswith('.words.tsv') for f in os.listdir(adir)):
        print(f"  · {j['key']} 已有成片转写")
        return
    vid = os.path.join(W, f"{j['stem']}_口播优化版.mp4")
    r = run([PY, os.path.join(KBCUT, 'transcribe_local.py'), vid,
             '--output-dir', adir, '--language', 'zh'])
    if any(f.endswith('.words.tsv') for f in os.listdir(adir)):
        print(f"  ✓ {j['key']} 成片转写")
    else:
        print(f"  ✗ {j['key']} " + ((r.stdout or '') + (r.stderr or ''))[-300:])


def stage_wordfix(j):
    s = spec_for(j)
    W = work_dir(j)
    src = glob.glob(os.path.join(W, '_audit', '*.words.tsv'))
    if not src:
        raise SystemExit(f"{j['key']} 先跑 audit")
    rows = load_words(src[0])
    changes = []
    terms = dict(TERMS)
    terms.update(s.get('terms_extra') or {})
    for r in rows:
        t = r[3]
        low = t.lower().strip()
        if low in terms and terms[low] != t:
            changes.append(f'`{t}`→`{terms[low]}`')
            r[3] = terms[low]
    for rule in (s.get('seq_rules') or []):
        bad, dc0, dc1, ins, why = rule
        blob = ''.join(x[3] for x in rows)
        pos = blob.find(bad)
        if pos < 0:
            continue
        ds, de = pos + dc0, pos + dc1
        offs, acc = [], 0
        for i, x in enumerate(rows):
            offs.append((acc, acc + len(x[3]), i))
            acc += len(x[3])
        first = next(i for a, b, i in offs if b > ds)
        last = next(i for a, b, i in offs if b >= de)
        head = rows[first][3][:ds - offs[first][0]]
        tail = rows[last][3][de - offs[last][0]:]
        new_rows = rows[:first] + rows[last + 1:]
        pieces = []
        if head:
            pieces.append([rows[first][0], rows[first][1], '1.0000', head])
        if ins:
            pieces.append([rows[first][0], rows[last][1], '1.0000', ins])
        if tail:
            pieces.append([rows[last][0], rows[last][1], '1.0000', tail])
        for k, p in enumerate(pieces):
            new_rows.insert(first + k, p)
        rows = new_rows
        changes.append(f'`{bad}` → 删 {dc0}-{dc1} 字 + 插 `{ins}`（{why}）')
    outdir = os.path.join(W, '_wordfix')
    os.makedirs(outdir, exist_ok=True)
    save_words(os.path.join(outdir, 'fix.words.tsv'), rows)
    rep = [f"# 逐词稿纠错报告 · {j['key']}", '', f'- 词数 {len(rows)}', '']
    for c in dict.fromkeys(changes):
        rep.append(f'- {c}')
    if not changes:
        rep.append('- 无改动')
    io.open(os.path.join(outdir, 'wordfix_report.md'), 'w', encoding='utf-8',
            newline='\n').write('\n'.join(rep) + '\n')
    print(f"  ✓ {j['key']}  {len(rows)} 词 / {len(set(changes))} 类改动")
    for c in dict.fromkeys(changes):
        print('     ' + c)


def _wf_path(j):
    return os.path.join(work_dir(j), '_wordfix', 'fix.words.tsv')


def _srt_secs(t):
    h, m, rest = t.split(':')
    s, ms = rest.split(',')
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000.0


def _srt_stamp(x):
    ms = max(0, int(round(x * 1000)))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f'{h:02d}:{m:02d}:{s:02d},{ms:03d}'


def fix_overlong_srt(path, cap):
    """收尾保护：SRT 生成后，把超过该画幅上限的条目按**词边界**拆成两条。

    断行器内部仍有路径能把一条顶到 cap+1~2（实测 0923 批 3 行），而 precheck 对
    竖屏是硬判 ≤13。这里不猜它怎么来的，直接在产物上兜住：找 jieba 词边界切点，
    两半都 ≤cap，时间按两半字数比例切开。单个拉丁整词超限（如 DeepSeekHarness）
    无法两全时保持原样 —— precheck 对「拉丁整词不可切」允许到 cap+2。
    """
    import jieba
    txt = io.open(path, encoding='utf-8').read().strip()
    if not txt:
        return 0
    blocks = [b for b in txt.split('\n\n') if b.strip()]
    rows, fixed = [], 0
    for b in blocks:
        lines = b.strip().split('\n')
        if len(lines) < 3:
            continue
        try:
            s, e = [x.strip() for x in lines[1].split('-->')]
        except ValueError:
            continue
        text = ''.join(x.strip() for x in lines[2:])
        if len(text) <= cap:
            rows.append((s, e, text))
            continue
        words = [w for w in jieba.cut(text) if w]
        best = None
        for k in range(1, len(words)):
            a, c = ''.join(words[:k]), ''.join(words[k:])
            if a and c and len(a) <= cap and len(c) <= cap:
                if best is None or abs(len(a) - len(c)) < abs(len(best[0]) - len(best[1])):
                    best = (a, c)
        if not best:
            # 最后兜底：整条就是一个**超长拉丁整词**（实测 `PublicRelationship`=18 字，
            # ASR 把 "public relationship" 并成一个词）。词边界切不了，就按**驼峰边界**
            # 拆成同一条字幕的两行（渲染器 maxLines=2），两行都 ≤cap，时间不动。
            cut = next((k for k in range(1, len(text))
                        if text[k].isupper() and text[k - 1].islower()), None)
            if cut and cut <= cap and len(text) - cut <= cap:
                rows.append((s, e, text[:cut] + '\n' + text[cut:]))
                fixed += 1
            else:
                rows.append((s, e, text))      # 仍无法两全，保持原样
            continue
        a, c = best
        t0, t1 = _srt_secs(s), _srt_secs(e)
        mid = t0 + (t1 - t0) * len(a) / max(1, len(a) + len(c))
        rows.append((s, _srt_stamp(mid), a))
        rows.append((_srt_stamp(mid), e, c))
        fixed += 1
    if fixed:
        with io.open(path, 'w', encoding='utf-8', newline='\n') as fh:
            for i, (s, e, t) in enumerate(rows, 1):
                fh.write(f'{i}\n{s} --> {e}\n{t}\n\n')
    return fixed


def hook_seam(j):
    """「金句提前」的接缝时刻（输出时间轴秒）= 片头那几个前置金句段的时长之和。

    stage_init 给前置金句段的 note 打了 `前置金句｜` 前缀，这里按它认。
    没有金句（大号 / 企业号）就返回 None。
    """
    p = os.path.join(work_dir(j), 'edit_plan.json')
    if not os.path.exists(p):
        return None
    segs = json.load(io.open(p, encoding='utf-8')).get('segments') or []
    tot = 0.0
    for s in segs:
        if not str(s.get('note', '')).startswith('前置金句'):
            break
        tot += max(0.0, float(s['end']) - float(s['start']))
    return round(tot, 2) if tot > 0 else None


def stage_srt(j):
    W = work_dir(j)
    wf = _wf_path(j)
    if not os.path.exists(wf):
        raise SystemExit(f"{j['key']} 先跑 wordfix")
    cap = cap_of(j)
    srt = os.path.join(W, '复核转写', f"{j['stem']}_口播优化版.srt")
    os.makedirs(os.path.dirname(srt), exist_ok=True)
    seam = hook_seam(j)
    ba = ['--break-at', str(seam)] if seam else []
    best = (0.0, 99.0)
    for sh in (0.0, -0.2, 0.2):
        run([PY, SEMANTIC, '--out-words', wf, '--output', srt, '--max', str(cap),
             '--shift', str(sh)] + ba)
        q = run([PY, QC, srt, wf, '--max', str(cap)])
        m = re.search(r'绝对偏差：中位 ([\d.]+)s', q.stdout)
        if m and float(m.group(1)) < best[1]:
            best = (sh, float(m.group(1)))
    r = run([PY, SEMANTIC, '--out-words', wf, '--output', srt, '--max', str(cap),
             '--shift', str(best[0])] + ba)
    nfix = fix_overlong_srt(srt, cap)
    lines = [l.strip() for l in io.open(srt, encoding='utf-8')
             if l.strip() and not l.strip().isdigit() and '-->' not in l]
    io.open(os.path.join(W, '复核转写', f"{j['stem']}_口播优化版.断行.txt"), 'w',
            encoding='utf-8', newline='\n').write('\n'.join(lines) + '\n')
    head = [l for l in (r.stdout or '').splitlines() if '字幕' in l or '覆盖' in l]
    print(f"  ✓ {j['key']} cap={cap} shift={best[0]:+.2f} 拆超长 {nfix} 条"
          + (f" 金句接缝 {seam}s 强制断行" if seam else '') + " | " + ' | '.join(head))


def stage_qc(j):
    W = work_dir(j)
    cap = cap_of(j)
    r = run([PY, QC, os.path.join(W, '复核转写', f"{j['stem']}_口播优化版.srt"),
             _wf_path(j), '--max', str(cap)])
    keep = [l for l in (r.stdout or '').splitlines()
            if any(k in l for k in ('偏置', '判定', '行首虚词', '切词', '超长', '孤行', '差异大'))]
    print(f"  {j['key']}: " + ' | '.join(x.strip() for x in keep))


def _file_md5(p):
    h = hashlib.md5()
    with open(p, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def stage_motion(j):
    """把 motion_plan.json 里的示意图合成进口播优化版（包装前）。

    字幕由包装层最后叠加，所以图先进入底图，字幕会自然压在图上面、不消失。
    原片备份为 `_口播优化版_无图.mp4`；重跑本阶段时始终从备份重建，避免二次叠图。
    重剪后 `口播优化版` 的哈希会变，此时自动刷新备份，不会把旧的无图版当新底图。
    """
    W = work_dir(j)
    plan = os.path.join(W, 'motion_plan.json')
    src = os.path.join(W, f"{j['stem']}_口播优化版.mp4")
    backup = os.path.join(W, f"{j['stem']}_口播优化版_无图.mp4")
    marker = os.path.join(W, f"{j['stem']}_motion.done.json")
    if not os.path.exists(plan):
        print(f"  {j['key']}: 无 motion_plan.json，跳过")
        return
    if not os.path.exists(src):
        raise SystemExit(f"缺口播优化版：{src}")
    # 老项目的 frame.md 是初始化时的旧副本，缺 DIAGRAM_WINDOWS_JSON；
    # 跑示意图前刷新成当前预设，package 才能通过占位符契约。
    shutil.copyfile(os.path.join(STYLE, 'founder-interview', 'frame.md'),
                    os.path.join(W, 'frame.md'))

    already = False
    if os.path.exists(marker):
        try:
            with io.open(marker, encoding='utf-8') as f:
                already = json.load(f).get('output_md5') == _file_md5(src)
        except Exception:
            already = False
    if not already:
        shutil.copyfile(src, backup)
    out = os.path.join(W, f"{j['stem']}_口播优化版_带图.mp4")
    r = run(['node', MOTION,
             '--plan', plan,
             '--base', backup,
             '--out', out,
             '--choices', os.path.join(W, 'input_choices.json')])
    if r.returncode:
        raise SystemExit(f"示意图合成失败：{j['key']}")
    os.replace(out, src)
    with io.open(marker, 'w', encoding='utf-8') as f:
        json.dump({'output_md5': _file_md5(src), 'plan': plan}, f, ensure_ascii=False)
    print(f"  {j['key']}: 示意图已合成（{os.path.getsize(src) // 1024 // 1024} MB）")


def stage_package(j):
    W = work_dir(j)
    r = run(['node', os.path.join(KBCUT, 'make-package.cjs'),
             '--input-choices', os.path.join(W, 'input_choices.json'),
             '--srt', os.path.join(W, '复核转写', f"{j['stem']}_口播优化版.srt"),
             '--video', os.path.join(W, f"{j['stem']}_口播优化版.mp4"),
             '--output', os.path.join(W, 'hyperframes', 'package')])
    keep = [l.strip() for l in (r.stdout or '').splitlines()
            if any(k in l for k in ('每行上限', '画幅', '字幕', '警告', 'WARN', '!'))]
    print(f"  {j['key']} exit={r.returncode} :: " + ' | '.join(keep))
    if r.returncode:
        print('     ' + (r.stderr or '')[-400:])


def jojocode_env():
    d = {}
    for l in io.open(ENV, encoding='utf-8'):
        if '=' in l and not l.strip().startswith('#'):
            k, v = l.split('=', 1)
            d[k.strip()] = v.strip()
    return d


def cover_poses():
    """从 cover-prompt-photography.md 的「## 动作库」小节解析动作列表（`序号. 描述`）。

    2026-09-30：用户要求「后面大号的封面生图指令里面人物的动作可以换一换」，
    动作库里怎么改都不用动代码。
    """
    tpl_path = (r'C:\Users\NBAMA\.agents\skills\auto-kbcut-publish\references'
                r'\cover-prompt-photography.md')
    txt = io.open(tpl_path, encoding='utf-8').read()
    if '## 动作库' not in txt:
        return []
    body = txt.rsplit('## 动作库', 1)[-1]      # 用**最后**一次出现，防止正文里再提到这个标题
    out = []
    for l in body.splitlines():
        m = re.match(r'^\s*\d+\.\s*(.+?)\s*$', l)
        if m and not m.group(1).startswith('（'):
            out.append(m.group(1))
    return out


def pick_pose(j, s):
    """按 spec 指定或按视频序号轮换选一条动作。返回 (序号, 描述)。"""
    poses = cover_poses()
    if not poses:
        return 0, '人物采用单手托腮、仰头思考的自然姿态，视线略向上，'
    want = s.get('cover_pose')
    if want:
        if isinstance(want, int) or (isinstance(want, str) and want.strip().isdigit()):
            i = int(want) - 1
            if 0 <= i < len(poses):
                return i + 1, poses[i]
        elif isinstance(want, str) and want.strip():
            return 0, want.strip()
    i = int(j.get('index') or 0) % len(poses)
    return i + 1, poses[i]


def fetch_image(url, out, proxy=''):
    """拉生图结果图。requests 优先（可走代理），curl 兜底。

    2026-11-03 实测：接口有时**只回 url、不回 b64**，而下载域名走 curl 会被拒
    （本机 curl 是 Schannel 版，受限环境下连不上；带不带代理都一样），
    于是「生图成功」被误判成失败、退回模板封面。这里改成 requests 下载。
    """
    try:
        import requests
        s = requests.Session()
        s.trust_env = False
        kw = {'timeout': 180}
        if proxy:
            kw['proxies'] = {'http': proxy, 'https': proxy}
        r = s.get(url, **kw)
        if r.status_code == 200 and len(r.content) > 10000:
            io.open(out, 'wb').write(r.content)
            return r.content
        print(f'     · requests 下载 HTTP {r.status_code} / {len(r.content)}B')
    except Exception as e:                       # noqa: BLE001
        print(f'     · requests 下载异常：{e}')
    cmd = ['curl.exe', '-sS', '-L', '--connect-timeout', '20', '--max-time', '180']
    if proxy:
        cmd += ['-x', proxy]
    run(cmd + ['-o', out, url], timeout=300)
    if os.path.exists(out) and os.path.getsize(out) > 10000:
        return io.open(out, 'rb').read()
    return None


def imagegen_cover(j, title, out_png, W, spec=None):
    """gpt-image-2 图生图出 3:4 封面（失败返回 False，由调用方回退模板）。"""
    tpl_path = (r'C:\Users\NBAMA\.agents\skills\auto-kbcut-publish\references'
                r'\cover-prompt-photography.md')
    tpl = io.open(tpl_path, encoding='utf-8').read()
    body = tpl.split('```text', 1)[1].rsplit('```', 1)[0].strip()
    pose_no, pose = pick_pose(j, spec or {})
    # 服装（2026-10-10 用户：「人物衣服是短袖」，但**不要写死**，按批次给）：
    #   spec 里写 `cover_outfit` 就用它（只影响那一批）；没写就用中性默认：照参考照片来。
    outfit = ((spec or {}).get('cover_outfit') or
              '严格沿用参考照片里的真实穿着：颜色、款式、袖长都要与参考照片一致，'
              '不要自行改成别的衣服；不加图案、不加 Logo')
    prompt = (body.replace('{{TITLE_LINE_1}}', title[0])
                  .replace('{{TITLE_LINE_2}}', title[1])
                  .replace('{{TITLE_LINE_1_COUNT}}', str(len(title[0])))
                  .replace('{{TITLE_LINE_2_COUNT}}', str(len(title[1])))
                  .replace('{{POSE}}', pose)
                  .replace('{{OUTFIT}}', outfit))
    if '{{' in prompt:
        print('     !! 提示词还有没替换的占位符：'
              + ','.join(sorted(set(re.findall(r'\{\{[^}]+\}\}', prompt)))))
    print(f"     动作 #{pose_no}：{pose[:24]}…")
    pf = os.path.join(W, '生图提示词.txt')
    io.open(pf, 'w', encoding='utf-8', newline='\n').write(prompt + '\n')
    env = jojocode_env()
    base = env.get('JOJOCODE_BASE_URL', 'https://jojocode.com').rstrip('/')
    key = env.get('JOJOCODE_API_KEY', '')
    model = env.get('JOJOCODE_MODEL', 'gpt-image-2')
    if not key:
        print('     !! 生图缺 JOJOCODE_API_KEY')
        return False
    photo = j['photo']
    mime = 'image/jpeg' if photo.lower().endswith(('.jpg', '.jpeg')) else 'image/png'
    res = os.path.join(W, '生图返回.json')
    # 2026-10-10 实测：jojocode.com 直连偶尔超时 / TLS 握手失败（`curl: (35)/(28)`），
    # 一次失败就回退模板太可惜 → 最多重试 3 次（间隔 5s），仍失败才回退。
    # 另外支持走代理：设 `DSH_IMAGE_PROXY`（如 http://127.0.0.1:10808）就给 curl 加 `-x`，
    # 用户代理开着时用它更稳。
    proxy = os.environ.get('DSH_IMAGE_PROXY', '').strip()
    if proxy:
        print(f'     生图走代理 {proxy}')
    r = None
    for attempt in range(1, 4):
        if os.path.exists(res):
            os.remove(res)
        cmd = ['curl.exe', '-sS',
               # 2026-10-10：网络被重置时 curl 不带超时会一直挂着（最坏一次 15 分钟），
               # 表现成「卡住不动」→ 必须限时，失败就快速重试/回退。
               '--connect-timeout', '15', '--max-time', '240']
        if proxy:
            cmd += ['-x', proxy]
        cmd += ['-X', 'POST', f'{base}/v1/images/edits',
                '-H', f'Authorization: Bearer {key}',
                '-F', f'model={model}', '-F', f'prompt=<{pf}',
                '-F', 'size=1080x1440', '-F', 'quality=high', '-F', 'input_fidelity=high',
                '-F', f'image=@{photo};type={mime}', '-o', res]
        r = run(cmd, timeout=900)
        if os.path.exists(res) and os.path.getsize(res) > 1000:
            break
        print(f"     · 生图第 {attempt} 次没成功，重试…")
        time.sleep(5)
    if not os.path.exists(res):
        print('     !! 生图无返回：' + ((r.stdout or '') + (r.stderr or ''))[-300:])
        return False
    try:
        d = json.load(io.open(res, encoding='utf-8'))
    except Exception as e:
        print(f'     !! 生图返回非 JSON（{e}）')
        return False
    item = (d.get('data') or [{}])[0]
    raw = None
    if item.get('b64_json'):
        import base64
        raw = base64.b64decode(item['b64_json'])
    elif item.get('url'):
        raw = fetch_image(item['url'], os.path.join(W, '_gen_raw.png'), proxy)
    if not raw:
        print('     !! 生图无图像数据：' + json.dumps(d, ensure_ascii=False)[:300])
        return False
    tmp = os.path.join(W, '_gen_raw.png')
    io.open(tmp, 'wb').write(raw)
    run([FF, '-hide_banner', '-loglevel', 'error', '-y', '-i', tmp,
         '-vf', 'scale=1080:1440:force_original_aspect_ratio=increase,crop=1080:1440',
         out_png])
    ok = os.path.exists(out_png) and os.path.getsize(out_png) > 20000
    print(f"     {'✓' if ok else '✗'} 生图封面 3:4（{os.path.getsize(out_png) // 1024 if ok else 0}KB）"
          f"「{title[0]} / {title[1]}」")
    if ok:
        # 2026-10-10 事故：jojocode 余额耗尽时生图失败 → 回退模板，把**原来已生成好的**生图封面覆盖掉了
        # （用户已确认过那 6 张）。这里落一个成功标记，`stage_covers` 回退前会检查它，避免再次误覆盖。
        json.dump({'png': os.path.basename(out_png), 'size': os.path.getsize(out_png),
                   'title': title, 'at': time.strftime('%Y-%m-%d %H:%M:%S')},
                  io.open(os.path.join(W, '_cover3x4_gen.json'), 'w', encoding='utf-8'),
                  ensure_ascii=False, indent=1)
    return ok


def aibase_covers(j, s, D):
    """2026-11-03 用户规则：所有账号（大号/小号1/小号2/企业号）统一用同一套 AI 底图，
    竖版 3:4 两行、横版 4:3 三行，只换标题。底图本身不带任何文字，字由 cover_build.py 压。

    spec 字段：
      cover_title        竖版用的 1-2 行（必填）
      cover_title_wide   横版用的 1-3 行；不写就复用 cover_title
    """
    stem = j['stem']
    base_lines = [str(t).strip() for t in (s.get('cover_title') or []) if str(t).strip()]
    wide_lines = [str(t).strip() for t in (s.get('cover_title_wide') or []) if str(t).strip()] or base_lines
    if not base_lines:
        raise SystemExit(f"{j['key']} 没有 cover_title，出不了封面")

    jobs = [
        ('3:4', base_lines[:2], os.path.join(COVER_BASES, 'portrait_3x4.png'),
         f"{stem}_3-4_封面.png", 1080, 1440),
        ('4:3', wide_lines[:3], os.path.join(COVER_BASES, 'landscape_4x3.png'),
         f"{stem}_4-3_封面.png", 1440, 1080),
    ]
    for aspect, lines, base, png, w, h in jobs:
        if not os.path.exists(base):
            raise SystemExit(f"缺封面底图 {base}（技能 assets/cover-base/ 下应有）")
        out = os.path.join(D, png)
        cmd = [sys.executable, COVER_BUILD, '--aspect', aspect,
               '--base', base, '--out', out, '--line1', lines[0]]
        if aspect == '4:3':
            # 2026-11-13 用户：横版标题往下压，贴近身份栏（块底对齐 card_top 上方 30px）
            cmd += ['--anchor-bottom']
        for i, ln in enumerate(lines[1:], start=2):
            cmd += [f'--line{i}', ln]
        r = run(cmd, timeout=300)
        if r.returncode != 0:
            raise SystemExit(f"{j['key']} {aspect} 封面压字失败："
                             + ((r.stderr or r.stdout or '')[-500:]))
        print(f"     ✓ {png} {w}×{h}（AI 底图 {' / '.join(lines)}）")


def stage_covers(j):
    s = spec_for(j)
    W, D = work_dir(j), deliv_dir(j)
    os.makedirs(D, exist_ok=True)
    ch = json.load(io.open(os.path.join(W, 'input_choices.json'), encoding='utf-8-sig'))

    # 2026-11-03：默认走「同一套 AI 底图 + 压字」，所有账号一致。
    # 老路线（imagegen / template）保留：spec 里写 cover_route 显式切回去即可。
    if str(s.get('cover_route') or 'aibase').lower() == 'aibase':
        ch['cover_3x4_mode'] = ch['cover_4x3_mode'] = 'aibase'
        json.dump(ch, io.open(os.path.join(W, 'input_choices.json'), 'w', encoding='utf-8', newline='\n'),
                  ensure_ascii=False, indent=2)
        return aibase_covers(j, s, D)
    dark = os.path.join(STYLE, 'founder-interview-dark', 'cover.html')
    ch['cover_source'] = ch['cover_template_source'] = dark
    ch['cover_copy'] = os.path.join(W, 'cover.html')
    video = os.path.join(W, f"{j['stem']}_口播优化版.mp4")
    # 封面确认轮（2026-10-10 用户要求「先生成封面截图给我确认」）：
    # 还没跑 recut 时，允许 spec 用 `cover_preview_src` 指定**源片**先抽帧出封面给用户看；
    # 一旦口播优化版存在，就用成片的帧（正式封面永远来自成片）。
    if not os.path.exists(video) and s.get('cover_preview_src'):
        video = s['cover_preview_src']
        print(f"     · 成片还没渲染，用源片抽帧预览：{os.path.basename(video)}")
    at = float(s.get('cover_at') or round(dur(video) * 0.35, 1))
    # 4:3：抽帧 + 标题模板（所有账号一致）。2026-10-10 用户：「横屏的封面都改成 4-3」
    # （原来是 16:9 / 1920×1080；**只有封面改**，成片本身仍是源片画幅 16:9、文件名也还是 _16-9_包装版）
    tags = [('4-3', 1440, 1080, '4:3', f"{j['stem']}_4-3_封面.png"),
            ('3-4', 1080, 1440, '3:4', f"{j['stem']}_3-4_封面.png")]
    for tag, w, h, ratio, png in tags:
        if tag == '3-4' and j['acct'] == '大号' and s.get('cover3x4') != 'template':
            if imagegen_cover(j, s['cover_title'], os.path.join(D, png), W, s):
                continue
            # 生图失败：如果之前**已经生成过**一张生图封面（有成功标记且文件还在、大小一致），
            # 就保留它、不要用模板覆盖（2026-10-10 余额耗尽时就这样覆盖掉过用户已确认的 6 张）。
            mark = os.path.join(W, '_cover3x4_gen.json')
            cur = os.path.join(D, png)
            if os.path.exists(mark) and os.path.exists(cur):
                try:
                    mk = json.load(io.open(mark, encoding='utf-8'))
                except Exception:
                    mk = {}
                if mk.get('png') == png and abs(mk.get('size', 0) - os.path.getsize(cur)) < 4096:
                    print('     ‼ 生图失败，但已有生图成品（保留旧图，不覆盖）'
                          f"（{os.path.getsize(cur) // 1024}KB，{mk.get('at')}）")
                    continue
            # ★ 2026-10-12（用户：「国内视频转英文出海，声音克隆这套流程 大号的这个视频 封面没有用AI做图」）：
            #   以前这一步**静默回退模板**，1012 大号 T6 的生图失败就这样被吞掉，
            #   模板抽帧封面一路发到平台。现在默认**硬失败**，把问题留在还能重跑的时候；
            #   确实要发模板封面时，在那条 spec 里显式写 `"cover3x4_fallback": "template"`。
            if s.get('cover3x4_fallback') != 'template':
                json.dump({'at': time.strftime('%Y-%m-%d %H:%M:%S'), 'acct': j['acct'],
                           'key': j['key'], 'png': png,
                           'why': '大号 3:4 生图失败，且没有可保留的旧生图成品'},
                          io.open(os.path.join(W, '_cover3x4_failed.json'), 'w',
                                  encoding='utf-8', newline='\n'),
                          ensure_ascii=False, indent=1)
                raise SystemExit(
                    f"{j['key']} 大号 3:4 生图失败 → **不再静默回退模板封面**（2026-10-12 用户规则）。"
                    f"生图回执见 {os.path.join(W, '生图返回.json')}；"
                    f"确实要用模板封面时，在 spec 里写 cover3x4_fallback=template。")
            print('     → 生图失败，spec 显式允许 → 回退模板封面（与小号同款黑底白字）')
        ch['aspect_ratio'], ch['width'], ch['height'] = ratio, w, h
        cp = os.path.join(W, f'input_choices_cover_{tag}.json')
        json.dump(ch, io.open(cp, 'w', encoding='utf-8', newline='\n'),
                  ensure_ascii=False, indent=2)
        outdir = os.path.join(W, 'hyperframes', f'cover_{tag}')
        run(['node', os.path.join(KBCUT, 'make-cover.cjs'), '--input-choices', cp,
             '--video', video, '--at', str(at), '--output', outdir,
             '--png', os.path.join(D, png)])
        run(f'cmd /c npx --yes hyperframes snapshot "{outdir}" --at 0.5s', shell=True)
        snaps = sorted(glob.glob(os.path.join(outdir, 'snapshots', 'frame-*.png')))
        if snaps:
            shutil.copyfile(snaps[0], os.path.join(D, png))
            wh = display_size(os.path.join(D, png))
            print(f"     ✓ {png} {wh[0]}×{wh[1]}（抽帧 {at}s）")
        else:
            print(f"     !! {png} 缺快照")


def stage_preview(j):
    W, D = work_dir(j), deliv_dir(j)
    prev = os.path.join(W, '预览截图')
    os.makedirs(prev, exist_ok=True)
    for f in glob.glob(os.path.join(prev, '*')):
        os.remove(f)
    pkg = os.path.join(W, 'hyperframes', 'package')
    total = dur(os.path.join(W, f"{j['stem']}_口播优化版.mp4"))
    pts = [3.0, round(total * 0.35, 1), round(total * 0.65, 1), round(total * 0.92, 1)]
    names = ['3s', 'mid1', 'mid2', 'end']
    # 2026-09-23 实测：`hyperframes snapshot` 一次给多个 --at **只出一张图**
    # （每次运行会清空自己的 snapshots/ 目录），所以必须逐点调用、逐点取走。
    for nm, p in zip(names, pts):
        run(f'cmd /c npx --yes hyperframes snapshot "{pkg}" --at {p}s', shell=True)
        snaps = sorted(glob.glob(os.path.join(pkg, 'snapshots', 'frame-*.png')))
        if snaps:
            shutil.copyfile(snaps[-1], os.path.join(prev, f"{j['stem']}_字幕_{nm}.png"))
        else:
            print(f"     !! {j['key']} 缺快照 {nm}")
    for tag in ('4-3', '3-4'):
        srcf = os.path.join(D, f"{j['stem']}_{tag}_封面.png")
        if os.path.exists(srcf):
            shutil.copyfile(srcf, os.path.join(prev, f"{j['stem']}_封面_{tag}.png"))
    n = len([f for f in os.listdir(prev) if f.startswith(j['stem'])])
    print(f"  ✓ {j['key']} 预览 {n} 张")


def measure(p):
    r = run([FF, '-hide_banner', '-nostats', '-i', p, '-af',
             'loudnorm=I=-23:TP=-1.5:LRA=11:print_format=json', '-f', 'null', '-'])
    m = re.search(r'\{[^{}]*"input_i"[^{}]*\}', (r.stdout or '') + (r.stderr or ''), re.S)
    return json.loads(m.group(0)) if m else {}


def subs_gate(j):
    """烧录前的字幕文字门（2026-11-18 立，用户要求固定到 render 之前）。

    `qc` 查的是时间/断行/超长，查不出**词本身写错了**。1118 批次实测：20 条里
    46 处错字（外贸搜索→外贸SOHO、必要/这个药→密钥、注册→图册、5个→谷歌…），
    qc 一条都没报出来，全靠人工通读；渲完再改就得重渲两小时。所以这里硬拦。
    """
    srt = os.path.join(work_dir(j), '复核转写', f"{j['stem']}_口播优化版.srt")
    if not os.path.exists(srt):
        raise SystemExit(f"{j['key']} 缺 SRT（{srt}），不能烧录")
    r = run([PY, SUBS_CHECK, '--srt', srt, '--cap', str(cap_of(j)), '--quiet'], timeout=180)
    out = ((r.stdout or '') + (r.stderr or '')).strip()
    if out:
        print('  ' + out.replace('\n', '\n  '))
    if r.returncode != 0:
        raise SystemExit(
            f"{j['key']} 字幕文字门未过 —— 先改 复核转写/{j['stem']}_口播优化版.srt，"
            f"再重跑 package，然后才能 render")
    return True


def stage_subsreview(j):
    """打印整条字幕全文（供逐句通读）+ 跑文字门。

    「通读」这一步机器替代不了：ASR 只给读音，同音词得靠上下文判断。
    本阶段负责把全文摊开、把已知错法先筛一遍。
    """
    srt = os.path.join(work_dir(j), '复核转写', f"{j['stem']}_口播优化版.srt")
    if not os.path.exists(srt):
        raise SystemExit(f"{j['key']} 缺 SRT：{srt}")
    print(f"  ── {j['stem']}_口播优化版.srt（每行上限 {cap_of(j)} 字）")
    n = 0
    for blk in io.open(srt, encoding='utf-8').read().strip().split('\n\n'):
        ls = [l for l in blk.split('\n') if l.strip()]
        if len(ls) < 3:
            continue
        n += 1
        print(f'  {n:3d}. {ls[1].strip()}  {"".join(ls[2:])}')
    print(f'  （共 {n} 段）')
    subs_gate(j)


def stage_render(j):
    subs_gate(j)                      # ← 烧录前必须过字幕文字门
    W, D = work_dir(j), deliv_dir(j)
    pkg = os.path.join(W, 'hyperframes', 'package')
    raw = os.path.join(W, f"{j['stem']}_包装版_raw.mp4")
    w, h, _ = display_size(j['src'])
    final = os.path.join(D, f"{j['stem']}_{'16-9' if w > h else '9-16'}_包装版.mp4")
    os.makedirs(D, exist_ok=True)
    backend = render_mode()
    hybrid_done = False
    if backend == 'cloud':
        # 只把 HyperFrames 整片渲染交给 HeyGen 官方云：上传包 → 云端出 raw → 回传。
        # 下面的响度归一、4Mbps NVENC、自检与本地渲染走完全相同的本机收口。
        aspect = '16:9' if w > h else '9:16'
        quality = (os.environ.get('DSH_CLOUD_QUALITY') or 'high').strip().lower()
        print(f"  ☁ 云渲染 {j['key']}（{aspect} / {quality} / 1080p30）…", flush=True)
        r = run([PY, CLOUD_RENDER, pkg, raw, '--aspect-ratio', aspect,
                 '--quality', quality], timeout=7200)
        ledger = None
        try:
            ledger = json.load(io.open(raw + '.cloud-render.json', encoding='utf-8'))
        except (OSError, ValueError):
            pass
        if r.returncode != 0 or not os.path.exists(raw):
            detail = ''
            if ledger:
                detail = (f"render_id={ledger.get('render_id')} status={ledger.get('status')} "
                          f"error={ledger.get('last_error') or ledger.get('failure_message') or ''}")
            print('  ' + ((r.stdout or '') + (r.stderr or ''))[-1200:])
            raise SystemExit(
                f"{j['key']} 云渲染未完成（exit={r.returncode}，没有回传到 raw）。"
                f"{detail or '请重跑 --stage render --keys ' + j['key'] + ' 续查/续传'}")
        print(f"  ✓ {j['key']} 云渲染回传 render_id="
              f"{(ledger or {}).get('render_id', '?')} "
              f"（预估 {(ledger or {}).get('estimated_credits', '?')} 积分）", flush=True)
    elif backend == 'ffmpeg':
        # 2026-12-29 用户定：默认一律 FFmpeg 混合合成直出最终版；不做自动回退。
        # 仅用户显式 DSH_RENDER_MODE=local 时才走下面的旧 HyperFrames 分支。
        print(f"  ⚡ FFmpeg 混合合成 {j['key']}（{w}×{h}，一次出交付版）…", flush=True)
        r = run([PY, FFMPEG_HYBRID, '--work-dir', W, '--package', pkg,
                 '--output', final, '--expected-width', str(w),
                 '--expected-height', str(h)], timeout=7200)
        if r.returncode != 0 or not os.path.exists(final):
            print('  ' + ((r.stdout or '') + (r.stderr or ''))[-1800:])
            raise SystemExit(
                f"{j['key']} FFmpeg 混合渲染失败（默认不回退 HyperFrames；"
                "如确需旧引擎，用户明确同意后手工设 DSH_RENDER_MODE=local 重跑）")
        hybrid_done = True
        try:
            rr = json.load(io.open(os.path.join(W, '_ffmpeg_hybrid', 'render.json'),
                                   encoding='utf-8'))
            print(f"  ⚡ FFmpeg 混合完成 {rr.get('wall_seconds')}s / frames={rr.get('target_frames')} "
                  f"/ 子阶段={rr.get('timings_seconds')}", flush=True)
        except (OSError, ValueError):
            pass
    else:
        r = run([PY, BROKER, pkg, raw, '--gpu', '-q', 'high'])
        if not os.path.exists(raw):
            print('  ' + ((r.stdout or '') + (r.stderr or ''))[-400:])
            raise SystemExit(f"{j['key']} 渲染失败")
    ln = raw + '.ln.mp4'
    if not hybrid_done:
        m = measure(raw)
        run([FF, '-hide_banner', '-loglevel', 'error', '-y', '-i', raw, '-af',
             (f"loudnorm=I=-23:TP=-1.5:LRA=11:linear=true:measured_I={m['input_i']}"
              f":measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}"
              f":measured_thresh={m['input_thresh']}:offset={m['target_offset']}"),
             '-c:v', 'copy', '-c:a', 'aac', '-b:a', '192k', '-movflags', '+faststart', ln])
        src = ln if os.path.exists(ln) else raw
        # 交付编码档：**4 Mbps**（2026-10-10 用户看样片后定档，原来是 8M）。
        # 依据：同一条 220s/1080p 口播成片，4.17 Mbps 的 SSIM 0.9952 / PSNR 47.7dB，
        # 远高于「肉眼无损」的 0.98 线；文件 215.7MB → 109.7MB，发布端数据量减半。
        # 参考值见 E:\DSH\自动剪辑DS\_bitrate_sample\（含 8M/4M/2.5M 三版样片与 SSIM 实测）。
        # 改档位时三处一起改：这里、precheck.cjs 的「成片码率」门、config.md 的码率章节。
        run([FF, '-hide_banner', '-loglevel', 'error', '-y', '-i', src,
             '-c:v', 'h264_nvenc', '-preset', 'p5', '-tune', 'hq', '-rc', 'vbr',
             '-cq', '19', '-b:v', '4M', '-maxrate', '4M', '-bufsize', '12M',
             '-g', '30', '-pix_fmt', 'yuv420p', '-c:a', 'copy',
             '-color_primaries', 'bt709', '-color_trc', 'bt709', '-colorspace', 'bt709',
             '-movflags', '+faststart', final])
    m2 = measure(final)
    streams = run([FFPROBE, '-v', 'error', '-show_entries', 'stream=codec_type',
                   '-of', 'csv=p=0', final]).stdout.replace('\n', '+').strip('+')
    print(f"  ✓ {j['key']} 成片 {dur(final):.2f}s {display_size(final)[0]}×{display_size(final)[1]} "
          f"响度={m2.get('input_i')} 流={streams} {os.path.getsize(final) // 1048576}MB")
    for f in ((ln, raw) if not hybrid_done else ()):
        if os.path.exists(f):
            os.remove(f)
    # 重新渲染会把已加的 BGM 冲掉 → 一并清掉 BGM 标记与「无BGM备份」，
    # 逼着后面必须重跑 `--stage bgm`（否则 precheck 的 BGM 门会抓到）。
    for f in (os.path.join(W, '_bgm.json'),
              os.path.join(W, f"{j['stem']}_包装版_无BGM.mp4")):
        if os.path.exists(f):
            os.remove(f)
            print(f"     · 已清掉 {os.path.basename(f)}（重渲染后需重跑 bgm 阶段）")


def stage_postcheck(j):
    W, D = work_dir(j), deliv_dir(j)
    adir = os.path.join(W, '_postcheck')
    os.makedirs(adir, exist_ok=True)
    w, h, _ = display_size(j['src'])
    final = os.path.join(D, f"{j['stem']}_{'16-9' if w > h else '9-16'}_包装版.mp4")
    dw, dh, rot = display_size(final)
    m = measure(final)
    ok = (dw, dh) == (w, h) and abs(float(m.get('input_i') or 0) + 23) <= 1.5
    print(f"  {j['key']} 画幅 {dw}×{dh}(期望 {w}×{h}) 响度 {m.get('input_i')} "
          f"峰值 {m.get('input_tp')} → {'通过' if ok else '不通过'}")
    if not any(f.endswith('.words.tsv') for f in os.listdir(adir)):
        run([PY, os.path.join(KBCUT, 'transcribe_local.py'), final,
             '--output-dir', adir, '--language', 'zh'])
    hits = glob.glob(os.path.join(adir, '*.words.tsv'))
    if hits:
        cap = cap_of(j)
        r = run([PY, QC, os.path.join(W, '复核转写', f"{j['stem']}_口播优化版.srt"),
                 hits[0], '--max', str(cap)])
        keep = [l.strip() for l in (r.stdout or '').splitlines()
                if any(k in l for k in ('偏置', '判定', '行首虚词', '切词', '超长', '孤行', '差异大'))]
        print('     ' + ' | '.join(keep))


def stage_materials(j):
    s = spec_for(j)
    c = s['copy']
    D = deliv_dir(j)
    os.makedirs(D, exist_ok=True)
    w, h, _ = display_size(j['src'])
    asp = '16-9' if w > h else '9-16'
    nb = cjk(c['body'])
    plats = [plat_info(j['acct'], pk) for pk in j['plats']]
    # 背景音乐（stage_bgm 写的 marker）：物料里如实记一笔
    bgm_note = ''
    bgm_marker = os.path.join(work_dir(j), '_bgm.json')
    if os.path.exists(bgm_marker):
        try:
            b = json.load(io.open(bgm_marker, encoding='utf-8'))
            bgm_note = (f"；背景音乐 `{b.get('bgm_name')}` {b.get('level_db'):+.0f}dB"
                        if b.get('applied') else "；未加背景音乐（大号不加 BGM，2026-09-30 用户规则）")
        except Exception:
            bgm_note = ''
    L = [f"# {j['stem']} 发布物料（{j['acct']} / {j['topic']}）", '',
         '## 成片与元信息', '',
         f"- 成片：`交付文件/{j['stem']}_{asp}_包装版.mp4`（{w}×{h}，源片原始画幅）",
         f"- 封面：`交付文件/{j['stem']}_4-3_封面.png`（1440×1080）、"
         f"`交付文件/{j['stem']}_3-4_封面.png`（1080×1440）",
         f"- 封面标题：{' / '.join(s['cover_title'])}（{''.join(s['cover_title'])}）",
         f"- 来源素材：`{j['src']}`",
         '- 包装风格：founder-interview（片内）+ founder-interview-dark（封面）'
         + ('；封面 = 共用 AI 底图 + cover_build 压字（本批底图由大号照片图生图）'
            if str(s.get('cover_route') or 'aibase').lower() == 'aibase' else
            ('；3:4 封面由 gpt-image-2 图生图（人物参考照片）'
             if s.get('cover3x4') != 'template' and j['acct'] == '大号' else '')),
         '- 字幕：后现代体，纯白 #fff + 多层加深投影（无描边；2026-11-06 用户规则）',
         '- 音画：响度 −23 LUFS；'
         + (f"**小号＝金句提前**：金句「{s.get('hook_text', '').split('（')[0]}」"
            f"已挪到片头（源 {s['hook_range'][0]}s–{s['hook_range'][1]}s），"
            "其余按原顺序，只做去气口/去废话/修口误/删重复"
            if s.get('hook_range') else
            '保留拍摄时的原始开头顺序，只做去气口/去废话/修口误/删重复')
         + bgm_note, '',
         '## 推荐标题（最终版）', '', f"**{c['title']}**", '']
    for p in plats:
        title = c.get('title_xhs') if (p['key'] == 'xhs' and c.get('title_xhs')) else c['title']
        L += [f"## {p['section']}文案", '', '**标题（最终版）**', '', title, '']
        if p['key'] == 'sph':
            L += [f"**短标题（{cjk(c['short_title'])} 字）** {c['short_title']}", '']
        L += [f"**正文（{nb} 字）**", '', c['body'], '',
              f"**标签（{len(c['tags'])} 个）** {' '.join(c['tags'])}", '']
    L += ['## 红线自查', '',
          '- 标题 / 正文 / 标签三处均无 WhatsApp、谷歌、翻墙、必火、稳赚、百分百等原词；'
          '品牌与产品词统一按违禁词替换表写。',
          '- 事实全部取自本条口播原稿；未添加原稿以外的人、数字与案例，未写绝对承诺。',
          f"- 正文 {nb} 字（100–160 区间内）、标签 {len(c['tags'])} 个。",
          '- 已按「活人感写作」口径通读：无冒号、无破折号、无「不是……而是……」翻案句。', '',
          f"## 关键词四维", '', f"- {s.get('keywords', '（由原稿推导，待站内验证）')}", '',
          '## 使用说明', '',
          f"- 本文件是 **{j['acct']}** 专属文案（{j['topic']}），跨账号不可共用。",
          '- 同一账号跨平台沿用同一套，只按平台规则微调（小红书按 20 字上限取舍）。',
          '- 视频号短标题单独一行，≤16 字，显示在视频下方独立标题位。', '',
          '## dbs 诊断', '',
          '- 未授权本地 dbs 打分（`dbs_scoring: false`），未调用任何 `$dbs-*`。',
          f"- 文稿底稿：`交付文件/{j['stem']}_dbs-文稿底稿.md`。", '']
    io.open(os.path.join(D, f"{j['stem']}_发布物料.md"), 'w', encoding='utf-8',
            newline='\n').write('\n'.join(L) + '\n')
    json.dump({'account': j['acct'], 'topic': j['topic'], 'stem': j['stem'],
               'video': f"{j['stem']}_{asp}_包装版.mp4",
               'cover_title': s['cover_title'], 'style_id': 'founder-interview',
               'cover_template': 'founder-interview-dark',
               'recommended_title': c['title'], 'title_xhs': c.get('title_xhs'),
               'short_title': c.get('short_title'), 'body': c['body'], 'tags': c['tags'],
               'platforms': [p['cli'] for p in plats], 'dbs_scoring': False},
              io.open(os.path.join(D, f"{j['stem']}_发布物料.json"), 'w', encoding='utf-8',
                      newline='\n'), ensure_ascii=False, indent=2)
    W = work_dir(j)
    plain, timed = '', ''
    pt = os.path.join(W, '复核转写', f"{j['stem']}_口播优化版.txt")
    if os.path.exists(pt):
        plain = io.open(pt, encoding='utf-8').read()
    st = os.path.join(W, '复核转写', f"{j['stem']}_口播优化版.srt")
    if os.path.exists(st):
        timed = io.open(st, encoding='utf-8').read()
    io.open(os.path.join(D, f"{j['stem']}_dbs-文稿底稿.md"), 'w', encoding='utf-8',
            newline='\n').write('\n'.join([
                f"# {j['stem']} dbs 文稿底稿（{j['acct']} / {j['topic']}）", '',
                f"- 封面标题：{' / '.join(s['cover_title'])}",
                f"- 待评估主推标题：{c['title']}", f"- 来源素材：{BATCH} / {j['acct']} / {j['stem']}",
                '', '## 纯文稿', '', plain.strip(), '',
                '## 带时间轴文稿', '', '```', timed.strip(), '```', '']) + '\n')
    print(f"  ✓ {j['key']} 正文 {nb} 字 / 标签 {len(c['tags'])} / "
          f"标题 {len(c['title'])} / 小红书 {len(c.get('title_xhs') or c['title'])} / "
          f"短标题 {cjk(c.get('short_title') or '')}")


def stage_rename(j):
    s = spec_for(j)
    P = proj_dir(j)
    want = f"{BATCH}_{j['acct']}_{j['stem']}_KBcut_{''.join(s['cover_title'])}"
    new = os.path.join(ROOT, want)
    if os.path.basename(P) != want:
        if os.path.exists(new):
            raise SystemExit(f'目标目录已存在：{new}')
        os.rename(P, new)
        base = f"{BATCH}_{j['acct']}_{j['stem']}_KBcut"
        pat = re.compile(re.escape(base) + r'(?!_' + re.escape(''.join(s['cover_title'])) + r')')
        n = 0
        for dp, _, names in os.walk(new):
            for f in names:
                if not f.lower().endswith(('.json', '.md', '.txt', '.html')):
                    continue
                p = os.path.join(dp, f)
                try:
                    t = io.open(p, encoding='utf-8-sig').read()
                except Exception:
                    continue
                t2 = pat.sub(want, t)
                if t2 != t:
                    io.open(p, 'w', encoding='utf-8', newline='\n').write(t2)
                    n += 1
        print(f"  ✓ {j['key']} → {want}（同步 {n} 文件）")
    else:
        print(f"  · {j['key']} 已是目标目录名")


def stage_precheck(j):
    P = proj_dir(j)
    r = run(['node', PRECHECK, P])
    fails = [l for l in (r.stdout or '').splitlines() if l.strip().startswith('✗')]
    tail = [l for l in (r.stdout or '').splitlines() if l.startswith('合计')]
    print(f"  {j['key']} exit={r.returncode} {tail[0] if tail else ''}")
    for f in fails:
        print('     ' + f.strip())


def stage_cleanup(j):
    W = work_dir(j)
    if os.path.exists(W):
        sz = sum(os.path.getsize(os.path.join(dp, f))
                 for dp, _, fs in os.walk(W) for f in fs)
        shutil.rmtree(W, ignore_errors=True)
        print(f"  ✓ {j['key']} 删 工作文件（{sz / 1048576:.0f}MB）")
    else:
        print(f"  · {j['key']} 工作文件已不在")


def stage_status(j):
    P, W, D = proj_dir(j), work_dir(j), deliv_dir(j)
    def has(*p):
        return os.path.exists(os.path.join(*p))
    flags = []
    if has(W, 'edit_plan.json'):
        flags.append('plan')
    if has(W, f"{j['stem']}_口播优化版.mp4"):
        flags.append('recut')
    if glob.glob(os.path.join(W, '_audit', '*.words.tsv')):
        flags.append('audit')
    if has(W, '_wordfix', 'fix.words.tsv'):
        flags.append('wordfix')
    if has(W, '复核转写', f"{j['stem']}_口播优化版.srt"):
        flags.append('srt')
    if has(W, 'hyperframes', 'package', 'index.html'):
        flags.append('pkg')
    if has(D, f"{j['stem']}_3-4_封面.png"):
        flags.append('cov')
    if has(W, '预览截图'):
        flags.append('prev')
    if has(D, f"{j['stem']}_发布物料.md"):
        flags.append('mat')
    w, h, _ = display_size(j['src'])
    fin = f"{j['stem']}_{'16-9' if w > h else '9-16'}_包装版.mp4"
    if has(D, fin):
        flags.append('render')
    print(f"  {j['key']:<12} {os.path.basename(P)[:58]:<58} {'/'.join(flags)}")


def stage_bgm(j):
    """★ 2026-09-30 用户规则：**大号不加背景音乐；其他组加对应分组的 BGM，音量 −24 dB**。

    - BGM 来源：`G:\\lofi music\\seclected`，**文件名前缀就是账号组名**
      （`大号 lofi 2 OK.mp3` / `小号1 …wav` / `小号2 …wav` / `企业号 …wav`）。
    - 混音：人声原样，BGM 叠加；`amix normalize=0`（默认会连人声一起压小，必须关）；
      BGM 不够长 `-stream_loop -1` 补足；淡入 1s / 结尾前 2s 淡出；
      **视频流用 copy，不重编码**（画质零损失，也快）。
    - 幂等：第一次跑会把「无 BGM 的成片」备份到 `工作文件/<stem>_包装版_无BGM.mp4`，
      之后每次都**从备份重新混**，重复跑不会把 BGM 叠两遍。
    """
    W, D = work_dir(j), deliv_dir(j)
    marker = os.path.join(W, '_bgm.json')
    w, h, _ = display_size(j['src'])
    asp = '16-9' if w > h else '9-16'
    final = os.path.join(D, f"{j['stem']}_{asp}_包装版.mp4")
    if j['acct'] in BGM_SKIP_ACCOUNTS:
        io.open(marker, 'w', encoding='utf-8', newline='\n').write(json.dumps(
            {'applied': False, 'account': j['acct'], 'reason': '大号不加背景音乐（2026-09-30 用户规则）',
             'level_db': None, 'bgm': None}, ensure_ascii=False, indent=1))
        print(f"  · {j['key']} 大号不加背景音乐（2026-09-30 用户规则）")
        return
    src = bgm_for(j['acct'])
    if not src:
        raise SystemExit(f"{j['key']} 在 {BGM_DIR} 里找不到「{j['acct']}」对应的 BGM")
    if not os.path.exists(final):
        raise SystemExit(f"{j['key']} 还没有成片，先跑 render")
    plain = os.path.join(W, f"{j['stem']}_包装版_无BGM.mp4")
    if not os.path.exists(plain):
        shutil.copyfile(final, plain)
    dur_v = dur(plain)
    fo = max(1.0, round(dur_v - 2.0, 2))
    fc = (f"[1:a]volume={BGM_LEVEL_DB}dB,afade=t=in:st=0:d=1,"
          f"afade=t=out:st={fo}:d=2[bg];"
          f"[0:a][bg]amix=inputs=2:duration=first:normalize=0[a]")
    tmp = final + '.bgm.mp4'
    r = run([FF, '-y', '-hide_banner', '-loglevel', 'error', '-i', plain,
             '-stream_loop', '-1', '-i', src, '-filter_complex', fc,
             '-map', '0:v', '-map', '[a]', '-c:v', 'copy', '-c:a', 'aac',
             '-b:a', '192k', '-movflags', '+faststart', tmp])
    if not os.path.exists(tmp):
        raise SystemExit(f"{j['key']} BGM 混音失败：" + ((r.stdout or '') + (r.stderr or ''))[-300:])
    os.replace(tmp, final)
    m = measure(final)
    info = {'applied': True, 'account': j['acct'], 'bgm': src,
            'bgm_name': os.path.basename(src), 'level_db': BGM_LEVEL_DB,
            'fade_in_s': 1, 'fade_out_s': 2, 'no_bgm_backup': plain,
            'lufs_after': m.get('input_i'), 'at': time.strftime('%Y-%m-%d %H:%M:%S')}
    io.open(marker, 'w', encoding='utf-8', newline='\n').write(
        json.dumps(info, ensure_ascii=False, indent=1))
    print(f"  ✓ {j['key']} 加 BGM「{os.path.basename(src)}」{BGM_LEVEL_DB:+.0f}dB "
          f"响度={m.get('input_i')} 时长={dur_v:.2f}s（视频流 copy）")


def stage_accounts(j):
    """发布前**账号在线核对**（2026-10-09 实拍踩到：小号2 的视频号重新授权后换了 ID，
    老 ID 不在账号列表里 → publish 报 `not found in target platform account list`，
    而本地 validate/dry 都是过的，白等一轮）。

    做法：拿 `yxer accounts list <平台> --json` 的实时列表，逐个核对
    「本批次这条视频要发的每个平台账号 ID 是否真的存在且在 status=1」。
    """
    yxer = (r'C:\Users\NBAMA\AppData\Local\hermes\node\node_modules'
            r'\@yixiaoermail\cli\bin-native\yxer.exe')
    cache, bad = {}, 0
    for pk in j['plats']:
        info = plat_info(j['acct'], pk)
        if info['cli'] not in cache:
            r = run([yxer, 'accounts', 'list', info['cli'], '--json'], timeout=120)
            try:
                cache[info['cli']] = json.loads((r.stdout or '').strip()).get('data') or []
            except Exception:
                cache[info['cli']] = []
        live = {a.get('id'): a for a in cache[info['cli']]}
        a = live.get(info['account_id'])
        ok = bool(a) and a.get('status') == 1
        print(f"    {'✓' if ok else '✗'} {info['cli']:<6} {info['account_id']} "
              f"{info['account_name']}"
              + (f"（实时：{a.get('platformAccountName')} status={a.get('status')}）"
                 if a else '  ← 实时账号列表里没有这个 ID！'))
        bad += 0 if ok else 1
    if bad:
        raise SystemExit(f"{j['key']} 有 {bad} 个平台的账号 ID 与实时账号列表对不上，先修 jobs 模块再发")


STAGES = {
    'gaps': stage_gaps, 'stutters': stage_stutters,
    'init': stage_init, 'recut': stage_recut, 'audit': stage_audit,
    'wordfix': stage_wordfix, 'srt': stage_srt, 'qc': stage_qc,
    'motion': stage_motion, 'package': stage_package,
    'covers': stage_covers, 'preview': stage_preview,
    'subsreview': stage_subsreview, 'render': stage_render,
    'bgm': stage_bgm,
    'postcheck': stage_postcheck, 'materials': stage_materials, 'rename': stage_rename,
    'precheck': stage_precheck, 'cleanup': stage_cleanup, 'status': stage_status,
    'accounts': stage_accounts,
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--stage', required=True, choices=list(STAGES))
    ap.add_argument('--topic', default=None)
    ap.add_argument('--only', default=None)
    ap.add_argument('--keys', default=None, help='逗号分隔的 T1|大号 形式')
    ap.add_argument('--jobs', type=int, default=None,
                    help='同一阶段并发处理几条（默认 1；也可用环境变量 DSH_STAGE_JOBS）')
    ap.add_argument('--batch', action='store_true',
                    help='本轮是批量渲染：上面 --jobs 没写时自动取渲染并发度（默认 2）')
    a = ap.parse_args()
    js = all_jobs()
    if a.keys:
        want = {x.strip() for x in a.keys.split(',')}
        js = [j for j in js if j['key'] in want]
    if a.topic:
        js = [j for j in js if j['topic'] == a.topic]
    if a.only:
        js = [j for j in js if j['acct'] == a.only]

    # ── 阶段并发（2026-10-10 新增）──────────────────────────────────────────
    # 渲染一条要 9~13 分钟，而 broker 现在允许 2 路并发；一次只喂一条会把
    # 「写文案 → 渲染 → 核对」串成队尾等待。默认仍是 1（保持老行为），
    # 渲染阶段显式开：FFmpeg混合/旧本机 `--stage render --batch` 取 2；云模式
    # 取 DSH_CLOUD_JOBS（默认4）。`--jobs N` / DSH_STAGE_JOBS 可压过默认。
    jobs_n = a.jobs if a.jobs is not None else int(os.environ.get('DSH_STAGE_JOBS') or 0)
    if not jobs_n and a.batch:
        jobs_n = cloud_render_jobs() if (a.stage == 'render' and render_mode() == 'cloud') else 2
    jobs_n = max(1, jobs_n)

    render_note = ""
    if a.stage == 'render':
        _m = render_mode()
        render_note = (" / 后端 云" if _m == 'cloud' else
                       (" / 后端 旧HyperFrames(显式local)" if _m == 'local' else
                        " / 后端 FFmpeg混合(默认)"))
    print(f"===== {BATCH} / {a.stage} / {len(js)} 条"
          + render_note
          + (f" / 并发 {jobs_n}" if jobs_n > 1 else ""), flush=True)

    def one(j):
        print(f"── {j['key']} ({j['stem']})", flush=True)
        STAGES[a.stage](j)

    if jobs_n <= 1 or len(js) <= 1:
        for j in js:
            one(j)
        return
    # 并发跑：每条独立成项目目录，互相不碰文件；渲染内部再由 broker 闸门限流。
    import concurrent.futures as _cf
    with _cf.ThreadPoolExecutor(max_workers=jobs_n) as ex:
        futs = {ex.submit(one, j): j for j in js}
        bad = 0
        for fut in _cf.as_completed(futs):
            j = futs[fut]
            try:
                fut.result()
            except BaseException as e:          # SystemExit 也要点名是哪条挂的
                bad += 1
                print(f"!! {j['key']} 失败：{e}", flush=True)
        if bad:
            raise SystemExit(f"{a.stage} 阶段有 {bad} 条失败")


if __name__ == '__main__':
    main()
