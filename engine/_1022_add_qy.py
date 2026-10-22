# -*- coding: utf-8 -*-
"""1022：补充企业号 9 条的 specs（封面标题、话题锁、三档标题、正文、标签）。

- 封面每行 4–7 字，**同一行里不要只在一行混英文**（会触发 3:4 封面等宽门）：
  T1/T3/T5/T6/T7/T8/T9 用纯中文；T4 两行都是「4 汉字 + 3 个字母」，宽度天然一致。
- 文案沿用该选题已有的正文（与小号一致），标题按企业号口吻另写，意思不变。
"""
import io
import json
import sys
sys.stdout.reconfigure(encoding='utf-8')
SPECS = r'E:\DSH\自动剪辑DS\_1022_specs.json'

# 企业号：封面两行 / 抖音 / 小红书 / 短标题 / 正文（沿用同选题）/ 标签
QY = {
    'T1': (['官方出手了', '门槛更高了'],
           'W^A 官方出 AI，门槛只会更高',
           'W^A 官方也上了 AI，账号门槛更高了',
           '门槛更高了',
           ['W^A', '账号安全', 'API账号', '外贸获客', 'B端获客',
            '社媒获客', '外贸工具', '出海', '外贸干货', '外贸运营']),
    'T2': (['中年失业', '外贸不是捷径'],
           '中年失业做外贸，先看退税这关',
           '中年失业做外贸不是捷径，先看退税',
           '外贸不是捷径',
           ['中年失业', '外贸创业', '退税', '外贸SOHO', '外贸获客',
            'B端获客', '外贸干货', '出海', '副业', '职场']),
    'T3': (['接班这一代', '保平就很好'],
           '厂二代接班，能保平就是本事',
           '厂二代接班，能保平就已经是本事',
           '保平就很好',
           ['厂二代', '接班', '家族企业', '外贸', '内卷',
            '制造业', 'B端获客', '外贸干货', '出海', '创业']),
    'T4': (['图册要发PDF', '千万别发PPT'],
           '给客户发图册，用 PDF 别用 PPT',
           '产品图册要用 PDF，别用 PPT',
           '别发PPT',
           ['产品图册', 'PDF', '外贸细节', '外贸工具', '客户沟通',
            'B端获客', '外贸干货', '出海', '外贸新人', '外贸运营']),
    'T5': (['外贸不是', '翻身捷径'],
           '想靠外贸翻身，劝你先停一下',
           '外贸不是翻身捷径，没资源别进来',
           '不是捷径',
           ['外贸', '劝退', '外贸创业', '外贸获客', '供应链',
            'B端获客', '外贸干货', '出海', '创业', '副业']),
    'T6': (['二代做外贸', '先算清账'],
           '二代做外贸，先算清账再动手',
           '厂二代做外贸，先算清账再谈获客',
           '先算清账',
           ['厂二代', '外贸', '财务规划', '外贸团队', '选品',
            '外贸获客', 'B端获客', '外贸干货', '出海', '创业']),
    'T7': (['工厂老板', '别事事亲为'],
           '工厂老板做外贸，别事事亲为',
           '工厂老板做外贸，别事事亲为',
           '别事事亲为',
           ['工厂', '外贸', '外贸团队', '获客', 'B端获客',
            '外贸运营', '制造业', '外贸干货', '出海', '创业']),
    'T8': (['副业做外贸', '先别开公司'],
           '副业做外贸，先别急着开公司',
           '外贸当副业，先别急着开公司',
           '先别开公司',
           ['外贸', '副业', '打工人', '掮客', '外贸获客',
            'B端获客', '外贸创业', '外贸干货', '出海', '信息差']),
    'T9': (['谷^哥广告', '自动采纳关掉'],
           '谷^哥广告的自动采纳，关掉',
           '谷^哥广告自动化，自动采纳建议关掉',
           '自动采纳关掉',
           ['谷^哥广告', '广告自动化', 'AI Max', '外贸获客', 'B端获客',
            '外贸运营', '广告投放', '外贸干货', '出海', '投产比']),
}

AUTO = {'pause_trim_min': 1.3, 'pause_keep': 0.7}
COVER_AT = {'T1': 45.0, 'T2': 40.0, 'T3': 40.0, 'T4': 40.0, 'T5': 40.0,
            'T6': 40.0, 'T7': 40.0, 'T8': 40.0, 'T9': 40.0}

d = json.load(io.open(SPECS, encoding='utf-8'))
added = 0
for topic, (ct, t_dy, t_xhs, t_short, tags) in QY.items():
    ref = d.get('%s|小号1' % topic) or d.get('%s|小号2' % topic)
    body = ref['copy']['body']
    key = '%s|企业号' % topic
    d[key] = {
        'account_note': '保留拍摄原始开头；BGM 企业号 −28dB；气口档 >1.3s 剪到留 0.7s',
        'cover_title': ct,
        'cover_emphasis': [ct[1]],
        'topic_line_1': [{'text': ct[0], 'weight': 'strong'}],
        'topic_line_2': [{'text': ct[1], 'weight': 'accent'}],
        'auto_opts': dict(AUTO),
        'terms_extra': ref.get('terms_extra') or {},
        'copy': {'title': t_dy, 'title_xhs': t_xhs, 'short_title': t_short,
                 'body': body, 'tags': tags},
        'cover_at': COVER_AT[topic],
        'subtitle_style': 'B_stronger_shadow',
    }
    added += 1
json.dump(d, io.open(SPECS, 'w', encoding='utf-8', newline='\n'),
          ensure_ascii=False, indent=1)

bad = 0
for k in ['%s|企业号' % t for t in QY]:
    s = d[k]
    n = [len(x) for x in s['cover_title']]
    c = s['copy']
    ok = (all(4 <= x <= 7 for x in n) and 8 <= sum(n) <= 14 and len(c['tags']) == 10
          and 40 <= len(c['body']) <= 160 and len(c['title']) <= 22
          and len(c['title_xhs']) <= 20 and len(c['short_title']) <= 8)
    if not ok:
        bad += 1
    print('%-10s %-12s+%-12s 每行%s 合计%2d | 正文%3d | 抖音%2d 小红书%2d 短%2d | %s'
          % (k, s['cover_title'][0], s['cover_title'][1], n, sum(n), len(c['body']),
             len(c['title']), len(c['title_xhs']), len(c['short_title']),
             'OK' if ok else '**检查**'))
print('新增', added, '条 | 不合规', bad, '| specs 总条目', len(d))
