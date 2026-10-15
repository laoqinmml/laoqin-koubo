# -*- coding: utf-8 -*-
"""1015 批次数据源（`G:\\0 视频未剪辑\\1015`）。

用户口径（2026-10-15）：
  「先剪小号一和小号二的」「大号和企业号还在拷贝，过一会儿检查，有了也剪」
  「每条视频的标题和文案都给我」「文案一到三句、含核心关键词、要活人感、不要 AI 味」
  后续补充：「08-20-16.mp4 增益」（实测文件已损坏，用户改为删除）
           「标题『转行十三年…』改成『幸好老子跑得快』」（最终定稿见下）
           「正文不用在意关键词，复述金句就行，两句话左右」

七个选题（四账号同批）；账号机位不全：
  小号1  5 条（缺 6 印度、7 互动）
  小号2  4 条（缺 4 大学生、6 印度、7 互动；另两条素材损坏已弃）
  大号   7 条
  企业号 7 条
合计 23 条。

素材事实（转写后逐条核对开场）：
  小号1  07-51-53 / 08-01-28 / 08-05-35 / 08-09-48 / 08-12-50
  小号2  07-51-54 / 08-01-29 / 08-05-36 / 08-12-51
  大号   IMG_7251 2 / 7252 / 7253 / 7254 / 7255 / 7256 / 7257
  企业号 MVI_4446 / 4447 / 4448 / 4449 / 4450 / 4451 / 4452
"""
import os

ROOT = r'E:\自动剪辑\1015'
SRC_ROOT = r'G:\0 视频未剪辑\1015'
SRC_TRANS = os.path.join(ROOT, '_shared', 'src')
OUT = r'E:\DSH\自动剪辑DS\_pub_1015'
SPECS = r'E:\DSH\自动剪辑DS\_1015_specs.json'

ACCOUNTS = {
    '大号': ('68ab1882739266ada844363b', 'dh', ['douyin', 'xhs', 'sph', 'bili', 'ks']),
    '小号1': ('6a3a6f5eb5d8f311f20faa9d', 'x1', ['douyin', 'xhs', 'sph', 'youtube']),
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
# 2026-10-14 用户确认：企业号小红书 = 老秦聊外贸运营（旧「杭州太有科技」已删）
PLAT_OVERRIDE = {
    ('大号', 'douyin'): ('6ac99eba68f980e059c6797b', '老秦讲外贸运营'),
    ('小号1', 'douyin'): ('6a6be8c62442841a7a1ca917', '老秦聊外贸'),
    ('小号1', 'xhs'): ('6a6aa6ec2442841a7a116e8a', '老秦聊外贸'),
    ('小号1', 'sph'): ('6aad42d41fd718b24ef8eda6', '老秦聊外贸'),
    ('小号2', 'douyin'): ('6aa61dd744a35ecdcee8af46', '老秦外贸出海笔记'),
    ('小号2', 'xhs'): ('6aa55749fcbd7ef032d2df56', '老秦社媒外贸出海笔记'),
    ('小号2', 'sph'): ('6ac8431a659c7e5886b9f2bd', '老秦社媒外贸出海笔记'),
    ('企业号', 'douyin'): ('69e5ce4b382b61429226fcf5', '杭州太有科技官方号'),
    ('企业号', 'xhs'): ('6abc6ca881c21fa25e4f4017', '老秦聊外贸运营'),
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
    ('T1', '小号1', '2026-10-15 07-51-53', '2026-10-15 07-51-53.mp4'),
    ('T1', '小号2', '2026-10-15 07-51-54', '2026-10-15 07-51-54.mp4'),
    ('T1', '大号', 'IMG_7251 2', 'IMG_7251 2.MOV'),
    ('T1', '企业号', 'MVI_4446', 'MVI_4446.MOV'),

    ('T2', '小号1', '2026-10-15 08-01-28', '2026-10-15 08-01-28.mp4'),
    ('T2', '小号2', '2026-10-15 08-01-29', '2026-10-15 08-01-29.mp4'),
    ('T2', '大号', 'IMG_7252', 'IMG_7252.MOV'),
    ('T2', '企业号', 'MVI_4447', 'MVI_4447.MOV'),

    ('T3', '小号1', '2026-10-15 08-05-35', '2026-10-15 08-05-35.mp4'),
    ('T3', '小号2', '2026-10-15 08-05-36', '2026-10-15 08-05-36.mp4'),
    ('T3', '大号', 'IMG_7253', 'IMG_7253.mov'),
    ('T3', '企业号', 'MVI_4448', 'MVI_4448.MOV'),

    ('T4', '小号1', '2026-10-15 08-09-48', '2026-10-15 08-09-48.mp4'),
    ('T4', '大号', 'IMG_7254', 'IMG_7254.mov'),
    ('T4', '企业号', 'MVI_4449', 'MVI_4449.MOV'),

    ('T5', '小号1', '2026-10-15 08-12-50', '2026-10-15 08-12-50.mp4'),
    ('T5', '小号2', '2026-10-15 08-12-51', '2026-10-15 08-12-51.mp4'),
    ('T5', '大号', 'IMG_7255', 'IMG_7255.mov'),
    ('T5', '企业号', 'MVI_4450', 'MVI_4450.MOV'),

    ('T6', '大号', 'IMG_7256', 'IMG_7256.mov'),
    ('T6', '企业号', 'MVI_4451', 'MVI_4451.MOV'),

    ('T7', '大号', 'IMG_7257', 'IMG_7257.mov'),
    ('T7', '企业号', 'MVI_4452', 'MVI_4452.MOV'),
]

# 大号/企业号的人像参考照片（gpt-image-2 图生图用），按选题轮换两张
PHOTOS = ['IMG_7248.jpg', 'IMG_7249.jpg']


def jobs():
    out = []
    for i, (topic, acct, stem, fn) in enumerate(PAIRS):
        group, prefix, plats = ACCOUNTS[acct]
        photo = None
        if acct == '大号':
            photo = os.path.join(SRC_ROOT, '大号', PHOTOS[i % len(PHOTOS)])
        out.append({
            'topic': topic, 'acct': acct, 'stem': stem, 'key': f'{topic}|{acct}',
            'src': os.path.join(SRC_ROOT, acct, fn),
            'group': group, 'prefix': prefix, 'plats': plats,
            'src_dir': os.path.join(SRC_TRANS, acct, stem),
            'index': i, 'photo': photo,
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
              f"存在={os.path.exists(j['src'])}  photo={'-' if not j['photo'] else os.path.basename(j['photo'])}")
    print('合计', len(jobs()), '条；潜在发布任务', n)
