# -*- coding: utf-8 -*-
"""1014 批次 specs（**已通过用户第一步审核**，2026-10-14 用户回「OK」）。

一条选题、四个账号；四个账号**同一意思、只换表述**：
  「外贸真正做得好的人，不会出来卖课/搞培训；出来讲的多半自己外贸没做好」
+ 「但该花的钱要花」+「谷歌广告贵慢、要养 1~3 个月数据」。

封面标题（用户逐条确认过，小号1 是用户亲自改的版本）：
  大号   外贸做得好 / 谁还搞培训
  小号1  卖课的     / 比做外贸的多     ← 用户 2026-10-14 指定
  小号2  外贸做得好 / 都在闷声赚
  企业号 做得好的外贸人 / 没空卖课

口径沿用 2026-10-13 三条：① 保留拍摄原始开头（取消金句提前）② 大号不加 BGM、其余加（−28dB）
③ 片内插图若用则每张 ≥1s（本批不插图）。
"""
import io
import json
import os
import sys
sys.stdout.reconfigure(encoding='utf-8')
SPECS = r'E:\DSH\自动剪辑DS\_1014_specs.json'

TERMS = {
    'fb': 'F^B', 'facebook': 'F^B', 'seo': 'SEO', 'whatsapp': 'W^A',
    'google': '谷^哥', '谷歌': '谷^哥', 'ai': 'AI', 'b端': 'B端', 'c端': 'C端',
    'tiny budget': 'tiny budget', 'budget': 'budget',
}

COVER = {
    '大号': (['外贸做得好', '谁还搞培训'], ['谁还搞培训']),
    '小号1': (['卖课的', '比做外贸的多'], ['卖课的']),
    '小号2': (['外贸做得好', '都在闷声赚'], ['都在闷声赚']),
    '企业号': (['做得好的外贸人', '没空卖课'], ['没空卖课']),
}
LOCK = {
    '大号': ([('外贸做得好', 'strong'), ('谁还搞培训', 'light')], [('该花的钱要花', 'accent')]),
    '小号1': ([('卖课的', 'strong'), ('比做外贸的多', 'light')], [('该花的钱要花', 'accent')]),
    '小号2': ([('外贸做得好', 'strong'), ('都在闷声赚', 'light')], [('该花的钱要花', 'accent')]),
    '企业号': ([('做得好的外贸人', 'strong'), ('没空卖课', 'light')], [('该花的钱要花', 'accent')]),
}
AUTO = {  # 四个账号气口档各不相同 → 音轨时间轴天然有差异
    '大号': {'pause_trim_min': 1.5, 'pause_keep': 0.7},
    '小号1': {'pause_trim_min': 1.4, 'pause_keep': 0.8},
    '小号2': {'pause_trim_min': 1.6, 'pause_keep': 0.6},
    '企业号': {'pause_trim_min': 1.3, 'pause_keep': 0.7},
}
COPY = {
    '大号': {
        'title': '外贸做得好的，没时间出来搞培训',
        'title_xhs': '外贸做得好的都在闷声赚钱，看不上培训',
        'short_title': '做得好谁卖课',
        'body': ('群里有人质疑我：没什么技术，真有技术早就发大财了。这话一半是对的——'
                 '我做的是运营，业务确实不算懂。\n'
                 '但外贸真正做得好的，没时间出来搞培训；头部做外贸运营的，要么压根没做外贸，'
                 '要么做得不咋地，培训反倒占收入大头。\n'
                 '该花的钱还得花：我这些年光谷歌获客的培训就花了三四万，'
                 '卡住你的往往就那一两个点，有人点拨一下就通了。'),
        'tags': ['外贸运营', '外贸培训', '谷歌广告', '独立站', '外贸获客',
                 'B端获客', '外贸创业', '谷歌SEO', '外贸干货', '外贸选品'],
    },
    '小号1': {
        'title': '卖课的比做外贸的多，这话不假',
        'title_xhs': '卖课的比做外贸的还多，为什么',
        'short_title': '卖课多过做外贸',
        'body': ('卖课的比做外贸的多，为什么？\n'
                 '因为真做得好的，看不上培训那三瓜俩枣；出来讲的，要么压根没做外贸，'
                 '要么自己做得不咋地。\n'
                 '群里有人说「真有技术早就发大财了」，这话一半对：做得好的老外贸人'
                 '一单赚百来万是有的，但那轮不到普通人。\n'
                 '可该学的还得学。我谷歌获客的培训前后花了三四万，'
                 '卡住的就那一两个点，点拨一下就通。'),
        'tags': ['外贸培训', '谷歌广告', '外贸技术', '外贸获客', 'B端获客',
                 '外贸创业', '独立站', '外贸干货', '中年创业', '外贸运营'],
    },
    '小号2': {
        'title': '外贸做得好的人，都在闷声赚',
        'title_xhs': '外贸做得好的人，为什么不出来卖课',
        'short_title': '做得好不卖课',
        'body': ('外贸做得好的人，为什么不出来卖课？\n'
                 '因为真做得好的，看不上培训那点钱；出来讲课的，要么压根没做外贸，'
                 '要么自己做得不咋地，培训反而是收入大头。\n'
                 '但换个角度，该花的钱要花，花钱学别人现成的经验效率最高。\n'
                 '我自己在谷歌获客上花的培训费不下三四万，卡住的往往就一两个点，'
                 '点拨一下就通了。'),
        'tags': ['外贸运营', '外贸培训', '谷歌广告', '外贸获客', 'B端获客',
                 '独立站', '外贸干货', '外贸冷知识', '外贸创业', '外贸选品'],
    },
    '企业号': {
        'title': '外贸做得好的没空卖课，但这钱该花',
        'title_xhs': '外贸做得好的为什么不卖课，听完就懂',
        'short_title': '该花的钱要花',
        'body': ('外贸做得好的，没空出来卖课，这判断基本成立；但不代表不用花钱学。\n'
                 '我这些年投在谷歌获客学习上的费用不下三四万，自己早就懂，'
                 '真正卡住的就是一两个点，有经验的人点拨一下就通。\n'
                 '另外提醒：谷歌广告很慢，要 1~3 个月积累数据，'
                 '第一个月单次转化费用上千都正常，预算 500 元/天在海外投手眼里连 tiny budget 都不到。'),
        'tags': ['谷歌广告', '外贸培训', '外贸运营', 'B端获客', '独立站',
                 '外贸获客', '谷歌SEO', '外贸干货', '出海营销', '预算管理'],
    },
}
COVER_AT = {'大号': 62.0, '小号1': 40.0, '小号2': 48.0, '企业号': 40.0}

