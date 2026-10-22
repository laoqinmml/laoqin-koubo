# -*- coding: utf-8 -*-
"""1022：用小号1 的素材生成小号2 的新原始素材（左右镜像 + 放大 1.1 倍 + 截中间）。

用户口径（2026-10-22）：
  「发现小号2的视频只有声音，画面是不动的。这一批都是。
   那就使用小号1的素材，左右镜像，放大1.1倍并截取中间部分，来作为小号2的原始素材。重新渲染。」

做法：
  - 按选题一一对应，从 `小号1/<文件>` 取素材，输出到 `1022/小号2_镜像/<同名的 小号2 文件名>`；
  - 滤镜链 `hflip`（左右镜像）→ `scale=2112:1188`（1.1 倍）→ `crop=1920:1080`（取中间）；
  - 音轨直接 `-c:a copy`（同一条素材的音频，不做二次编码，避免音画漂移）；
  - 输出文件名沿用原小号2 的名字，这样项目目录名、配对关系都不用改。
"""
import json
import os
import subprocess
import sys
sys.stdout.reconfigure(encoding='utf-8')

FF = r'C:\ffmpeg-8.1.1-full_build\bin\ffmpeg.exe'
FP = r'C:\ffmpeg-8.1.1-full_build\bin\ffprobe.exe'
SRC = r'G:\0 视频未剪辑\1022'
DST = os.path.join(SRC, '小号2_镜像')

# 选题 → (小号1 源文件, 输出文件名沿用原小号2 的名字)
PAIRS = [
    ('T1', '2026-10-22 07-49-53.mp4', '2026-10-22 07-49-54.mp4'),
    ('T2', '2026-10-22 07-56-45.mp4', '2026-10-22 07-56-46.mp4'),
    ('T3', '2026-10-22 08-02-30.mp4', '2026-10-22 08-02-30.mp4'),
    ('T4', '2026-10-22 08-07-07.mp4', '2026-10-22 08-07-08.mp4'),
    ('T5', '2026-10-22 08-11-20.mp4', '2026-10-22 08-11-13.mp4'),
    ('T6', '2026-10-22 08-14-35.mp4', '2026-10-22 08-14-36.mp4'),
    ('T7', '2026-10-22 08-21-11.mp4', '2026-10-22 08-21-08.mp4'),
    ('T8', '2026-10-22 08-25-56.mp4', '2026-10-22 08-25-57.mp4'),
    ('T9', '2026-10-22 08-31-03.mp4', '2026-10-22 08-31-03.mp4'),
]

os.makedirs(DST, exist_ok=True)
VF = 'hflip,scale=2112:1188:flags=lanczos,crop=1920:1080'
done = 0
for topic, src_name, out_name in PAIRS:
    src = os.path.join(SRC, '小号1', src_name)
    out = os.path.join(DST, out_name)
    if not os.path.exists(src):
        print('!! 缺源文件', src)
        continue
    r = subprocess.run([FF, '-v', 'error', '-y', '-i', src, '-vf', VF,
                        '-c:v', 'h264_nvenc', '-preset', 'p5', '-tune', 'hq',
                        '-rc', 'vbr', '-cq', '20', '-b:v', '6M', '-maxrate', '8M',
                        '-bufsize', '24M', '-pix_fmt', 'yuv420p',
                        '-c:a', 'copy', '-movflags', '+faststart', out],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if r.returncode != 0 or not os.path.exists(out):
        print('!! %s 生成失败：%s' % (topic, (r.stderr or '')[-200:]))
        continue
    # 校验：尺寸、时长、健康
    p = subprocess.run([FP, '-v', 'error', '-show_entries', 'stream=width,height',
                        '-select_streams', 'v:0', '-of', 'csv=p=0', out],
                       capture_output=True, text=True)
    d = subprocess.run([FP, '-v', 'error', '-show_entries', 'format=duration',
                        '-of', 'csv=p=0', out], capture_output=True, text=True)
    chk = subprocess.run([FF, '-v', 'error', '-i', out, '-f', 'null', '-'],
                         capture_output=True, text=True, encoding='utf-8', errors='replace')
    errs = len([l for l in (chk.stderr or '').split('\n') if l.strip()])
    print('  %-3s %-26s → %sx%s  %6.2fs  %5.1fMB  解码错误 %d'
          % (topic, out_name, p.stdout.strip().split(',')[0], p.stdout.strip().split(',')[1],
             float(d.stdout.strip() or 0), os.path.getsize(out) / 1048576, errs))
    done += 1
print('生成', done, '个镜像素材 →', DST)
