# 随片示意图（motion）

在口播讲到**流程、对比、清单、数字**的时候，插一张 3–8 秒的动效示意图。字幕不动，继续压在图上面。

```
底图（含示意图） → 话题锁 / 身份栏（窗口内让位） → 字幕（最后叠，永不动）
```

这也是 [video-use](https://github.com/browser-use/video-use) 的 overlay 协议在 KB Cut 里的等价实现：图先进入底图，字幕最后叠；区别是我们多一层话题锁/身份栏，需要在窗口内让位。

## 目录

```
motion/
  plan-motion.cjs     从 SRT 里筛出「值得配图」的候选时刻（只筛，不写文案）
  make-motion.cjs     按 motion_plan.json 渲染 + 合成 + 回写 diagram_windows
  README.md           本文件
```

图型模板在 `../diagram/templates/`。

## 三步

### 1. 找候选

```bash
node auto-kbcut-publish/motion/plan-motion.cjs \
  --srt "<项目>/复核转写/xxx_口播优化版.srt" --max 2
```

输出 `motion_candidates.json`：`at`、`end`、`type`、`text`、`reason`。它只负责挑时刻，**图上写什么由编导决定**。

### 2. 写 motion_plan.json

放在 `<项目>/工作文件/motion_plan.json`：

```json
{
  "items": [
    {
      "id": "contrast-10-vs-3",
      "at": 5.6,
      "duration": 4.5,
      "source_line": "把外贸分成了十好几步啊",
      "reason": "口播在否定“十几步”，用左右对比一次说清",
      "spec": {
        "kind": "contrast",
        "kicker": "同一件事",
        "title": "十几步，还是三步？",
        "left":  { "tag": "别人", "value": "10+", "label": "十几步", "sub": "把流程拆碎" },
        "right": { "tag": "实际", "value": "3", "label": "三步", "sub": "找客户 · 谈单 · 收钱" },
        "duration": 4.5
      }
    }
  ]
}
```

`spec` 的字段见 `diagram/diagram.schema.json`。不写 `clip` 时，`make-motion` 会自动调 `make-diagram` 渲染；已经有片段就写 `clip`（相对 plan 的路径）。

### 3. 合成 → 包装 → 渲染

```bash
# 合成进口播优化版，并把 diagram_windows 写回 input_choices
python _0923_batch.py --stage motion --keys T1
# 包装：话题锁/身份栏在窗口内让位，字幕继续
python _0923_batch.py --stage package --keys T1
# 之后照常 render / 压缩 / 发布
```

单独调试也可以直接跑：

```bash
node auto-kbcut-publish/motion/make-motion.cjs \
  --plan "<项目>/工作文件/motion_plan.json" \
  --base "<项目>/工作文件/xxx_口播优化版.mp4" \
  --out  "<项目>/工作文件/xxx_口播优化版_带图.mp4" \
  --choices "<项目>/工作文件/input_choices.json"
```

`make-motion` 会：渲染每张图 → `setpts` 平移 → 顺序 overlay → 保留音频 → 写回 `diagram_windows` / `diagram_plan`，并产出 `<输出>.motion.json` 清单。

## 什么算「合适的时候」

只在这四类段落里选，别每段都配：

| 口播在做什么 | 图型 | 例子 |
| --- | --- | --- |
| 报步骤、流程 | `pipeline` | “第一步找客户，第二步谈单，第三步收钱” |
| 否定/纠正一个说法 | `contrast` | “别人拆十几步，其实就三步” |
| 列 3–4 个并列点 | `list`（模板待补） | “客户只关心三件事” |
| 给一个反差数字 | `contrast` / `stat` | “10 倍差距”“80% 的人” |

密度：**每条成片 1–2 张**。一张图只讲一件事；一张图讲不清，是文案该拆，不是图该加。

## 时长与对时

- 单张 3–8 秒；信息复杂也别超过 8 秒，宁可拆两张。
- 起点不早于第 3 秒（钩子区），落在句子边界。
- 图的落点要跟正在说的那句对得上：`pipeline` 用 `stepGap` 把每张卡对齐到每个重音（默认 0.5s，报步骤慢时调到 1.3–1.6）。
- 结束留 ≥1 秒静止再切回人物。

## 画质

- 示意图在**包装前**合成，包装渲染后就是最终画面，不会二次压缩。
- 4 Mbps 交付档下禁止 1px 细线、浅灰小字、细描边；节点用 600 以上字重。
- 浅色图会自动加字幕暗底（包装层的 `caption-scrim`），出片前抽帧确认字幕可读。

## 验收

1. 抽 2 帧：一张图的开头、一张图的中段；确认**图 + 字幕同时可见**，话题锁/身份栏不在。
2. 抽 1 帧：图结束后的 1 秒，确认话题锁/身份栏回来了。
3. 图的内容和对应那句口播对得上，没有把字幕整句搬上图。
4. 成片时长、音频与无图版一致。

## 限制

- `list` 模板未做；竖屏 `contrast` 未做（竖屏 `pipeline` 可用）。
- 图型模板是静态 HTML，新增图型要加模板 + `make-diagram.cjs` 的 `kind` 分支。
- `motion` stage 串行渲染，每条多 1–2 分钟；批量时拆组并行。
