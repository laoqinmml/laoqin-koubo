# -*- coding: utf-8 -*-
"""1013 批次 specs 生成器（**增量合并**，不动已完工的 T1「08-02-38 四版本」）。

本文件只负责 T2 / T3 两条新选题（2026-10-13 新拍素材，用户：「剪辑一下今天新拍的」）：
  T2 普通人怎么做外贸：大号 IMG_7232 / 小号1 08-14-05 / 小号2 08-14-07
  T3 宝妈怎么做外贸：  大号 IMG_7233 / 小号1 08-25-58 / 小号2 08-26-00
  （企业号本次没有视频素材，不写条目。）

差异化口径（沿用 config.md「一话题多账号」）：
  - 大号：保留拍摄原始开头（不前置金句）+ 不加 BGM + 3:4 走 gpt-image-2 图生图；
  - 小号1 / 小号2：**金句提前**，两条取**不同**金句；各加自己的 BGM（−24dB）；
  - 四条（每条选题 3 个账号）`auto_opts` 各不相同 → 音轨时间轴天然不同；
  - 封面标题 / 话题锁 / 文案 逐条各写一套。

用法：`python -u _1013_specs_new.py`（合并写回 `_1013_specs.json`）
"""
import io
import json
import os
import sys
sys.stdout.reconfigure(encoding='utf-8')

SPECS = r'E:\DSH\自动剪辑DS\_1013_specs.json'

TERMS = {
    # 术语纠正的 key **必须小写**（`_0923_batch.py` 按 lower 匹配）
    'fb': 'F^B',
    'seo': 'SEO',
    'whatsapp': 'W^A',
    'google': '谷^哥',
    '谷歌': '谷^哥',
    'ai': 'AI',
    'b端': 'B端',
    'c端': 'C端',
    'backup': 'backup',
    'skill': 'Skill',
}

NEW = {}

# ─────────────────────────── T2 普通人怎么做外贸 ───────────────────────────
NEW['T2|大号'] = {
    'account_note': '大号：保留拍摄原始开头顺序，不前置金句；不加背景音乐；气口默认档（>1.5s 剪、留 0.7s）；3:4 封面 gpt-image-2 图生图',
    'cover_title': ['普通人做外贸', '先看三件事'],
    'cover_emphasis': ['先看三件事'],
    'topic_line_1': [{'text': '想做外贸', 'weight': 'strong'},
                     {'text': '先看三件事', 'weight': 'light'}],
    'topic_line_2': [{'text': '心态 选品 获客', 'weight': 'accent'}],
    'auto_opts': {'pause_trim_min': 1.5, 'pause_keep': 0.7},
    'terms_extra': TERMS,
    'keywords': '普通人做外贸 / 选品 / 供应链 / 产业带 / F^B投流获客',
    'copy': {
        'title': '普通人做外贸别信年入百万，先把这三件事做对',
        'title_xhs': '普通人做外贸，先摆正心态再看选品和获客',
        'short_title': '普通人做外贸三件事',
        'body': ('朋友圈里讲「普通人做外贸年入百万」的，基本都是营销号。\n'
                 '我在绍兴做面料外贸这行，做得好的老外贸人一年七八十万已经算很好了，'
                 '再往上极少极少，指望靠外贸吃上百万年薪不现实。\n'
                 '普通人真正要解决的是三件事：心态先摆正，选品从身边的产业带出发，'
                 '获客挑最省钱见效最快的线上社媒投流。\n'
                 '先把这条链路跑通，剩下的边做边练。'),
        'tags': ['外贸创业', '普通人做外贸', '外贸选品', '供应链', '产业带',
                 '社媒获客', '外贸心态', 'B端获客', '外贸干货', '外贸运营'],
    },
    'cover_at': 62.0,
    'subtitle_style': 'B_stronger_shadow',
    'cover_outfit': ('严格沿用参考照片里的真实穿着：浅灰色短袖T恤、黑色方框眼镜、'
                     '深色微卷中长发，颜色款式袖长都要与参考照片一致，不要改成别的衣服，'
                     '不加图案不加Logo'),
    'cover3x4_fallback': 'template',
}

