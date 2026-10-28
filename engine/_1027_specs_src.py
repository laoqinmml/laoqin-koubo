# -*- coding: utf-8 -*-
"""1027 specs：3 选题 × 账号 = 11 条。

T1「外贸不是翻身的救命稻草」**要插两张截图，各 2 秒**（用户 2026-10-27 指定）：
口播在 26.55s 说「那你可以看一下这两张截图啊」，两张图就接在这句之后连续放。
截图内容就是那条粉丝私信（36 岁、几十个外债、上夜班、问要不要报课）。

口径照旧：
- 标题：同一选题**大号定意思**，其余账号换表述；
- 封面每行 4–7 字，同一行尽量不混英文（混排会让 3:4 封面两行宽度不齐）；
- 文案一到两句、复述片中金句；违禁原词 `谷歌`→`谷^哥`、`WhatsApp`→`W^A`、`fb`→`F^B`。
"""
import io
import json
import sys
sys.stdout.reconfigure(encoding='utf-8')
SPECS = r'E:\DSH\自动剪辑DS\_1027_specs.json'
SRC = r'G:\0 视频未剪辑\1027'
IMG_A = r'G:\0 视频未剪辑\1027\2d55c42ecfbbe5a301f8af0d96f40768.png'   # 私信：想靠外贸翻身 先停一下
IMG_B = r'G:\0 视频未剪辑\1027\58d17c0541905b3d6fd17bf693c23918.png'   # 私信：36 岁，几十个外债

TERMS = {
    'fb': 'F^B', 'facebook': 'F^B',
    'whatsapp': 'W^A', "what's app": 'W^A', 'whatapp': 'W^A',
    'google': '谷^哥', '谷歌': '谷^哥',
    'ins': 'INS', 'b端': 'B端', 'c端': 'C端',
}

BODY = {
    'T1': '外贸真不是你翻身的救命稻草。这个粉丝 36 岁、手里几十个外债、上着夜班，我跟他说的很直白，先把债搞定，真想学就去找家外贸公司实习。',
    'T2': '外贸做多久能赚到钱，我拿手头三个项目说。卷帘那个项目真正赚钱差不多半年起，但前面那一年你得熬得住，生意不是线性的。',
    'T3': 'F^B 现在的风控，最严的是 BM。主页和 INS 账号别把所有权放进去，一旦 BM 被封就全卡死，只能等封了再哭。',
}
TAGS = {
    'T1': ['外贸', '翻身', '负债', '外贸创业', '外贸培训', '劝退', 'B端获客', '外贸干货', '出海', '普通人'],
    'T2': ['外贸', '外贸赚钱', '外贸创业', '项目复盘', '义乌', '外贸获客', 'B端获客', '外贸干货', '出海', '生意'],
    'T3': ['F^B', '风控', 'BM', '账号安全', '绿通号', '外贸获客', 'B端获客', '外贸干货', '出海', '广告投放'],
}

T = {
    'T1': {
        '大号': (['外贸不是你', '救命稻草'], '外贸真不是你翻身的救命稻草',
                 '外贸真不是普通人翻身的救命稻草', '不是救命稻草'),
        '小号1': (['别靠外贸翻身', '先想清楚'], '外贸不是你翻身的救命稻草',
                  '外贸不是你翻身的救命稻草，别指望', '别当救命稻草'),
        '企业号': (['人到中年', '外贸帮不了'], '人到中年想翻身，外贸帮不了你',
                   '人到中年想翻身，外贸帮不了你', '外贸帮不了你'),
    },
    'T2': {
        '大号': (['外贸做多久', '才能赚钱'], '外贸做多久才能赚到钱',
                 '外贸做多久才能赚到钱，三个项目讲清', '多久才能赚钱'),
        '小号1': (['多久能赚到', '第一桶金'], '外贸干多久才能赚到钱',
                  '外贸干多久才能赚到钱，一年起步', '干多久能赚钱'),
        '小号2': (['外贸多久', '能见到钱'], '外贸做多长时间才能赚钱',
                  '外贸做多长时间才能赚钱，三个项目', '做多久才赚钱'),
        '企业号': (['三个项目', '讲清周期'], '外贸多久才能赚到钱',
                   '外贸多久才能赚到钱，三个项目讲', '多久能赚到钱'),
    },
    'T3': {
        '大号': (['风控又紧了', '这三点注意'], 'F^B 风控又紧了，这三点注意',
                 'F^B 风控又紧了，这三点必须注意', '这三点要注意'),
        '小号1': (['账号风控严', '别踩这三坑'], 'F^B 风控又变严了，这三点要注意',
                  'F^B 风控又变严了，这三点要留意', '这三点要留意'),
        '小号2': (['风控越来越严', '先看这三条'], 'F^B 风控又严了，这三点得看',
                  'F^B 风控又严了，这三点别踩', '这三点别踩坑'),
        '企业号': (['风控这三条', '一定要看'], 'F^B 风控又紧了，这三点务必注意',
                   'F^B 风控又紧了，这三点务必留意', '务必注意这三点'),
    },
}

