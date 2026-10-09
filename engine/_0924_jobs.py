# -*- coding: utf-8 -*-
"""0924 批次（当日素材）数据源。与 `_0923_jobs.py` 同接口，供 `_0923_batch.py` 复用
（通过环境变量 `DSH_BATCH=0924` 切换引擎加载哪个 jobs 模块）。

2026-09-24 实况：四个账号子文件夹都建了，但**只有 大号 有素材**（IMG_7113.mov），
其余三个为空 → 本批只做这一条，发大号组 5 平台。

画幅（一律保持源片原始尺寸）：大号 1080×1920（源 1920×1080 + rotation=-90）。
无单独人像照片 → 3:4 封面走模板（不再是 gpt-image-2 生图）。
"""
import os

ROOT = r'E:\自动剪辑\0924'
SRC_ROOT = r'G:\0 视频未剪辑\0924'
SRC_TRANS = os.path.join(ROOT, '_shared', 'src')
OUT = r'E:\DSH\自动剪辑DS\_pub_0924'
SPECS = r'E:\DSH\自动剪辑DS\_0924_specs.json'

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

# (选题, 账号, stem, 源文件名)  —— 今日只有这一条
PAIRS = [
    ('T1', '大号', 'IMG_7113', 'IMG_7113.mov'),
]

PROJ_PREFIX = '0924'


def jobs():
    out = []
    for i, (topic, acct, stem, fn) in enumerate(PAIRS):
        group, prefix, plats = ACCOUNTS[acct]
        out.append({
            'topic': topic, 'acct': acct, 'stem': stem, 'key': f'{topic}|{acct}',
            'src': os.path.join(SRC_ROOT, acct, fn),
            'group': group, 'prefix': prefix, 'plats': plats,
            'src_dir': os.path.join(SRC_TRANS, acct, stem),
            'index': i, 'photo': None,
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
              f"{','.join(j['plats'])}  src={j['src']}  存在={os.path.exists(j['src'])}")
    print('合计', len(jobs()), '条；发布任务', sum(len(j['plats']) for j in jobs()))