specs = {}
for acct in ('大号', '小号1', '小号2', '企业号'):
    ct, ce = COVER[acct]
    l1, l2 = LOCK[acct]
    s = {
        'account_note': ('保留拍摄原始开头（2026-10-13 起取消金句提前）；'
                         + ('不加 BGM；' if acct == '大号' else 'BGM %s −28dB；' % acct)
                         + '气口档 >%ss 剪到留 %ss' % (AUTO[acct]['pause_trim_min'],
                                                    AUTO[acct]['pause_keep'])),
        'cover_title': ct,
        'cover_emphasis': ce,
        'topic_line_1': [{'text': t, 'weight': w} for t, w in l1],
        'topic_line_2': [{'text': t, 'weight': w} for t, w in l2],
        'auto_opts': AUTO[acct],
        'terms_extra': TERMS,
        'copy': COPY[acct],
        'cover_at': COVER_AT[acct],
        'subtitle_style': 'B_stronger_shadow',
    }
    if acct == '大号':
        s['cover_outfit'] = ('严格沿用参考照片里的真实穿着：卡其色/浅棕绿色衬衫、黑色方框眼镜，'
                             '颜色款式要与参考照片一致，不要改成别的衣服，不加图案不加Logo')
        s['cover3x4_fallback'] = 'template'
    specs[f'T1|{acct}'] = s

json.dump(specs, io.open(SPECS, 'w', encoding='utf-8', newline='\n'),
          ensure_ascii=False, indent=1)

bad = 0
for k, s in specs.items():
    n = [len(x) for x in s['cover_title']]
    lock = ''.join(x['text'] for x in s['topic_line_1'] + s['topic_line_2'])
    body = len(s['copy']['body'].replace('\n', ''))
    ok = (all(4 <= x <= 6 for x in n) and 8 <= sum(n) <= 12
          and not any(c in lock for c in '·•‧・|')
          and 100 <= body <= 160 and len(s['copy']['tags']) == 10)
    if not ok:
        bad += 1
    print('%-9s %-8s+%-8s =%2d字 正文%3d字 %s'
          % (k, s['cover_title'][0], s['cover_title'][1], sum(n), body,
             'OK' if ok else '**检查**'))
print('不合规', bad, '项')
