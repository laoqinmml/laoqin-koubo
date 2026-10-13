# -*- coding: utf-8 -*-
"""1013 批次数据源（`G:\\0 视频未剪辑\\1013` 当日素材）。

用户口径（2026-10-13 半自动）：
  「2026-10-13 08-02-38 这个视频只有一份，但你需要剪辑成 4 份，每个组各剪一个版本。」
  其他素材还在导入 → 本批次只做 **这一条源素材 → 大号 / 小号1 / 小号2 / 企业号 四个版本**。

差异化口径（用户要求「至少音轨拉开区别度，防止被判重复」）：
  1. 标题与封面：四个账号各写一套（见 `_1013_specs.json`）；
  2. 金句是否提前：大号＝保留拍摄原始开头；小号1 / 小号2 / 企业号＝各自提前**不同**的金句；
  3. 气口与语序：四条用不同的 `auto_opts`（剪停顿的阈值与留白不同），
     金句位置不同 → 成片音频时间轴不同；
  4. 背景音乐：**大号不加**；小号1 / 小号2 / 企业号各加自己的 BGM（−24 dB，2026-09-30 规则）。

源素材：`G:\\0 视频未剪辑\\1013\\2026-10-13 08-02-38.mp4`
  1440×900 / 30fps / h264 bt709 / 295.9s / 3 条相同音轨（屏幕录制 + 右下角人物画中画）。
  **源画幅 1440×900 原样输出，不裁剪**（2026-09-21 用户规则）。

⚠️ 项目根目录：`E:\\自动剪辑\\1013`（标准归档位）。
   开工时本会话沙箱只允许写 `E:\\DSH\\自动剪辑DS`，所以最初建在
   `E:\\DSH\\自动剪辑DS\\_1013`；沙箱放开（danger-full-access）后已整体搬回标准位置，
   并把项目内 JSON 的绝对路径一并改写（`_1013\\_migrate.py` / `_migrate2.py`）。
"""
import os

ROOT = r'E:\自动剪辑\1013'
SRC_ROOT = r'G:\0 视频未剪辑\1013'
SRC_FILE = '2026-10-13 08-02-38.mp4'
STEM = '2026-10-13 08-02-38'
SRC_TRANS = os.path.join(ROOT, '_shared', 'src')
OUT = r'E:\DSH\自动剪辑DS\_pub_1013'
SPECS = r'E:\DSH\自动剪辑DS\_1013_specs.json'

ACCOUNTS = {
    '大号': ('68ab1882739266ada844363b', 'dh',
             ['douyin', 'xhs', 'sph', 'bili', 'ks']),
    '小号1': ('6a3a6f5eb5d8f311f20faa9d', 'x1',
              ['douyin', 'xhs', 'sph', 'youtube']),
    '小号2': ('6aa0b0713e00a31cb82eee33', 'x2', ['douyin', 'xhs', 'sph']),
    '企业号': ('69e5c7238f77f8bd2b7ea403', 'qy', ['douyin', 'xhs']),
}

PLAT = {
    'douyin': ('抖音', '抖音', '6ac99eba68f980e059c6797b', '老秦讲外贸运营'),
    'xhs': ('小红书', '小红书', '6a6aa6833bc5d1b566381d6a', '老秦外贸运营手记'),
    'sph': ('视频号', '视频号', '6aad420a1acbdd9ffe7a50f7', '老秦外贸运营手记'),
    'bili': ('哔哩哔哩', '哔哩哔哩', '68b681c4af52ab5003f4fafa', '老秦外贸运营手记'),
    'ks': ('快手', '快手', '6a6aa6492442841a7a116632', '老秦外贸运营手记'),
    'youtube': ('Youtube', '油管', '6a5832dff0b54a4beb254321', '老秦外贸运营手记'),
}
# 账号重新授权后会换 ID；**发布前**必须跑 `--stage accounts` 用实时列表核对。
PLAT_OVERRIDE = {
    ('大号', 'douyin'): ('6ac99eba68f980e059c6797b', '老秦讲外贸运营'),
    ('小号1', 'douyin'): ('6a6be8c62442841a7a1ca917', '老秦聊外贸'),
    ('小号1', 'xhs'): ('6a6aa6ec2442841a7a116e8a', '老秦聊外贸'),
    ('小号1', 'sph'): ('6aad42d41fd718b24ef8eda6', '老秦聊外贸'),
    ('小号2', 'douyin'): ('6aa61dd744a35ecdcee8af46', '老秦外贸出海笔记'),
    ('小号2', 'xhs'): ('6aa55749fcbd7ef032d2df56', '老秦社媒外贸出海笔记'),
    ('小号2', 'sph'): ('6ac8431a659c7e5886b9f2bd', '老秦社媒外贸出海笔记'),
    ('企业号', 'douyin'): ('69e5ce4b382b61429226fcf5', '杭州太有科技官方号'),
    # 2026-10-13 实测：企业号小红书旧 ID `6aa54e0fc25b5d121bcefcd5`（杭州太有科技）
    # 已不在实时账号列表里；该组下现在是重新授权后的 `6abc6ca881c21fa25e4f4017`
    # （groups 字段确认为企业号组 69e5c7238f77f8bd2b7ea403，粉丝 0）。
    ('企业号', 'xhs'): ('6abc6ca881c21fa25e4f4017', '老秦聊外贸运营'),
}