AUTO = {
    '大号': {'pause_trim_min': 1.5, 'pause_keep': 0.7},
    '小号1': {'pause_trim_min': 1.4, 'pause_keep': 0.8},
    '小号2': {'pause_trim_min': 1.6, 'pause_keep': 0.6},
    '企业号': {'pause_trim_min': 1.3, 'pause_keep': 0.7},
}
COVER_AT = {'T1': 45.0, 'T2': 45.0, 'T3': 40.0}

specs = {}
for topic, per in T.items():
    for acct, (ct, t_dy, t_xhs, t_short) in per.items():
        s = {
            'account_note': ('保留拍摄原始开头；'
                             + ('不加 BGM；' if acct == '大号' else 'BGM %s −28dB；' % acct)
                             + ('3:4 封面用 IMG_7338 人像生图' if acct == '大号'
                                else '3:4 封面走模板')),
            'cover_title': ct,
            'cover_emphasis': [ct[1]],
            'topic_line_1': [{'text': ct[0], 'weight': 'strong'}],
            'topic_line_2': [{'text': ct[1], 'weight': 'accent'}],
            'auto_opts': AUTO[acct],
            'terms_extra': TERMS,
            'copy': {'title': t_dy, 'title_xhs': t_xhs, 'short_title': t_short,
                     'body': BODY[topic], 'tags': list(TAGS[topic])},
            'cover_at': COVER_AT[topic],
            'subtitle_style': 'B_stronger_shadow',
        }
        if acct == '大号':
            s['photo'] = r'G:\0 视频未剪辑\1027\大号\IMG_7338.JPG'
            s['cover3x4'] = 'imagegen'
            s['cover3x4_fallback'] = 'template'
        else:
            s['cover3x4'] = 'template'
            s['cover3x4_fallback'] = 'template'
        if topic == 'T1':
            s['insert_images'] = [
                {'file': IMG_A, 'duration': 2.0},
                {'file': IMG_B, 'duration': 2.0},
            ]
            s['insert_at'] = '两张截图'
        specs[f'{topic}|{acct}'] = s

json.dump(specs, io.open(SPECS, 'w', encoding='utf-8', newline='\n'),
          ensure_ascii=False, indent=1)

bad = 0
for k, s in specs.items():
    n = [len(x) for x in s['cover_title']]
    c = s['copy']
    ok = (all(4 <= x <= 7 for x in n) and 8 <= sum(n) <= 14 and len(c['tags']) == 10
          and 40 <= len(c['body']) <= 160 and len(c['title']) <= 22
          and len(c['title_xhs']) <= 20 and len(c['short_title']) <= 8)
    if not ok:
        bad += 1
        print('** %-9s 每行%s 合计%2d 正文%d 抖音%d 小红书%d 短%d'
              % (k, n, sum(n), len(c['body']), len(c['title']),
                 len(c['title_xhs']), len(c['short_title'])))
print('条目 %d | 不合规 %d | 带插图 %d 条'
      % (len(specs), bad, sum(1 for v in specs.values() if 'insert_images' in v)))
