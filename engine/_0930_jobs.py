# -*- coding: utf-8 -*-
"""0930 批次（当日素材）数据源。与 `_0923_jobs.py` 同接口，供 `_0923_batch.py` 复用
（通过环境变量 `DSH_BATCH=0930` 切换引擎加载哪个 jobs 模块）。

2026-09-30 实况（用户指令：「G:\\0 视频未剪辑\\0930 剪辑不发布」→ **只剪辑、不发布**）：
  大号\\IMG_7147.MOV  1920×1080 rotation=-90 → 1080×1920，h264 120fps，149.16s
  大号\\IMG_7153.mov  1920×1080 rotation=-90 → 1080×1920，hevc 30fps，156.37s
  大号\\IMG_7160.mov  1920×1080 rotation=-90 → 1080×1920，hevc 30fps，297.05s
  小号1\\MVI_4430.MOV 1280×720（无旋转）→ 源生 16:9，h264 59.94fps，302.10s，PCM 音轨
  大号\\IMG_7159.JPG  3088×2316 人像照片 → 大号 3:4 封面走 gpt-image-2 图生图
  企业号 / 小号2 子文件夹为空。

画幅一律**保持源片原始尺寸**（不裁不放大）。
"""
import os

ROOT = r'E:\自动剪辑\0930'
SRC_ROOT = r'G:\0 视频未剪辑\0930'
SRC_TRANS = os.path.join(ROOT, '_shared', 'src')
OUT = r'E:\DSH\自动剪辑DS\_pub_0930'
SPECS = r'E:\DSH\自动剪辑DS\_0930_specs.json'

ACCOUNTS = {
    '大号': ('68ab1882739266ada844363b', 'dh',
             ['douyin', 'xhs', 'sph', 'bili', 'ks']),
    '小号1': ('6a3a6f5eb5d8f311f20faa9d', 'x1',
              ['douyin', 'xhs', 'sph', 'youtube']),
    '小号2': ('6aa0b0713e00a31cb82eee33', 'x2', ['douyin', 'xhs', 'sph']),
    '企业号': ('69e5c7238f77f8bd2b7ea403', 'qy', ['douyin']),
}

PLAT = {
    'douyin': ('抖音', '抖音', '6aa24b4cd3c3322e7d756e97', '老秦外贸运营手记 杭州线下'),
    'xhs': ('小红书', '小红书', '6a6aa6833bc5d1b566381d6a', '老秦外贸运营手记'),
    'sph': ('视频号', '视频号', '6aad420a1acbdd9ffe7a50f7', '老秦外贸运营手记'),
    'bili': ('哔哩哔哩', '哔哩哔哩', '68b681c4af52ab5003f4fafa', '老秦外贸运营手记'),
    'ks': ('快手', '快手', '6a6aa6492442841a7a116632', '老秦外贸运营手记'),
    'youtube': ('Youtube', '油^管', '6a5832dff0b54a4beb254321', '老秦外贸运营记'),
}
PLAT_OVERRIDE = {
    ('小号1', 'douyin'): ('6a6be8c62442841a7a1ca917', '老秦聊外贸'),
    ('小号1', 'xhs'): ('6a6aa6ec2442841a7a116e8a', '老秦聊外贸'),
    ('小号1', 'sph'): ('6aad42d41fd718b24ef8eda6', '老秦聊外贸'),
    ('小号2', 'douyin'): ('6aa61dd744a35ecdcee8af46', '老秦外贸出海笔记'),
    ('小号2', 'xhs'): ('6aa55749fcbd7ef032d2df56', '老秦社媒外贸出海笔记'),
    ('小号2', 'sph'): ('6aad432b1fd718b24ef8f42f', '老秦社媒外贸出海笔记'),
    ('企业号', 'douyin'): ('69e5ce4b382b61429226fcf5', '杭州太有科技官方号'),
}

IP = {
    'name': '老秦',
    'identity_or_domain': '外贸数字营销（8 年一线实操）',
    'achievements': '8年一线实操经验；现役新能源头部企业外贸运营主管',
    'display_version': '老秦 · 8 年外贸运营实操',
    'credentials': ['8年外贸运营实操经验', '新能源头部企业外贸运营主管'],
}

# (选题, 账号, stem, 源文件名)
# 注意：T3 是**同一个主题的两台机位**——大号 IMG_7160（hevc 1080p 竖屏）与小号1 MVI_4430
# （h264 720p 横屏，PCM 音轨）讲的是同一段「南北方外贸获客培训差异」，所以用同一个 T 号；
# 按 skill 要求**跨账号文案必须各自重写，不共用**。
PAIRS = [
    ('T1', '大号', 'IMG_7147', 'IMG_7147.MOV'),
    ('T2', '大号', 'IMG_7153', 'IMG_7153.mov'),
    ('T3', '大号', 'IMG_7160', 'IMG_7160.mov'),
    ('T3', '小号1', 'MVI_4430', 'MVI_4430.MOV'),
]

# 大号人像照片（3:4 封面走 gpt-image-2 图生图）
DAHAO_PHOTO = 'IMG_7159.JPG'

PROJ_PREFIX = '0930'


def jobs():
    out = []
    for i, (topic, acct, stem, fn) in enumerate(PAIRS):
        group, prefix, plats = ACCOUNTS[acct]
        out.append({
            'topic': topic, 'acct': acct, 'stem': stem, 'key': f'{topic}|{acct}',
            'src': os.path.join(SRC_ROOT, acct, fn),
            'group': group, 'prefix': prefix, 'plats': plats,
            'src_dir': os.path.join(SRC_TRANS, acct, stem),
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
    for j in jobs():
        print(f"{j['topic']} {j['acct']:<4} {j['stem']:<12} {j['group']} "
              f"{','.join(j['plats'])}  src={j['src']}  存在={os.path.exists(j['src'])}  "
              f"photo={os.path.basename(j['photo']) if j['photo'] else '-'}")
    print('合计', len(jobs()), '条；发布任务', sum(len(j['plats']) for j in jobs()))
