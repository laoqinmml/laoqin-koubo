# -*- coding: utf-8 -*-
"""1022：补充大号 9 条的 specs。

大号口径：**同一选题里大号定意思**，所以标题用更「给结论」的说法，小号/企业号只换表述。
本轮大号**没有人像照**（`大号` 目录只有 9 个 .mov），所以 3:4 封面走模板（cover3x4=template），
不触发 gpt-image-2 生图。

封面每行 4–7 字；两行尽量避免「一行中文一行英文」的混排（会触发 3:4 封面等宽门），
T4 两行都是「4 汉字 + 3 个字母」，宽度天然一致。
"""
import io
import json
import sys
sys.stdout.reconfigure(encoding='utf-8')
SPECS = r'E:\DSH\自动剪辑DS\_1022_specs.json'

DAHAO = {
    'T1': (['官方下场了', '门槛更高了'],
           'W^A 官方也出了 AI，门槛只会更高',
           'W^A 官方也出了 AI，账号门槛更高了',
           '门槛更高了',
           ['W^A', '账号安全', 'API账号', '外贸获客', 'B端获客',
            '社媒获客', '外贸工具', '出海', '外贸干货', '外贸运营']),
    'T2': (['失业想翻身', '外贸不是捷径'],
           '中年失业想靠外贸翻身，先看退税这关',
           '中年失业想靠外贸翻身，先看这一关',
           '外贸不是捷径',
           ['中年失业', '外贸创业', '退税', '外贸SOHO', '外贸获客',
            'B端获客', '外贸干货', '出海', '副业', '职场']),
    'T3': (['厂二代接班', '守得住就赢'],
           '厂二代接班，守得住就已经赢了',
           '厂二代接班，守得住比做大更难',
           '守得住就赢',
           ['厂二代', '接班', '家族企业', '外贸', '内卷',
            '制造业', 'B端获客', '外贸干货', '出海', '创业']),
    'T4': (['图册要发PDF', '不要再发PPT'],
           '给客户发图册，用 PDF 不要用 PPT',
           '产品图册要用 PDF，不要再用 PPT',
           '别用PPT',
           ['产品图册', 'PDF', '外贸细节', '外贸工具', '客户沟通',
            'B端获客', '外贸干货', '出海', '外贸新人', '外贸运营']),
    'T5': (['想靠外贸翻身', '先停一下'],
           '想靠外贸翻身，我劝你先停一下',
           '外贸不是翻身捷径，没资源先别进来',
           '先停一下',
           ['外贸', '劝退', '外贸创业', '外贸获客', '供应链',
            'B端获客', '外贸干货', '出海', '创业', '副业']),
    'T6': (['厂二代做外贸', '先算清楚账'],
           '厂二代做外贸，先把账算清楚',
           '厂二代做外贸，第一步先把账算清楚',
           '先算清楚账',
           ['厂二代', '外贸', '财务规划', '外贸团队', '选品',
            '外贸获客', 'B端获客', '外贸干货', '出海', '创业']),
    'T7': (['工厂老板做外贸', '别自己全干'],
           '工厂老板做外贸，别自己全干',
           '工厂老板做外贸，别自己事无巨细',
           '别自己全干',
           ['工厂', '外贸', '外贸团队', '获客', 'B端获客',
            '外贸运营', '制造业', '外贸干货', '出海', '创业']),
    'T8': (['外贸当副业', '先做掮客'],
           '外贸当副业，先从掮客做起',
           '外贸当副业，先从掮客做起最稳',
           '先做掮客',
           ['外贸', '副业', '打工人', '掮客', '外贸获客',
            'B端获客', '外贸创业', '外贸干货', '出海', '信息差']),
    'T9': (['自动采纳建议', '直接关掉'],
           '谷^哥广告的自动采纳，直接关掉',
           '谷^哥广告自动化，自动采纳建议直接关掉',
           '自动采纳关掉',
           ['谷^哥广告', '广告自动化', 'AI Max', '外贸获客', 'B端获客',
            '外贸运营', '广告投放', '外贸干货', '出海', '投产比']),
}

COVER_AT = {'T1': 45.0, 'T2': 40.0, 'T3': 40.0, 'T4': 40.0, 'T5': 40.0,
            'T6': 40.0, 'T7': 40.0, 'T8': 40.0, 'T9': 40.0}

d = json.load(io.open(SPECS, encoding='utf-8'))
added = 0
for topic, (ct, t_dy, t_xhs, t_short, tags) in DAHAO.items():
    ref = d.get('%s|小号1' % topic) or d.get('%s|企业号' % topic)
    body = ref['copy']['body']
    k = '%s|大号' % topic
    d[k] = {
        'account_note': '保留拍摄原始开头；大号不加 BGM；气口档 >1.5s 剪到留 0.7s；3:4 封面走模板（无配人像照）',
        'cover_title': ct,
        'cover_emphasis': [ct[1]],
        'topic_line_1': [{'text': ct[0], 'weight': 'strong'}],
        'topic_line_2': [{'text': ct[1], 'weight': 'accent'}],
        'auto_opts': {'pause_trim_min': 1.5, 'pause_keep': 0.7},
        'terms_extra': ref.get('terms_extra') or {},
        'copy': {'title': t_dy, 'title_xhs': t_xhs, 'short_title': t_short,
                 'body': body, 'tags': tags},
        'cover_at': COVER_AT[topic],
        'cover3x4': 'template',            # 没有人像照 → 不跑 gpt-image-2
        'cover3x4_fallback': 'template',
        'subtitle_style': 'B_stronger_shadow',
    }
    added += 1
json.dump(d, io.open(SPECS, 'w', encoding='utf-8', newline='\n'),
          ensure_ascii=False, indent=1)

bad = 0
for t in DAHAO:
    s = d['%s|大号' % t]
    n = [len(x) for x in s['cover_title']]
    c = s['copy']
    ok = (all(4 <= x <= 7 for x in n) and 8 <= sum(n) <= 14 and len(c['tags']) == 10
          and 40 <= len(c['body']) <= 160 and len(c['title']) <= 22
          and len(c['title_xhs']) <= 20 and len(c['short_title']) <= 8)
    if not ok:
        bad += 1
    print('%-9s %-12s+%-12s 每行%s 合计%2d | 正文%3d | 抖音%2d 小红书%2d 短%2d | %s'
          % ('T%s|大号' % t[1:], s['cover_title'][0], s['cover_title'][1], n, sum(n),
             len(c['body']), len(c['title']), len(c['title_xhs']), len(c['short_title']),
             'OK' if ok else '**检查**'))
print('新增大号', added, '条 | 不合规', bad, '| specs 总条目', len(d))
