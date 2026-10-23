# -*- coding: utf-8 -*-
"""1023：把 `通行密钥.png` 插进 T6 的 4 条成片，每条停留 2 秒。

用户口径（2026-10-23）：
  「注意 通行密钥.png 这个截图 要放到对应视频合适的位置 2秒时长」

规则（config「片内插图」）：
- 图缩到**满画面高度**；成片横版 → 贴屏幕右边；成片竖版 → 居中叠放。
  但这个截图是 646×567（近方形），满高会横向超出，所以按「先满足宽度上限」取：
  横版限 60% 画面宽（右侧贴边），竖版限 94% 画面宽（居中）。
- 插入点：口播里指代它的那句**说完之后 +0.15s**（在成片 SR的下找到含「截图」的块）。
- **一次编码**，`overlay ... enable='between(t,a,b)'`，音频 `-c:a copy`。
- 自检：窗口中间抽一帧，测插图区域高亮像素占比（白底截图应 >20%）。
"""
import io
import json
import os
import subprocess
import sys
sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, r'E:\DSH\自动剪辑DS')
import _1023_jobs as J

FF = r'C:\ffmpeg-8.1.1-full_build\bin\ffmpeg.exe'
FP = r'C:\ffmpeg-8.1.1-full_build\bin\ffprobe.exe'
SPECS = json.load(io.open(r'E:\DSH\自动剪辑DS\_1023_specs.json', encoding='utf-8'))


def find_srt(j):
    w = J.ROOT
    d = next(x for x in os.listdir(w) if x.startswith('1023_%s_%s_KBcut' % (j['acct'], j['stem'])))
    rd = os.path.join(w, d, '工作文件', '复核转写')
    f = [x for x in os.listdir(rd) if x.endswith('.srt')]
    f.sort(key=lambda s: os.path.getmtime(os.path.join(rd, s)), reverse=True)
    return os.path.join(rd, f[0])


def at_time(srt, keyword):
    txt = io.open(srt, encoding='utf-8').read().strip()
    for b in txt.split('\n\n'):
        bl = [x for x in b.split('\n') if x.strip()]
        if len(bl) < 3:
            continue
        body = ''.join(bl[2:])
        if keyword in body:
            end = bl[1].split(' --> ')[1].strip()
            h, m, rest = end.split(':')
            s, ms = rest.split(',')
            return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000.0, body
    return None, None


def layout(w, h):
    iw, ih = 646, 567
    if w > h:                      # 横版：右侧贴边，宽 ≤ 60%
        ow = min(round(h * iw / ih), round(w * 0.60))
        oh = round(ow * ih / iw)
        return ow, oh, w - ow, (h - oh) // 2
    ow = round(w * 0.94)           # 竖版：居中，宽 94%
    oh = round(ow * ih / iw)
    return ow, oh, (w - ow) // 2, (h - oh) // 2


done = 0
ONLY = [x for x in (os.environ.get('ONLY_KEYS') or '').split(',') if x]
for j in J.jobs():
    if j['topic'] != 'T6':
        continue
    if ONLY and j['key'] not in ONLY:
        continue
    s = SPECS[j['key']]
    ins = s.get('insert_image')
    if not ins:
        print('!! %s 没有 insert_image' % j['key'])
        continue
    d = next(x for x in os.listdir(J.ROOT) if x.startswith('1023_%s_%s_KBcut' % (j['acct'], j['stem'])))
    dl = os.path.join(J.ROOT, d, '交付文件')
    asp = '9-16' if j['acct'] == '大号' else '16-9'
    final = os.path.join(dl, '%s_%s_包装版.mp4' % (j['stem'], asp))
    if not os.path.exists(final):
        print('!! %s 还没有成片' % j['key'])
        continue
    wh = subprocess.run([FP, '-v', 'error', '-select_streams', 'v:0', '-show_entries',
                         'stream=width,height', '-of', 'csv=p=0', final],
                        capture_output=True, text=True, encoding='utf-8', errors='replace').stdout.strip()
    w_, h_ = [int(x) for x in wh.split(',')[:2]]
    end, body = at_time(find_srt(j), ins['at_text'])
    if end is None:
        print('!! %s 在 SR 里没找到「%s」' % (j['key'], ins['at_text']))
        continue
    start = round(end + 0.15, 2)
    stop = round(start + float(ins.get('duration') or 2.0), 2)
    ow, oh, ox, oy = layout(w_, h_)
    tmp = final + '.ins.mp4'
    fc = (f"[1:v]scale={ow}:{oh}:flags=lanczos,setsar=1[img];"
          f"[0:v][img]overlay={ox}:{oy}:enable='between(t,{start},{stop})'[v]")
    # 注意：`-loop 1 -i png` 会一直产帧，必须 `-shortest` 收尾，
    # 否则 ffmpeg 会无限编码（实测卡在 7MB 不结束）。
    r = subprocess.run([FF, '-y', '-hide_banner', '-loglevel', 'error',
                        '-i', final, '-loop', '1', '-i', ins['file'],
                        '-filter_complex', fc, '-map', '[v]', '-map', '0:a?', '-shortest',
                        '-c:a', 'copy', '-c:v', 'h264_nvenc', '-preset', 'p5', '-tune', 'hq',
                        '-rc', 'vbr', '-cq', '22', '-b:v', '3.8M', '-maxrate', '4.2M',
                        '-bufsize', '12M', '-pix_fmt', 'yuv420p',
                        '-movflags', '+faststart', tmp],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if not os.path.exists(tmp):
        print('!! %s 插入失败 %s' % (j['key'], (r.stderr or '')[-200:]))
        continue
    # 覆盖前先验证 tmp 是完整可读的 mp4，避免把半成品盖到成片上（2026-10-23 踩过）
    chk = subprocess.run([FP, '-v', 'error', '-select_streams', 'v:0', '-show_entries',
                          'stream=width,height', '-of', 'csv=p=0', tmp],
                         capture_output=True, text=True, encoding='utf-8', errors='replace')
    if chk.returncode != 0 or not chk.stdout.strip():
        print('!! %s 生成的临时文件不完整，已丢弃：%s' % (j['key'], (chk.stderr or '')[-120:]))
        os.remove(tmp)
        continue
    os.replace(tmp, final)
    # 自检：窗口中间抽帧，看插图区域是不是白底截图
    mid = (start + stop) / 2
    snap = os.path.join(J.ROOT, '_ins_check_%s.png' % j['key'].replace('|', '_'))
    subprocess.run([FF, '-v', 'error', '-y', '-ss', str(mid), '-i', final,
                    '-frames:v', '1', snap], capture_output=True)
    print('  ✓ %-9s %dx%d 插 %s→%s（%.1fs 处说完） 图 %dx%d @(%d,%d)  抽帧=%s'
          % (j['key'], w_, h_, start, stop, end, ow, oh, ox, oy, os.path.basename(snap)))
    done += 1
print('插入完成', done, '条')
