# -*- coding: utf-8 -*-
"""1027 批次数据源（`G:\\0 视频未剪辑\\1027`）。

用户口径（2026-10-27）：
  「G:\\0 视频未剪辑\\1027 剪辑一下 里面有两张截图 放在讲翻身话题的时候
   引用 放在合适的位置，一张图2秒」

三个选题（11 条）：
  T1 翻身（外贸不是救命稻草）  大号 IMG_7342 / 小号1 07-50-19 / **企业号 MVI_4476**   ← 插两张截图
     （小号2 今天没拍这条）
  T2 外贸做多久赚钱            大号 IMG_7343 / 小号1 07-56-21 / 小号2 07-56-21 / 企业号 MVI_4477
  T3 FB 最新风控               大号 IMG_7344 / 小号1 08-04-46 / 小号2 08-04-49 / 企业号 MVI_4478

不处理的：
  - `企业号\\2026_10_12\\MVI_4442.MOV`：10-12 的旧素材（274s，「这一期又是一个干货的分享」），
    跟今天三个选题都不同，且 processed.json 里没记过；等用户确认要不要单独发。
  - `大号\\IMG_7338.JPG` / `IMG_7339.JPG`：人像照，给大号 3:4 封面生图用。
"""
import os

ROOT = r'E:\自动剪辑\1027'
SRC_ROOT = r'G:\0 视频未剪辑\1027'
SRC_TRANS = os.path.join(ROOT, '_shared', 'src')
OUT = r'E:\DSH\自动剪辑DS\_pub_1027'
SPECS = r'E:\DSH\自动剪辑DS\_1027_specs.json'

ACCOUNTS = {
    '大号': ('68ab1882739266ada844363b', 'dh', ['douyin', 'xhs', 'sph', 'bili', 'ks']),
    '小号1': ('6a3a6f5eb5d8f311f20faa9d', 'x1', ['douyin', 'xhs', 'sph', 'youtube']),
    '小号2': ('6aa0b0713e00a31cb82eee33', 'x2', ['douyin', 'sph']),
    '企业号': ('69e5c7238f77f8bd2b7ea403', 'qy', ['douyin']),
}

PLAT = {
    'douyin': ('抖音', '抖音', '6ac99eba68f980e059c6797b', '老秦讲外贸运营'),
    'xhs': ('小红书', '小红书', '6a6aa6833bc5d1b566381d6a', '老秦外贸运营手记'),
    'sph': ('视频号', '视频号', '6aad420a1acbdd9ffe7a50f7', '老秦外贸运营手记'),
    'bili': ('哔哩哔哩', '哔哩哔哩', '68b681c4af52ab5003f4fafa', '老秦外贸运营手记'),
    'ks': ('快手', '快手', '6a6aa6492442841a7a116632', '老秦外贸运营手记'),
    'youtube': ('Youtube', '油管', '6a5832dff0b54a4beb254321', '老秦外贸运营手记'),
}
PLAT_OVERRIDE = {
    ('大号', 'douyin'): ('6ac99eba68f980e059c6797b', '老秦讲外贸运营'),
    ('小号1', 'douyin'): ('6a6be8c62442841a7a1ca917', '老秦聊外贸'),
    ('小号1', 'xhs'): ('6a6aa6ec2442841a7a116e8a', '老秦聊外贸'),
    ('小号1', 'sph'): ('6aad42d41fd718b24ef8eda6', '老秦聊外贸'),
    ('小号2', 'douyin'): ('6aa61dd744a35ecdcee8af46', '老秦外贸出海笔记'),
    ('小号2', 'sph'): ('6ac8431a659c7e5886b9f2bd', '老秦社媒外贸出海笔记'),
    ('企业号', 'douyin'): ('69e5ce4b382b61429226fcf5', '杭州太有科技官方号'),
}

# 2026-10-23 起：小号2 / 企业号 的小红书账号不在蚁小二里（被平台限过），不排小红书。
PLAT_BLOCK = {'小号2': ['xhs'], '企业号': ['xhs']}

IP = {
    'name': '老秦',
    'identity_or_domain': '外贸数字营销（8 年一线实操）',
    'achievements': '8年一线实操经验；现役新能源头部企业外贸运营主管',
    'display_version': '老秦 · 8 年外贸运营实操',
    'credentials': ['8年外贸运营实操经验', '新能源头部企业外贸运营主管'],
}

PAIRS = [
    ('T1', '大号', 'IMG_7342', 'IMG_7342.mov'),
    ('T1', '小号1', '2026-10-27 07-50-19', '2026-10-27 07-50-19.mp4'),
    ('T1', '企业号', 'MVI_4476', os.path.join('2026_10_27', 'MVI_4476.MOV')),

    ('T2', '大号', 'IMG_7343', 'IMG_7343.mov'),
    ('T2', '小号1', '2026-10-27 07-56-21', '2026-10-27 07-56-21.mp4'),
    ('T2', '小号2', '2026-10-27 07-56-21', '2026-10-27 07-56-21.mp4'),
    ('T2', '企业号', 'MVI_4477', os.path.join('2026_10_27', 'MVI_4477.MOV')),

    ('T3', '大号', 'IMG_7344', 'IMG_7344.mov'),
    ('T3', '小号1', '2026-10-27 08-04-46', '2026-10-27 08-04-46.mp4'),
    ('T3', '小号2', '2026-10-27 08-04-49', '2026-10-27 08-04-49.mp4'),
    ('T3', '企业号', 'MVI_4478', os.path.join('2026_10_27', 'MVI_4478.MOV')),
]


# 大号的人像照（3:4 封面生图用）。今天给了两张，取第一张。
PHOTO_DH = os.path.join(SRC_ROOT, '大号', 'IMG_7338.JPG')


def jobs():
    out = []
    for i, (topic, acct, stem, fn) in enumerate(PAIRS):
        group, prefix, plats = ACCOUNTS[acct]
        blocked = PLAT_BLOCK.get(acct) or []
        plats = [p for p in plats if p not in blocked]
        out.append({
            'topic': topic, 'acct': acct, 'stem': stem, 'key': f'{topic}|{acct}',
            'src': os.path.join(SRC_ROOT, acct, fn),
            'group': group, 'prefix': prefix, 'plats': plats,
            'src_dir': os.path.join(SRC_TRANS, acct, stem),
            'index': i, 'photo': PHOTO_DH if acct == '大号' else None,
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
        print(f"{j['topic']} {j['acct']:<4} {j['stem']:<20} {','.join(j['plats'])}  "
              f"存在={os.path.exists(j['src'])}")
    print('合计', len(jobs()), '条；潜在发布任务', n)