IP = {
    'name': '老秦',
    'identity_or_domain': '外贸数字营销（8 年一线实操）',
    'achievements': '8年一线实操经验；现役新能源头部企业外贸运营主管',
    'display_version': '老秦 · 8 年外贸运营实操',
    'credentials': ['8年外贸运营实操经验', '新能源头部企业外贸运营主管'],
}

# (选题, 账号, stem, 源文件名) —— 四个版本共用同一份源素材
PAIRS = [
    ('T1', '大号', STEM, SRC_FILE),
    ('T1', '小号1', STEM, SRC_FILE),
    ('T1', '小号2', STEM, SRC_FILE),
    ('T1', '企业号', STEM, SRC_FILE),

# ── 2026-10-13 新拍素材（用户：「剪辑一下今天新拍的这个视频」）──────────────
# 8-02-38 那条线路在跑，用户明确「不用管」→ 本批只处理下列 6 条。
# 配对按转写开场逐字核对：普通人怎么做外贸 / 宝妈怎么做外贸。
#   T2 普通人怎么做外贸：大号 IMG_7232 671.00s / 小号1 08-14-05 665.83s / 小号2 08-14-07 666.50s
#   T3 宝妈怎么做外贸：  大号 IMG_7233 461.06s / 小号1 08-25-58 466.17s / 小号2 08-26-00 465.70s
#   （企业号本次没有视频素材；大号另有单人人像 IMG_7231.jpg → 3:4 封面走生图）
    ('T2', '大号', 'IMG_7232', 'IMG_7232.mov'),
    ('T2', '小号1', '2026-10-13 08-14-05', '2026-10-13 08-14-05.mp4'),
    ('T2', '小号2', '2026-10-13 08-14-07', '2026-10-13 08-14-07.mp4'),

    ('T3', '大号', 'IMG_7233', 'IMG_7233.mov'),
    ('T3', '小号1', '2026-10-13 08-25-58', '2026-10-13 08-25-58.mp4'),
    ('T3', '小号2', '2026-10-13 08-26-00', '2026-10-13 08-26-00.mp4'),

    # 2026-10-13 09:0x 用户补入企业号两条（与大号 T2/T3 同题，第三条机位）
    ('T2', '企业号', 'MVI_4443', 'MVI_4443.MOV'),
    ('T3', '企业号', 'MVI_4444', 'MVI_4444.MOV'),
]

DAHAO_PHOTO = 'IMG_7231.jpg'   # 2316×3088，供大号 3:4 封面图生图
SKIP = []
PROJ_PREFIX = '1013'


def jobs():
    out = []
    for i, (topic, acct, stem, fn) in enumerate(PAIRS):
        group, prefix, plats = ACCOUNTS[acct]
        out.append({
            'topic': topic, 'acct': acct, 'stem': stem, 'key': f'{topic}|{acct}',
            # src 兼容两种放法：账号子文件夹里（T2/T3）或 1013 根目录（T1 的 08-02-38 只有一份，
            # 四个账号共用同一条源）。2026-10-13 由 4 版那条线路补：没有兜底时
            # display_size(j['src']) 拿不到尺寸 → render/bgm/materials 会按 9-16 找成片而报「还没有成片」。
            'src': (os.path.join(SRC_ROOT, acct, fn)
                    if os.path.exists(os.path.join(SRC_ROOT, acct, fn))
                    else os.path.join(SRC_ROOT, fn)),
            'group': group, 'prefix': prefix, 'plats': plats,
            # src_dir 同样兜底：T1 四个版本同源，转写放在共用的 <stem>/ 目录下；
            # 没有 <账号>/<stem>/ 时回落到共用目录（否则 init/gaps 报「无源逐词稿」）。
            'src_dir': (os.path.join(SRC_TRANS, acct, stem)
                        if os.path.isdir(os.path.join(SRC_TRANS, acct, stem))
                        else os.path.join(SRC_TRANS, stem)),
            'index': i,
            'photo': (os.path.join(SRC_ROOT, '大号', DAHAO_PHOTO)
                      if acct == '大号' else None),
        })
    return out


def plat_info(acct, pk):
    cli, sec, aid, name = PLAT[pk]
    ov = PLAT_OVERRIDE.get((acct, pk))
    if ov:
        aid, name = ov
    return {'key': pk, 'cli': cli, 'section': sec, 'account_id': aid, 'account_name': name}


if __name__ == '__main__':
    n = 0
    for j in jobs():
        n += len(j['plats'])
        print(f"{j['topic']} {j['acct']:<4} {j['stem']:<22} {','.join(j['plats'])}  "
              f"存在={os.path.exists(j['src'])}  src_dir={j['src_dir']}")
    print('合计', len(jobs()), '条；发布任务', n)
