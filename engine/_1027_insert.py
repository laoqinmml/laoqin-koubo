# -*- coding: utf-8 -*-
"""1027：把两张粉丝截图插进 T1「外贸不是你翻身的救命稻草」的各账号成片，一张 2 秒。

用户口径（2026-10-27）：
  「里面有两张截图 放在讲翻身话题的时候 引用 放在合适的位置，一张图2秒」

口播在片子里明说「那你可以看一下这两张截图啊」→ 插入点就取这句**说完 +0.15s**，
两张图背靠背连续放（A 2.0s → B 2.0s），合计 4 秒，正好接住他后面「年纪跟我一样、几十个外债」那段。

布局（两张都是竖图 0.62 / 0.69）：
- 16:9 成片：按「满画面高度」放，宽度自然 ≈34%~39%，水平居中；
- 9:16 成片：满高会超出宽度 → 按 94% 画面宽封顶，水平+垂直居中。
一次编码，`overlay=enable='between(t,a,b)'` 两个图层串联，音频 copy，码率压到 3.8M（≤4.6 上限）。
"""
import io
import json
import os
import subprocess
import sys
sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, r'E:\DSH\自动剪辑DS')
import _1027_jobs as J

FF = r'C:\ffmpeg-8.1.1-full_build\bin\ffmpeg.exe'
FP = r'C:\ffmpeg-8.1.1-full_build\bin\ffprobe.exe'
SPECS = json.load(io.open(r'E:\DSH\自动剪辑DS\_1027_specs.json', encoding='utf-8'))
ONLY = [x for x in (os.environ.get('ONLY_KEYS') or '').split(',') if x]


def find_srt(j):
    d = next(x for x in os.listdir(J.ROOT) if x.startswith('1027_%s_%s_KBcut' % (j['acct'], j['stem'])))
    rd = os.path.join(J.ROOT, d, '工作文件', '复核转写')
    fs = [x for x in os.listdir(rd) if x.endswith('.srt')]
    fs.sort(key=lambda s: os.path.getmtime(os.path.join(rd, s)), reverse=True)
    return os.path.join(rd, fs[0])


def anchor_end(srt, keyword):
    txt = io.open(srt, encoding='utf-8').read().strip()
    for b in txt.split('\n\n'):
        bl = [x for x in b.split('\n') if x.strip()]
        if len(bl) < 3:
            continue
        if keyword in ''.join(bl[2:]):
            end = bl[1].split(' --> ')[1].strip()
            h, m, rest = end.split(':')
            s, ms = rest.split(',')
            return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000.0, ''.join(bl[2:])
    return None, None


def fit(iw, ih, W, H):
    """按 config「片内插图」：横版成片 → 满高贴**右边**（不盖人物与字幕）；
    竖版成片 → 满高**居中**叠放（宽度超了就按 94% 画面宽封顶）。"""
    mw, mh = W * 0.94, H * 0.98
    s = min(mw / iw, mh / ih)
    ow, oh = int(round(iw * s)), int(round(ih * s))
    if W > H:                      # 横版：贴右
        return ow, oh, W - ow, (H - oh) // 2
    return ow, oh, (W - ow) // 2, (H - oh) // 2


done = 0
for j in J.jobs():
    s = SPECS.get(j['key'], {})
    imgs = s.get('insert_images')
    if not imgs:
        continue
    if ONLY and j['key'] not in ONLY:
        continue
    d = next(x for x in os.listdir(J.ROOT) if x.startswith('1027_%s_%s_KBcut' % (j['acct'], j['stem'])))
    dl = os.path.join(J.ROOT, d, '交付文件')
    asp = '9-16' if j['acct'] == '大号' else '16-9'
    final = os.path.join(dl, '%s_%s_包装版.mp4' % (j['stem'], asp))
    if not os.path.exists(final):
        print('!! %s 还没有成片' % j['key'])
        continue
    wh = subprocess.run([FP, '-v', 'error', '-select_streams', 'v:0', '-show_entries',
                         'stream=width,height', '-of', 'csv=p=0', final],
                        capture_output=True, text=True, encoding='utf-8', errors='replace').stdout.strip()
    W, H = [int(x) for x in wh.split(',')[:2]]
    end, body = anchor_end(find_srt(j), s.get('insert_at') or '截图')
    if end is None:
        print('!! %s 在 SRT 里找不到锚点「%s」' % (j['key'], s.get('insert_at')))
        continue

    t = round(end + 0.15, 2)
    windows, args, fc = [], [], []
    for k, im in enumerate(imgs):
        iw, ih = 0, 0
        pr = subprocess.run([FP, '-v', 'error', '-select_streams', 'v:0', '-show_entries',
                             'stream=width,height', '-of', 'csv=p=0', im['file']],
                            capture_output=True, text=True, encoding='utf-8').stdout.strip()
        iw, ih = [int(x) for x in pr.split(',')[:2]]
        ow, oh, ox, oy = fit(iw, ih, W, H)
        dur = float(im.get('duration') or 2.0)
        a, b = round(t, 2), round(t + dur, 2)
        windows.append((im['file'], a, b, ow, oh, ox, oy))
        args += ['-loop', '1', '-i', im['file']]
        lbl = 'v%d' % k
        prev = '0:v' if k == 0 else 'v%d' % (k - 1)
        fc.append('[%d:v]scale=%d:%d:flags=lanczos,setsar=1[img%d]' % (k + 1, ow, oh, k))
        fc.append('[%s][img%d]overlay=%d:%d:enable=\'between(t,%s,%s)\'[%s]'
                  % (prev, k, ox, oy, a, b, lbl))
        t = b

    tmp = final + '.ins.mp4'
    r = subprocess.run([FF, '-y', '-hide_banner', '-loglevel', 'error', '-i', final] + args +
                       ['-filter_complex', ';'.join(fc), '-map', '[v%d]' % (len(imgs) - 1),
                        '-map', '0:a?', '-shortest', '-c:a', 'copy',
                        '-c:v', 'h264_nvenc', '-preset', 'p5', '-tune', 'hq',
                        '-rc', 'vbr', '-cq', '22', '-b:v', '3.8M', '-maxrate', '4.2M',
                        '-bufsize', '12M', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', tmp],
                      capture_output=True, text=True, encoding='utf-8', errors='replace')
    if not os.path.exists(tmp):
        print('!! %s 插入失败 %s' % (j['key'], (r.stderr or '')[-200:]))
        continue
    chk = subprocess.run([FP, '-v', 'error', '-select_streams', 'v:0', '-show_entries',
                          'stream=width,height', '-of', 'csv=p=0', tmp],
                         capture_output=True, text=True, encoding='utf-8', errors='replace')
    if chk.returncode != 0 or not chk.stdout.strip():
        print('!! %s 临时文件不完整，已丢弃' % j['key'])
        os.remove(tmp)
        continue
    os.replace(tmp, final)
    print('  ✓ %-9s %dx%d 锚点说完=%.2fs' % (j['key'], W, H, end))
    for (f, a, b, ow, oh, ox, oy) in windows:
        print('      %s  %s→%s  %dx%d @(%d,%d)' % (os.path.basename(f)[:18], a, b, ow, oh, ox, oy))
    done += 1
print('插入完成', done, '条')