NEW['T2|小号1'] = {
    'account_note': '小号1：金句提前（「不要指望年薪百万」103.42-112.58s）；BGM 小号1；气口档 >1.4s 剪到留 0.8s',
    'cover_title': ['别信年入百万', '先跑通一单'],
    'cover_emphasis': ['先跑通一单'],
    'topic_line_1': [{'text': '外贸年入百万', 'weight': 'strong'},
                     {'text': '别信', 'weight': 'light'}],
    'topic_line_2': [{'text': '先跑通一单', 'weight': 'accent'}],
    'hook_range': [103.42, 112.58],
    'hook_text': '首先第一个心态要摆正就是刚才我讲的你不要说指望年薪百万啊指望靠外贸做外贸饭吃不可能的',
    'auto_opts': {'pause_trim_min': 1.4, 'pause_keep': 0.8},
    'terms_extra': TERMS,
    'keywords': '普通人做外贸 / 外贸年入百万 / 选品 / 供应链 / F^B投流',
    'copy': {
        'title': '普通人做外贸，先别指望年入百万',
        'title_xhs': '做外贸能年入百万吗，先看身边真实水平',
        'short_title': '别指望外贸年入百万',
        'body': ('先泼盆冷水：指望靠外贸吃上百万年薪，基本不可能。\n'
                 '我在绍兴柯桥做面料这行，认识的老外贸人里做得好的也就是老板级别，'
                 '一年七八十万已经算好年景。\n'
                 '普通业务员混五六年能到五十万，在三线城市已经算人中龙凤。\n'
                 '心态先摆正，一年四五十万、忙忙碌碌其实已经很好，'
                 '大钱要看机会，先把小钱挣明白。'),
        'tags': ['外贸收入', '外贸创业', '普通人做外贸', '外贸心态', '柯桥面料',
                 '外贸业务员', 'B端生意', '外贸干货', '外贸运营', '副业'],
    },
    'cover_at': 34.0,
    'subtitle_style': 'B_stronger_shadow',
}

NEW['T2|小号2'] = {
    'account_note': '小号2：金句提前（「多找工厂做backup」204.29-217.01s）；BGM 小号2；气口档 >1.6s 剪到留 0.6s',
    'cover_title': ['只押一家厂', '迟早做不长'],
    'cover_emphasis': ['做不长'],
    'topic_line_1': [{'text': '供应链', 'weight': 'strong'},
                     {'text': '多做备份', 'weight': 'light'}],
    'topic_line_2': [{'text': '别只押一家', 'weight': 'accent'}],
    'hook_range': [204.29, 217.01],
    'hook_text': '所以呃多做一些 backup 吧就是供应链多找一些多搞一些询盘你一个客户的这个呃资源倒过来之后呢不要指望就一家工厂而且做久了也很危险',
    'auto_opts': {'pause_trim_min': 1.6, 'pause_keep': 0.6},
    'terms_extra': TERMS,
    'keywords': '外贸供应链 / 备份工厂 / 产业带选品 / 询盘 / 外贸获客',
    'copy': {
        'title': '外贸只押一家工厂，做久了很危险',
        'title_xhs': '外贸别只合作一家工厂，多备几家更安全',
        'short_title': '外贸工厂要多备几家',
        'body': ('做外贸最怕供应链只有一条腿。\n'
                 '刚开始上来都是小客户，大厂根本不太会理你个人，关系再好也是一次两次还行，'
                 '三次四次就麻烦了。\n'
                 '所以我一般都会多找几家工厂做备份，手上有询盘也不至于被一家卡住。\n'
                 '产品尽量从身边产业带里挑，亲戚开厂、同学做这行的资源，'
                 '能用起来的先用起来。'),
        'tags': ['外贸供应链', '工厂合作', '外贸选品', '产业带', '供应商管理',
                 '外贸询盘', 'B端获客', '外贸干货', '外贸创业', '中间商'],
    },
    'cover_at': 48.0,
    'subtitle_style': 'B_stronger_shadow',
}

