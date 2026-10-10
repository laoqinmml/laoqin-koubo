# -*- coding: utf-8 -*-
"""1010 批次（单条素材，用户直接上传 IMG_7206.MOV 并说「剪辑 立刻发布」）。

与 `_0923_jobs.py` / `_0930_jobs.py` / `_1009_jobs.py` 同接口，供 `_0923_batch.py` 复用
（环境变量 `DSH_BATCH=1010` 切换引擎加载哪个 jobs 模块）。

2026-10-10 实况：
  素材是**用户直接拖进来的单个文件**（不是 G 盘日期文件夹），所以没有「账号子文件夹」
  可推断归属 —— 用户当次明确指定 **大号**：
    大号\\IMG_7206.MOV   1920×1080  30fps  H.264 BT.709 SDR  AAC 立体声  83.00s
  色彩正常（bt709/bt709/bt709），按 2026-09-20 规则**不做任何调色/转码**。
  源文件已复制到 `E:\\自动剪辑\\1010\\大号\\IMG_7206.MOV`（素材只读，不改原件）。

发布口径（大号组 5 平台，用户当次指定「立刻发布」）：
  抖音 / 小红书 / 视频号 / 哔哩哔哩 / 快手；**不含 YouTube**（只发小号）。
  大号 → 保留拍摄时原始开头顺序（不前置金句）、不加背景音乐。
  本批是**单条**，所以直接即时发布（不带 scheduledTime）；快手 / B站 本就不吃平台侧定时。
"""
import os

ROOT = r'E:\自动剪辑\1010'
SRC_ROOT = r'E:\自动剪辑\1010'          # 素材就在批次目录内的「大号」子文件夹
SRC_TRANS = os.path.join(ROOT, '_shared', 'src')
OUT = r'E:\DSH\自动剪辑DS\_pub_1010_单条'
SPECS = r'E:\DSH\自动剪辑DS\_1010_单条_specs.json'

ACCOUNTS = {
    # ⚠️ 2026-10-10 实测：大号抖音账号 `6aa24b4cd3c3322e7d756e97`
    #   （老秦外贸运营手记 杭州线下）**已不在 `yxer accounts list 抖音` 的实时列表里**，
    #   只剩 杭州太有科技官方号 / 老秦外贸出海笔记 / 老秦聊外贸 三个。
    #   该账号 2026-10-09 就被平台「视频投稿功能已封禁」，现在连授权都没了。
    #   → 本次**跳过抖音**，先发其余 4 个平台；用户在蚁小二里重新授权后，
    #     把 'douyin' 加回下面的列表、并（如需要）在 PLAT_OVERRIDE 里更新新 ID 即可补发。
    '大号': ('68ab1882739266ada844363b', 'dh',
             ['xhs', 'sph', 'bili', 'ks']),
}

PLAT = {
    'douyin': ('抖音', '抖音', '6aa24b4cd3c3322e7d756e97', '老秦外贸运营手记 杭州线下'),
    'xhs': ('小红书', '小红书', '6a6aa6833bc5d1b566381d6a', '老秦外贸运营手记'),
    'sph': ('视频号', '视频号', '6aad420a1acbdd9ffe7a50f7', '老秦外贸运营手记'),
    'bili': ('哔哩哔哩', '哔哩哔哩', '68b681c4af52ab5003f4fafa', '老秦外贸运营手记'),
    'ks': ('快手', '快手', '6a6aa6492442841a7a116632', '老秦外贸运营手记'),
    'youtube': ('Youtube', '油^管', '6a5832dff0b54a4beb254321', '老秦外贸运营记'),
}
# 大号不需要覆盖：账号 ID 与 PLAT 默认值一致。
# ⚠️ 发布前 `--stage accounts` 会拿 `yxer accounts list` 实时核对，账号换 ID 会在那里被拦。
# ⚠️ 已知：大号抖音「老秦外贸运营手记 杭州线下」在 2026-10-09 实测**视频投稿功能被封禁**
#    （publish.ok=True 但 platform 侧 publishId 为空）。预计这条抖音仍会真失败，属账号侧问题。
PLAT_OVERRIDE = {}

IP = {
    'name': '老秦',
    'identity_or_domain': '外贸数字营销（8 年一线实操）',
    'achievements': '8年一线实操经验；现役新能源头部企业外贸运营主管',
    'display_version': '老秦 · 8 年外贸运营实操',
    'credentials': ['8年外贸运营实操经验', '新能源头部企业外贸运营主管'],
}

# (选题, 账号, stem, 源文件名) —— 单条
PAIRS = [
    ('T1', '大号', 'IMG_7206', 'IMG_7206.MOV'),
]

# 大号子文件夹里没有单独人像照片 → 3:4 封面走模板
DAHAO_PHOTO = None

PROJ_PREFIX = '1010'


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
