# -*- coding: utf-8 -*-
"""1009 批次（当日素材）数据源。与 `_0923_jobs.py` / `_0930_jobs.py` 同接口，
供 `_0923_batch.py` 复用（环境变量 `DSH_BATCH=1009` 切换引擎加载哪个 jobs 模块）。

2026-10-09 实况（用户指令：「剪辑不发布 G:\\0 视频未剪辑\\1009」→ **只剪辑、不发布**）：
  大号\\IMG_7204.mov            1920×1080 rot=-90 → 1080×1920  230.95s
  大号\\IMG_7205.mov            1920×1080 rot=-90 → 1080×1920  131.24s
  小号1\\2026-10-09 08-29-54.mp4 1920×1080                   249.53s
  小号1\\2026-10-09 08-36-23.mp4 1920×1080                   131.40s
  小号2\\2026-10-09 08-30-03.mp4 1920×1080                   242.13s
  小号2\\2026-10-09 08-36-24.mp4 1920×1080                   131.73s
  企业号\\MVI_4431.MOV           1280×720                    238.25s  PCM 音轨
  大号子文件夹里**没有单独人像照片** → 3:4 封面走模板（不走 gpt-image-2）。

选题配对（**转写后按开场核对确认**：四台机位开场逐字一致）：
  T1（「做外贸成交率最高的方式是线上+线下一起打」/ 建材带头客户）= 大号 7204 / 小号1 08-29-54 /
       小号2 08-30-03 / **企业号 MVI_4431**（企业号这条开场与 T1 完全相同，属同一主题）
  T2（「国庆期间认识的朋友，做艺术、从美国回来」）= 大号 7205 / 小号1 08-36-23 / 小号2 08-36-24
所以是 **2 个选题 × 4/3 台机位 = 7 条**。

画幅一律保持源片原始尺寸（不裁不放大）。
"""
import os

ROOT = r'E:\自动剪辑\1009'
SRC_ROOT = r'G:\0 视频未剪辑\1009'
SRC_TRANS = os.path.join(ROOT, '_shared', 'src')
OUT = r'E:\DSH\自动剪辑DS\_pub_1009'
SPECS = r'E:\DSH\自动剪辑DS\_1009_specs.json'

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
    # ⚠️ 2026-10-10 实测：大号抖音原账号「老秦外贸运营手记 杭州线下」`6aa24b4c…`
    #    的**视频投稿功能被平台封禁**（2026-10-09 T1/T2 两条 `allfailed` + publishId 为空），
    #    该账号已不在 `yxer accounts list 抖音` 里。用户已重新绑定新账号：
    #    大号组 `68ab1882739266ada844363b` 下唯一抖音号「老秦讲外贸运营」`6ac99eba68f980e059c6797b`（status=1）。
    ('大号', 'douyin'): ('6ac99eba68f980e059c6797b', '老秦讲外贸运营'),
    ('小号1', 'douyin'): ('6a6be8c62442841a7a1ca917', '老秦聊外贸'),
    ('小号1', 'xhs'): ('6a6aa6ec2442841a7a116e8a', '老秦聊外贸'),
    ('小号1', 'sph'): ('6aad42d41fd718b24ef8eda6', '老秦聊外贸'),
    ('小号2', 'douyin'): ('6aa61dd744a35ecdcee8af46', '老秦外贸出海笔记'),
    ('小号2', 'xhs'): ('6aa55749fcbd7ef032d2df56', '老秦社媒外贸出海笔记'),
    # ⚠️ 2026-10-09 实测：小号2 的视频号账号重新授权后换了 ID（老的 6aad432b… 已不在账号列表里，
    #    publish 报 `not found in target platform account list`）。以 `yxer accounts list 视频号` 为准：
    ('小号2', 'sph'): ('6ac8431a659c7e5886b9f2bd', '老秦社媒外贸出海笔记'),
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
    ('T1', '大号', 'IMG_7204', 'IMG_7204.mov'),
    ('T1', '小号1', '2026-10-09 08-29-54', '2026-10-09 08-29-54.mp4'),
    ('T1', '小号2', '2026-10-09 08-30-03', '2026-10-09 08-30-03.mp4'),
    ('T1', '企业号', 'MVI_4431', 'MVI_4431.MOV'),
    ('T2', '大号', 'IMG_7205', 'IMG_7205.mov'),
    ('T2', '小号1', '2026-10-09 08-36-23', '2026-10-09 08-36-23.mp4'),
    ('T2', '小号2', '2026-10-09 08-36-24', '2026-10-09 08-36-24.mp4'),
]

# 大号没有单独人像照片 → 3:4 封面走模板
DAHAO_PHOTO = None

PROJ_PREFIX = '1009'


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
                      if (acct == '大号' and DAHAO_PHOTO) else None),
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
        print(f"{j['topic']} {j['acct']:<4} {j['stem']:<22} {j['group']} "
              f"{','.join(j['plats'])}  存在={os.path.exists(j['src'])}  "
              f"photo={os.path.basename(j['photo']) if j['photo'] else '-'}")
    print('合计', len(jobs()), '条；发布任务', sum(len(j['plats']) for j in jobs()))