# ─────────────────────────── T3 宝妈怎么做外贸 ───────────────────────────
NEW['T3|大号'] = {
    'account_note': '大号：保留拍摄原始开头顺序，不前置金句；不加背景音乐；气口默认档（>1.5s 剪、留 0.7s）；3:4 封面 gpt-image-2 图生图',
    'cover_title': ['带娃中', '做外贸'],
    'cover_emphasis': ['边做外贸'],
    'topic_line_1': [{'text': '宝妈做外贸', 'weight': 'strong'},
                     {'text': '先别急', 'weight': 'light'}],
    'topic_line_2': [{'text': '很难两头兼顾', 'weight': 'accent'}],
    'auto_opts': {'pause_trim_min': 1.5, 'pause_keep': 0.7},
    'terms_extra': TERMS,
    'keywords': '宝妈做外贸 / 边带娃创业 / 外贸副业 / 供应链 / 客户信任',
    'copy': {
        'title': '宝妈做外贸，先接受没法两头兼顾',
        'title_xhs': '宝妈做外贸，先把心态和节奏放对',
        'short_title': '宝妈做外贸的节奏',
        'body': ('宝妈做外贸，第一件事是接受「不可能兼得」。\n'
                 '孩子小的时候，你在家是没法全心全意做事的，前三年尤其别指望，'
                 '孩子的成长就那么几年。\n'
                 '等他能上幼儿园、或者你手上有整块时间了，再稳步推进，'
                 '先梳理身边的供应链资源，再慢慢接触海外客户。\n'
                 '我做玻璃制品那期线下课的学员里，就有宝妈一边带孩子一边把询盘跑起来的。'),
        'tags': ['宝妈创业', '宝妈做外贸', '外贸副业', '边带娃边赚钱', '外贸供应链',
                 '客户信任', 'B端生意', '外贸干货', '外贸运营', '女性创业'],
    },
    'cover_at': 96.0,
    'subtitle_style': 'B_stronger_shadow',
    'cover_outfit': ('严格沿用参考照片里的真实穿着：浅灰色短袖T恤、黑色方框眼镜、'
                     '深色微卷中长发，颜色款式袖长都要与参考照片一致，不要改成别的衣服，'
                     '不加图案不加Logo'),
    'cover3x4_fallback': 'template',
}

NEW['T3|小号1'] = {
    'account_note': '小号1：金句提前（「想要平衡很难」90.57-100.41s）；BGM 小号1；气口档 >1.4s 剪到留 0.8s',
    'cover_title': ['带娃做外贸', '别谈平衡'],
    'cover_emphasis': ['别谈平衡'],
    'topic_line_1': [{'text': '宝妈做外贸', 'weight': 'strong'},
                     {'text': '先别谈平衡', 'weight': 'light'}],
    'topic_line_2': [{'text': '前三年多陪孩子', 'weight': 'accent'}],
    'hook_range': [90.57, 100.41],
    'hook_text': '很难啊很难去平衡这个事情你小孩子说天天粘着你嘛你又嫌烦啊你就影响你工作效率他要不粘你嘛你又想他',
    'auto_opts': {'pause_trim_min': 1.4, 'pause_keep': 0.8},
    'terms_extra': TERMS,
    'keywords': '宝妈做外贸 / 带娃创业 / 时间精力 / 外贸副业 / 外贸经验',
    'copy': {
        'title': '宝妈做外贸，先别谈平衡',
        'title_xhs': '带娃还想做外贸？先别急着谈平衡',
        'short_title': '宝妈做外贸别谈平衡',
        'body': ('带娃和做外贸，想平衡其实是很难的。\n'
                 '孩子天天粘着你，你嫌烦、影响效率；他不粘你了，你又想他。'
                 '好不容易熬到幼儿园，上学想他、放学又嫌他闹。\n'
                 '所以前三年别太指望，孩子的成长是你一生里很宝贵的资产，'
                 '能陪着就好好陪着。\n'
                 '手上有整块时间了，再稳步把外贸这件事做起来。'),
        'tags': ['宝妈创业', '宝妈做外贸', '带娃创业', '时间管理', '外贸副业',
                 '外贸经验', '女性创业', '外贸干货', '外贸运营', '家庭与事业'],
    },
    'cover_at': 22.0,
    'subtitle_style': 'B_stronger_shadow',
}

