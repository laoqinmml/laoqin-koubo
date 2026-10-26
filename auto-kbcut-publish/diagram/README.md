# 动效示意图（diagram）

把一句复杂的话，变成一张会动的结构图：流程按节点逐个落位，对比左右两边摊开，连线依次生长。

不是花字，不是贴纸，也不是 PPT 翻页。它解决的是口播片最容易塌的一段：**讲到流程、对比、清单时，画面还停在人脸上**。

> **在 KB Cut 里不要用本文末尾的 `--insert-into`。** 成片插入会盖住字幕和标题；正确做法见 [../motion/README.md](../motion/README.md)：先合成进口播优化版，再由包装层叠字幕。`make-diagram.cjs` 负责「做图 + 出片」，`make-motion.cjs` 负责「挑时刻 + 合成」。

## 图型

- `pipeline`：横向/纵向流程，2–6 个节点，可带终点卡。
- `contrast`：左右两张大卡，用数字/标签做反差（如「10+ 步 vs 3 步」），目前仅 16:9。

## 目录

```
diagram/
  make-diagram.cjs                 生成 + 渲染 + 插入，一条命令
  templates/
    pipeline-landscape.html        16:9（1920×1080）
    pipeline-portrait.html         9:16（1080×1920）
  examples/
    pipeline-5.json                16:9 示例（五个环节）
    kbcut-flow.json                9:16 示例（KB Cut 三步）
  diagram.schema.json              字段说明（供校验/编辑器提示）
```

## 快速开始

```bash
# 0. 先看快照，不花时间渲染（约 40 秒出 2 张图）
node make-diagram.cjs --spec examples/pipeline-5.json --preview

# 1. 满意后渲染成片段（5.5 秒，1920×1080）
node make-diagram.cjs --spec examples/pipeline-5.json --out out/pipeline-5

# 2. 插进成片：从第 4.0 秒开始，覆盖 5.5 秒，声音继续
node make-diagram.cjs --spec examples/pipeline-5.json \
  --insert-into "E:\自动剪辑\...\xxx_16-9_包装版.mp4" --at 4.0 \
  --output "E:\自动剪辑\...\xxx_16-9_带示意图.mp4"

# 3. 透明叠加层（要放进片内图层时用）
#    在 spec 里写 "transparent": true，然后
node make-diagram.cjs --spec my-overlay.json
#    产物是 .webm（带 alpha），可交给 ffmpeg overlay 或后期软件
```

## spec 字段

| 字段 | 必填 | 说明 |
| --- | --- | --- |
| `kind` | 否 | 目前只支持 `pipeline`（流程/步骤） |
| `aspect` | 否 | `16:9`（默认）或 `9:16`；也可用 `--aspect` 覆盖 |
| `title` | 否 | 主标题，一句话；不填只留图 |
| `kicker` | 否 | 标题上方的小字眉题，建议 2–4 个英文词 |
| `accent` | 否 | 强调色，默认 `#E4502A`；最后一个节点自动用它 |
| `background` | 否 | 背景色，默认 `#F2EFE9` |
| `transparent` | 否 | `true` 时输出带 alpha 的 webm，背景透明 |
| `slug` | 否 | 输出文件 slug |
| `duration` | 否 | 覆盖自动时长（秒）；一般不用填 |
| `steps[]` | 是 | 2–6 个节点，每个 `{num, abbr, name, sub, accent?}` |
| `end` | 否 | 终点卡 `{name, sub}`，如"成片 / Final cut" |

节点写法：

```json
{ "num": "02", "abbr": "Wh", "name": "Whisper", "sub": "Transcribe" }
```

- `num`：左上角编号，2 位数字最稳。
- `abbr`：卡片里的大字，1–2 个字符（拉丁 2 字母，或 1 个汉字）。
- `name`：卡片下方/右侧的名称，会自动按长度缩字号。
- `sub`：英文副标题，全大写，一行。

## 动效规则（模板已内置，改内容不用改这里）

- 标题先入，连线从画面外伸进来，暗示上游还有一步。
- 节点逐个落位，先连线后落卡，视线被推着往右走；每个节点间隔 0.5 秒。
- 只有"终点卡"有一次播放键 pulse 和进度条走满，其它元素不循环、不呼吸。
- 全部动效在 `6s` 内结束，最后留 `1.2–1.5s` 静止，方便剪辑点收尾。
- 不用阴影动画、不用粒子、不用渐变色文字，保持和 founder-interview 的克制风格一致。

## 画质与交付

- 示意图先按 `-q high` 渲染，插入时用 `libx264 -crf 18`，**在最终 4 Mbps 压缩之前插入**。先压到 4M 再插图，细线和小字会被压糊。
- 4 Mbps 成片里不要用 1px 细线、浅灰小字、细描边；模板已经用 3px 连线和 600 字重。
- 全屏插片会盖住烧录字幕，单张控制在 3–8 秒；超过 8 秒要么拆成两张，要么改成透明叠加。
- 9:16 版底部留了约 19% 安全区，给平台 UI；插片不要往更下面加东西。

## 接进 KB Cut / 自动剪辑

1. 转写后、包装前，从逐字稿里挑"值得画图"的那一句（流程、对比、清单、三步法）。
2. 写 `<项目>/工作文件/diagram.json`，先 `--preview` 出快照给用户看。
3. 成片渲染完成后，用 `--insert-into <raw 或 包装版>` 插入；插入点落在**句子边界**，且不早于第 3 秒（hook 区）。
4. 再走 4 Mbps 压缩、封面、文案、发布。

每条成片最多 2 张示意图。一张图讲不清的，是文案该拆，不是图该加。

## 限制

- 目前只有横向流程模板；对比图、清单图需要新增模板（复制 `templates/pipeline-*.html` 改布局与时间轴，`make-diagram.cjs` 的 `kind` 分支加一项）。
- 字体依赖 `kbcut-style` 的 founder-interview 预设（`NotoSansSC-VF.ttf`、`ChillDuanHeiSongBold.otf`）；换风格要同时换模板里的 `@font-face`。
- `--insert-into` 会重编码整条视频；批量场景应在 raw 上插入，再统一压缩，避免二次压缩。
- 透明 webm 在部分平台/播放器不认 alpha，最终仍要合成进 mp4 再交付。
