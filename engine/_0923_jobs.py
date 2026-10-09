# -*- coding: utf-8 -*-
"""0923 批次唯一数据源：5 个选题 × 4 个机位 = 20 条。

选题配对依据（双向对上）：
  ① 时长匹配（同一选题四个机位时长接近）；② 录制时刻（小号1/小号2 成对出现）。
  企业号 MVI_4425..4429 与大号 IMG_7106..7110 按顺序对应 T1..T5。

画幅（一律保持源片原始尺寸，不裁剪、不拉伸）：
  大号 1080×1920（源 1920×1080 + rotation=-90 → 竖屏 9:16）
  小号1/小号2 1920×1080（16:9）
  企业号 1280×720（16:9，**原样输出不放大**）

账号组与平台（2026-09-23 实查 `yxer accounts list --status 1`）：
  大号组 68ab1882739266ada844363b：抖音/小红书/视频号/哔哩哔哩/快手（5，无 YouTube）
  小号1组 6a3a6f5eb5d8f311f20faa9d：抖音/小红书/视频号/YouTube（4，YouTube 走云发布）
  小号2组 6aa0b0713e00a31cb82eee33：抖音/小红书 + 视频号（「老秦社媒外贸出海笔记」显式指定）
  企业号组 69e5c7238f77f8bd2b7ea403：仅抖音（1）
"""
import os

ROOT = r'E:\自动剪辑\0923'
SRC_ROOT = r'G:\0 视频未剪辑\0923'
SRC_TRANS = os.path.join(ROOT, '_shared', 'src')
OUT = r'E:\DSH\自动剪辑DS\_pub_0923'
SPECS = r'E:\DSH\自动剪辑DS\_0923_specs.json'

# 账号 → (组ID, 前缀, 平台清单)
ACCOUNTS = {
    '大号': ('68ab1882739266ada844363b', 'dh',
             ['douyin', 'xhs', 'sph', 'bili', 'ks']),
    '小号1': ('6a3a6f5eb5d8f311f20faa9d', 'x1',
              ['douyin', 'xhs', 'sph', 'youtube']),
    '小号2': ('6aa0b0713e00a31cb82eee33', 'x2',
              ['douyin', 'xhs', 'sph']),
    '企业号': ('69e5c7238f77f8bd2b7ea403', 'qy', ['douyin']),
}

# 平台 → (CLI 名, 物料小节名, 平台账号ID, 账号昵称)
PLAT = {
    'douyin': ('抖音', '抖音', '6aa24b4cd3c3322e7d756e97', '老秦外贸运营手记 杭州线下'),
    'xhs': ('小红书', '小红书', '6a6aa6833bc5d1b566381d6a', '老秦外贸运营手记'),
    'sph': ('视频号', '视频号', '6aad420a1acbdd9ffe7a50f7', '老秦外贸运营手记'),
    'bili': ('哔哩哔哩', '哔哩哔哩', '68b681c4af52ab5003f4fafa', '老秦外贸运营手记'),
    'ks': ('快手', '快手', '6a6aa6492442841a7a116632', '老秦外贸运营手记'),
    'youtube': ('Youtube', '油^管', '6a5832dff0b54a4beb254321', '老秦外贸运营记'),
}
# 小号1/小号2/企业号 的平台账号与「大号组」不同，按账号覆盖
PLAT_OVERRIDE = {
    ('小号1', 'douyin'): ('6a6be8c62442841a7a1ca917', '老秦聊外贸'),
    ('小号1', 'xhs'): ('6a6aa6ec2442841a7a116e8a', '老秦聊外贸'),
    ('小号1', 'sph'): ('6aad42d41fd718b24ef8eda6', '老秦聊外贸'),
    ('小号2', 'douyin'): ('6aa61dd744a35ecdcee8af46', '老秦外贸出海笔记'),
    ('小号2', 'xhs'): ('6aa55749fcbd7ef032d2df56', '老秦社媒外贸出海笔记'),
    # 视频号「老秦社媒外贸出海笔记」在账号库里归小号1 组，按归属显式指定给小号2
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
PAIRS = [
    ('T1', '大号', 'IMG_7106', 'IMG_7106.mov'),
    ('T1', '小号1', '2026-09-23 08-14-05', '2026-09-23 08-14-05.mp4'),
    ('T1', '小号2', '2026-09-23 08-13-45', '2026-09-23 08-13-45.mp4'),
    ('T1', '企业号', 'MVI_4425', 'MVI_4425.MOV'),
    ('T2', '大号', 'IMG_7107', 'IMG_7107.mov'),
    ('T2', '小号1', '2026-09-23 08-18-15', '2026-09-23 08-18-15.mp4'),
    ('T2', '小号2', '2026-09-23 08-18-23', '2026-09-23 08-18-23.mp4'),
    ('T2', '企业号', 'MVI_4426', 'MVI_4426.MOV'),
    ('T3', '大号', 'IMG_7108', 'IMG_7108.mov'),
    ('T3', '小号1', '2026-09-23 08-24-31', '2026-09-23 08-24-31.mp4'),
    ('T3', '小号2', '2026-09-23 08-24-32', '2026-09-23 08-24-32.mp4'),
    ('T3', '企业号', 'MVI_4427', 'MVI_4427.MOV'),
    ('T4', '大号', 'IMG_7109', 'IMG_7109.mov'),
    ('T4', '小号1', '2026-09-23 08-27-43', '2026-09-23 08-27-43.mp4'),
    ('T4', '小号2', '2026-09-23 08-27-44', '2026-09-23 08-27-44.mp4'),
    ('T4', '企业号', 'MVI_4428', 'MVI_4428.MOV'),
    ('T5', '大号', 'IMG_7110', 'IMG_7110.mov'),
    ('T5', '小号1', '2026-09-23 08-31-43', '2026-09-23 08-31-43.mp4'),
    ('T5', '小号2', '2026-09-23 08-31-44', '2026-09-23 08-31-44.mp4'),
    ('T5', '企业号', 'MVI_4429', 'MVI_4429.MOV'),
]

# 大号人像照片（3:4 封面走 gpt-image-2 图生图；按选题轮换）
DAHAO_PHOTOS = ['IMG_7102.jpg', 'IMG_7104.jpg', 'IMG_7103.jpg',
                'IMG_7102.jpg', 'IMG_7104.jpg']

PROJ_PREFIX = '0923'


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
            'photo': (os.path.join(SRC_ROOT, '大号', DAHAO_PHOTOS[i // 4])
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
    js = jobs()
    for j in js:
        print(f"{j['topic']} {j['acct']:<4} {j['stem']:<22} {j['group']} "
              f"{','.join(j['plats'])}  photo={os.path.basename(j['photo']) if j['photo'] else '-'}")
    print('合计', len(js), '条；发布任务', sum(len(j['plats']) for j in js))
