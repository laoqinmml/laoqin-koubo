# -*- coding: utf-8 -*-
"""1014 批次数据源（`G:\\0 视频未剪辑\\1014`）。

用户口径（2026-10-14）：
  「把这里面的今天的剪辑一下，先把标题给我审核一下；标题确认之后，再把最终合成的视频
   给我确认一下，也就是发布之前要给我确认一下；确认没问题了，再发布」
  → **两次确认制**：① 标题/文案审核（已完成，用户回「OK」）② 成片确认 → 才发布。

素材（一条选题、四个账号，同一主题）：
  大号   IMG_7239.mov          496.39s / 1080×1920（rotation -90，竖拍）
  小号1  2026-10-14 08-20-47.mp4  503.53s / 1920×1080
  小号2  2026-10-14 08-20-48.mp4  503.43s / 1920×1080
  企业号 MVI_4445.MOV          500.23s / 1280×720（pcm 音轨，−17.1 dB 偏大）
  另有 大号/IMG_7238.JPG（2316×3088 人像照）→ 大号 3:4 封面走 gpt-image-2 图生图

选题：学员群里有人质疑「我没什么技术，真有技术早就发大财了」→ 展开讲
  「外贸做得好的没空出来搞培训」+「但该花的钱要花」+「谷歌广告贵慢、要养 1~3 个月数据」。
"""
import os

ROOT = r'E:\自动剪辑\1014'
SRC_ROOT = r'G:\0 视频未剪辑\1014'
SRC_TRANS = os.path.join(ROOT, '_shared', 'src')
OUT = r'E:\DSH\自动剪辑DS\_pub_1014'
SPECS = r'E:\DSH\自动剪辑DS\_1014_specs.json'

ACCOUNTS = {
    '大号': ('68ab1882739266ada844363b', 'dh', ['douyin', 'xhs', 'sph', 'bili', 'ks']),
    '小号1': ('6a3a6f5eb5d8f311f20faa9d', 'x1', ['douyin', 'xhs', 'sph', 'youtube']),
    '小号2': ('6aa0b0713e00a31cb82eee33', 'x2', ['douyin', 'xhs', 'sph']),
    # 2026-10-14 用户确认：企业号组里的小红书**已换成「老秦聊外贸运营」**
    # （`6abc6ca881c21fa25e4f4017`，groups 里就是企业号组 69e5c7238f77f8bd2b7ea403）；
    # 旧的「杭州太有科技」`6aa54e0fc25b5d121bcefcd5` 已删除，**不用再管**。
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
# 账号重新授权会换 ID；**发布前**必须跑 `--stage accounts` 用实时列表核对。
PLAT_OVERRIDE = {
    ('大号', 'douyin'): ('6ac99eba68f980e059c6797b', '老秦讲外贸运营'),
    ('小号1', 'douyin'): ('6a6be8c62442841a7a1ca917', '老秦聊外贸'),
    ('小号1', 'xhs'): ('6a6aa6ec2442841a7a116e8a', '老秦聊外贸'),
    ('小号1', 'sph'): ('6aad42d41fd718b24ef8eda6', '老秦聊外贸'),
    ('小号2', 'douyin'): ('6aa61dd744a35ecdcee8af46', '老秦外贸出海笔记'),
    ('小号2', 'xhs'): ('6aa55749fcbd7ef032d2df56', '老秦社媒外贸出海笔记'),
    ('小号2', 'sph'): ('6ac8431a659c7e5886b9f2bd', '老秦社媒外贸出海笔记'),
    ('企业号', 'douyin'): ('69e5ce4b382b61429226fcf5', '杭州太有科技官方号'),
    # 2026-10-14 用户确认：企业号小红书 = 老秦聊外贸运营（旧「杭州太有科技」已删）
    ('企业号', 'xhs'): ('6abc6ca881c21fa25e4f4017', '老秦聊外贸运营'),
}

IP = {
    'name': '老秦',
    'identity_or_domain': '外贸数字营销（8 年一线实操）',
    'achievements': '8年一线实操经验；现役新能源头部企业外贸运营主管',
    'display_version': '老秦 · 8 年外贸运营实操',
    'credentials': ['8年外贸运营实操经验', '新能源头部企业外贸运营主管'],
}

PAIRS = [
    ('T1', '大号', 'IMG_7239', 'IMG_7239.mov'),
    ('T1', '小号1', '2026-10-14 08-20-47', '2026-10-14 08-20-47.mp4'),
    ('T1', '小号2', '2026-10-14 08-20-48', '2026-10-14 08-20-48.mp4'),
    ('T1', '企业号', 'MVI_4445', 'MVI_4445.MOV'),
]

DAHAO_PHOTO = 'IMG_7238.JPG'
SKIP = []
PROJ_PREFIX = '1014'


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
    n = 0
    for j in jobs():
        n += len(j['plats'])
        print(f"{j['topic']} {j['acct']:<4} {j['stem']:<22} {','.join(j['plats'])}  "
              f"存在={os.path.exists(j['src'])}  photo={(j['photo'] or '-')[-18:]}")
    print('合计', len(jobs()), '条；潜在发布任务', n)