NEW['T3|小号2'] = {
    'account_note': '小号2：金句提前（「没经验就先找个班上」173.97-182.82s）；BGM 小号2；气口档 >1.6s 剪到留 0.6s',
    'cover_title': ['没做过外贸', '先找个班'],
    'cover_emphasis': ['先找个班'],
    'topic_line_1': [{'text': '没外贸经验', 'weight': 'strong'},
                     {'text': '别急着入行', 'weight': 'light'}],
    'topic_line_2': [{'text': '先找个班上', 'weight': 'accent'}],
    'hook_range': [173.97, 182.82],
    'hook_text': '如果说你之前没有外贸经验的其实我不太建议直接跳入这行啊能找个班就先找个班上吧',
    'auto_opts': {'pause_trim_min': 1.6, 'pause_keep': 0.6},
    'terms_extra': TERMS,
    'keywords': '宝妈做外贸 / 外贸经验 / 兼职做外贸 / 顾问 / 外贸入行',
    'copy': {
        'title': '宝妈没做过外贸，先别辞职创业',
        'title_xhs': '宝妈想做外贸，没有经验就先找个班上',
        'short_title': '没经验先别做外贸',
        'body': ('如果你之前完全没做过外贸，我不太建议你直接跳进来。\n'
                 '能找个班就先找个班上，边干边学，把流程摸清楚。\n'
                 '如果你本来就做过外贸——不管业务还是运营，那就换个身份切入，'
                 '去朋友公司或者前司以顾问、兼职的方式先做起来。\n'
                 '带娃的人时间本来就碎，用兼职轻负担试错，比一上来就重投要稳。'),
        'tags': ['宝妈做外贸', '外贸入行', '兼职做外贸', '外贸顾问', '外贸经验',
                 '副业推荐', '女性创业', '外贸干货', '外贸运营', '轻创业'],
    },
    'cover_at': 30.0,
    'subtitle_style': 'B_stronger_shadow',
}


def norm(s):
    # 封面标题的**字数**不含设计强调用的直角引号（「」是排版符号，不是字）
    return s.replace(' ', '').replace('\n', '').replace('「', '').replace('」', '')


def main():
    d = json.load(io.open(SPECS, encoding='utf-8')) if os.path.exists(SPECS) else {}
    before = set(d)
    d.update(NEW)
    json.dump(d, io.open(SPECS, 'w', encoding='utf-8', newline='\n'),
              ensure_ascii=False, indent=1)
    # 自检
    bad = 0
    for k, s in NEW.items():
        t1, t2 = s['cover_title']
        n1, n2 = len(norm(t1)), len(norm(t2))
        tot = n1 + n2
        ok = (4 <= n1 <= 6) and (4 <= n2 <= 6) and (8 <= tot <= 12)
        lock = ''.join(x['text'] for x in s['topic_line_1'] + s['topic_line_2'])
        lock_ok = not any(c in lock for c in '·•‧・|')
        print('%-9s 封面 %-6s+%-6s = %2d 字  %s | 话题锁 %-13s %s'
              % (k, t1, t2, tot, 'OK' if ok else '**不合规**', lock,
                 'OK' if lock_ok else '**有分隔符**'))
        if not ok or not lock_ok:
            bad += 1
        for p in ('douyin', 'xhs', 'bilibili', 'kuaishou'):
            pass
        # 违禁词检查（标题/正文/标签）
        blob = json.dumps(s['copy'], ensure_ascii=False)
        for w in ('facebook', 'instagram', 'whatsapp', 'youtube', 'google'):
            if w in blob.lower():
                print('   !! 违禁词未处理:', w); bad += 1
    print('原有条目 %d 条，新增/覆盖 %d 条，合计 %d 条' % (len(before), len(NEW), len(d)))
    print('不合规', bad, '项')
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
