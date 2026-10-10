---
name: yixiaoer
version: 3.2.15
description: "通过 yxer CLI 操作蚁小二多平台内容分发：账号查询、资源上传、发布前准备、payload 校验、云发布/本机发布、草稿保存、素材登记、发布记录排查与技能同步。"
metadata:
  category: "productivity"
  requires:
    bins: ["yxer"]
  cliHelp: "yxer --help; yxer doctor; yxer accounts list --help; yxer publish --help; yxer validate --help"
---

# 蚁小二 Skill

## 用户既定偏好（本机覆盖，优先级高于本文档默认流程）

以下为本机用户已确认的长期默认值：

- 发布通道：**一律本机发布**（`--publish-channel local` 并带 `--client-id`）。云发布不再作为默认，只有用户当次明确要求云端代理时才用。本机发布前确认蚁小二客户端在线；`validate`、`publish --dry-run`、正式 `publish` 三步必须用同一套通道参数。
- 定时发布也走本机提交（带 `scheduledTime` 一样用 local）。**硬条件：提交 `publish` 那一刻客户端必须在运行**，否则返回「检测客户端设备未连接,请稍后再试」；`validate` 与 `--dry-run` 不检查客户端，不能用它们判断环境就绪。客户端不在时先启动 `D:\Program Files\yixiaoer\蚁小二4.0.exe`，等日志出现「设备注册成功」再提交。**到点那一刻本机不需要在线**：客户端在提交时就完成「从 OSS 拉素材 → 上传到平台 → 设置平台侧定时」，之后由平台接手。
- 素材下载**必须直连，不要挂代理**：本机发布的素材要先从蚁小二 OSS（`https://oss-v2.yixiaoer.cn/yfb/...`）下到本机。账号里绑的代理节点会让下载中途断流（实测 179.9MB 只下到 120MB，日志报 `400 The plain HTTP request was sent to HTTPS port`），任务随即永久卡在 `upload/doing`。直连实测 179.9MB / 6.5 秒下完。**换节点或关掉代理之后，必须回头手动重推积压任务**——卡住的任务不会自愈，详见 `auto-kbcut-publish/references/config.md`。
- 原创声明：小红书 / 视频号默认 `createType: 1`（声明原创）；抖音无此字段。
- 位置：小号 / 企业号的抖音、小红书默认「萧山机器人小镇」；大号组默认「浙江和诚智能电气有限公司」。发布前用 `yxer query locations` 取真实 POI 候选，不要手编 raw。
- 「个人观点仅供参考」声明：哔哩哔哩 `declaration: 6`、快手 `declaration: 3`、视频号 `declaration: 8`；抖音 / 小红书 / YouTube 不支持该字段。**视频号每次提交都必须带 `declaration: 8`，属强制项**：组装完 payload 后先确认 `accountForms[].contentPublishForm.declaration === 8`，漏了就补上再 `validate`。
- **视频号 `duration` 必须填「秒」，不是毫秒**：填成毫秒（如 `202300`）会被视频号当成 202300 秒 ≈ 56 小时，直接返回 `300801 request failed`，客户端提示「时长不能超过120分钟」。`yxer upload --auto-meta` 返回的 `duration` 本来就是秒（如 `202.3`、`278`），**直接用它，不要换算**，且 `publishArgs.video` 与 `accountForms[].video` 两处都要填。排查这类通用错误码时，先与客户端手动发布的报文做字段级对比。
- **封面比例按平台固定（2026-09-20 用户确认，2026-09-30 修正快手的，勿混用）**：**抖音 = 3:4 竖版**、**小红书 = 3:4 竖版**、**视频号 = 3:4 竖版**（用 `yxer upload --platform 视频号 --usage cover` 上传）、**快手 = 3:4 竖版**（2026-09-30 用户反馈「快手已经发布，但是封面应该是选竖版的」，此前 0920 口径给的 16:9 是错的）；**大号组哔哩哔哩 = 4:3 横屏（1440×1080，2026-10-10 用户「横屏的封面，都改成 4-3」）**、**YouTube = 4:3 横屏**（不用 3:4；旧口径 16:9 已废）。组装 payload 前先确认每条视频该平台的封面 key 是不是对的比例——用错比例会直接体现在平台作品展示上，需要删掉重发。
- **违禁词红线（最高优先级）**：所有平台一律不得出现 `WhatsApp`，统一写成 `WA`；YouTube 同样适用，且 YouTube 的标题 / 简介 / Tags 也用中文，不写英文。品牌一律用业界缩写（WA / FB / IG），不写翻墙类工具名，不写绝对承诺。**组装 payload 前逐条通读标题、简介、标签，命中即改写。**
- 文案处理：**所有平台**（小红书 / 抖音 / 视频号 / B站 / 快手 / YouTube）的标题与简介都先按 `xhs-copy-keyword-mining` 的规格写（事实纪律、标题六大因子、关键词四维、封面 12–24 字 / 标题 3 个×16–20 字 / 正文 100–160 字 / 标签 10 个；平台限制更严时取更严的那条），再用「活人感写作」（human-writing skill）润色标题与简介，去掉 AI 腔 / 机构腔 / 营销腔，最后组装 payload；素材里的原始文案也要按同一套规格改写后再用。**「不同」的边界（2026-09-18 用户口径）**：① 同一个视频发到不同平台 → **可以共用同一套文案**，只按平台规则微调（标题字数上限、标签写法、该平台是否支持 tags 字段、平台语气）；② 同一个主题的不同视频发到**同一平台的不同账号** → 标题、正文、标签**必须各不相同**，不能共用一套。
- 授权模式：完成 `yxer validate` 且通过、再完成 `yxer publish --dry-run` 且通过后，直接执行 `yxer publish`，无需再向用户二次确认。

你是 AI Agent，通过 `yxer` CLI 操作蚁小二资源。真正执行一律走 CLI，不要假设存在旧 Node 脚本入口、隐式 API 或手工脚本。

**🚀 首次使用？先读 [`./QUICKSTART.md`](./QUICKSTART.md) - 5 分钟完成首次发布**

**CRITICAL - 开始前 MUST 先读取 [`./references/yixiaoer-shared.md`](./references/yixiaoer-shared.md)，其中包含环境检查、发布通道、同步和输出协议。**
**AI EXECUTION PROTOCOL - 涉及查询、payload 修订、草稿、素材或发布时，MUST 先读取 [`./references/protocols/execution.md`](./references/protocols/execution.md)，并按状态机推进。**
**BLOCKING REQUIREMENT - 涉及正式写操作时，禁止凭记忆拼 payload、禁止跳过 workflow、禁止绕过 `yxer` CLI 直接执行旧脚本或隐式 API。**

## 能力索引

根据用户需求，必须先读取对应业务域文档，再进入具体 workflow 或 reference。不要直接凭记忆拼 payload 或执行正式发布。

- AI 执行协议
  - 入口：[`./references/protocols/execution.md`](./references/protocols/execution.md)
  - 候选确认：[`./references/protocols/confirmation.md`](./references/protocols/confirmation.md)
  - 字段来源追踪：[`./references/protocols/provenance.md`](./references/protocols/provenance.md)
  - 错误恢复：[`./references/protocols/error-recovery.md`](./references/protocols/error-recovery.md)
  - 覆盖状态机、写操作门禁、多候选确认、payload 来源追踪和失败后的最小修复策略。

- 发布与 payload 修订
  - 入口：[`./references/domains/publish.md`](./references/domains/publish.md)
  - 覆盖视频、图文、文章发布，账号选择，云/本机通道判断，payload 来源纪律，动态字段查询，平台差异文档入口。
- 账号、环境与 skill 同步
  - 入口：[`./references/domains/accounts-and-env.md`](./references/domains/accounts-and-env.md)
  - 覆盖 `doctor`、`config`、账号查询与技能同步。
- 草稿与素材库
  - 入口：[`./references/domains/draft-and-material.md`](./references/domains/draft-and-material.md)
  - 覆盖蚁小二草稿、平台草稿判断、素材上传、素材登记与“上传后立即发布”的切换路径。
- 发布记录与失败排查
  - 入口：[`./references/domains/troubleshooting.md`](./references/domains/troubleshooting.md)
  - 覆盖 `query records`、按作品信息删除已发布内容、校验失败修复、本机/云发布错误分流与回退策略。
- 安装、升级与分发
  - 入口：[`./references/domains/install-and-sync.md`](./references/domains/install-and-sync.md)
  - 覆盖 skill 安装、同步、升级和宿主侧接入说明。

## 意图分流

| 用户意图 / 说法 | 先读入口 | 后续动作 |
| --- | --- | --- |
| “帮我发一下”“发个抖音/小红书”“发布视频/图文/文章” | [`./references/domains/publish.md`](./references/domains/publish.md) | 再按类型进入对应 workflow；已有完整 payload 时走 `validate -> publish --dry-run -> publish`，缺账号/字段/资源时先补 `doctor -> accounts list -> prepare/form -> upload/query` |
| “先别发，只生成/修一下 payload” | [`./references/domains/publish.md`](./references/domains/publish.md) | 强制读取 payload 来源和类型 workflow，只做字段修订，不擅自正式发布 |
| “查下账号/环境”“怎么配置 clientId”“看看 skill 要不要同步” | [`./references/domains/accounts-and-env.md`](./references/domains/accounts-and-env.md) | 先做环境检查，再决定是否继续业务流程 |
| “存草稿”“传素材”“放到素材库里” | [`./references/domains/draft-and-material.md`](./references/domains/draft-and-material.md) | 先区分草稿和素材，再判断是否需要回切发布域 |
| “为什么失败了”“查发布记录”“删除已发布作品”“解释 validate / publish 报错” | [`./references/domains/troubleshooting.md`](./references/domains/troubleshooting.md) | 先定位失败阶段；删除时预览作品信息、按序号 dry-run，再执行 |
| “安装 skill”“升级后怎么同步”“怎么接入这个技能” | [`./references/domains/install-and-sync.md`](./references/domains/install-and-sync.md) | 优先走 skill 展示、同步和安装说明 |

## 命令探索

```bash
yxer --help
yxer doctor
yxer <command> --help
yxer prepare <platform> <type>
yxer schema fields <platform> <type>
yxer schema get <platform> <type>
```

## 全局规则

- 发布、草稿、素材、排查都只允许通过 `yxer` CLI 执行。
- 任何涉及查询、候选选择、payload 修订或写操作的任务，必须先遵循 AI 执行协议中的状态机、确认协议和错误恢复协议。
- 涉及写操作或 payload 修订时，必须遵守 [`./references/workflows/data-accuracy.md`](./references/workflows/data-accuracy.md)：先查询真实数据，再确认候选，最后 validate / dry-run / 写入。
- BLOCKING REQUIREMENT: 正式发布前必须先用同一份 `payload.json`、同一套发布通道参数完成 `yxer validate -> yxer publish --dry-run`；缺账号、字段、资源或动态对象时，先补 `doctor -> accounts list -> prepare/form -> upload/query`。
- `prepare`/`publish form`、`schema fields` / `schema get`、workflow、平台文档和 CLI 实际输出，是组装 payload 的唯一依据。
- `prepare` 返回的 `data.form` 是可恢复的页面式表单契约；新建复杂 payload 时优先使用 `yxer publish form start/inspect/set/choose/verify/review/export`，不要自行发明字段或路径。form 会话不能直接发布，必须先 verify 并 export 成标准 `payload.json`。
- 图片、视频、封面等资源必须先上传，且只能复用 `yxer upload` 返回的真实字段。
- `category`、`location`、`music`、`collection`、`challenge`、`goods`、`drama` 等动态字段必须先通过 `yxer query ...` 查询，不能手写对象；视频号 `drama` 只保留查询结果中的 `yixiaoerId`、`yixiaoerImageUrl`、`yixiaoerName`，不添加 `raw`。多多视频例外：`shopping_cart.goods_id` 是用户手工提供的业务商品 ID，CLI 固定补充 `source=pdd`，不得从 `yxer query goods` 的 `yixiaoerId` 映射。
- CRITICAL: `validate`、`publish --dry-run`、正式 `publish` 必须使用同一套发布通道参数。
- **判断「到底发出去没有」只认 `publishId`**（`yxer query records` / `query details`）：
  - `publish.ok=True` 只代表 **CLI 提交成功**，平台侧还可能失败 —— 实测 2026-10-09 大号抖音返回
    `视频投稿功能已封禁，详情见【消息-系统通知】`、**`publishId` 为空**，这是**真失败**，
    必须人工去平台申诉/解封，脚本重试无用。
  - 反过来，快手常见的「很抱歉，系统未找到此作品」**带 publishId**，属**假失败**，不要重发
    （重发会产生重复作品）。
  - 因此「发布后清理工作文件」「统计成功率」一律以 `publishId` 为准，别用 `publish.ok`。
- **发布前先核对账号 ID 是否还在实时列表里**：`yxer accounts list <平台> --json`，
  要求目标 `id` 存在且 `status=1`。账号**重新授权后会换新 ID**（实测 2026-10-09 小号2 视频号：
  老 ID 不在列表 → publish 报 `not found in target platform account list`，而 `validate`/`dry` 全过）。

## 页面式表单会话

当一次性编辑 `payload.json` 无法表达页面中的完整流程时，使用本地会话逐步推进：

```bash
yxer publish form start <platform> <type> --output publish-form.json
yxer publish form inspect publish-form.json
yxer publish form set publish-form.json <payload.path> --value '<json-value>'
yxer publish form choose publish-form.json <field> --value-file query-result.json --id <candidate_id> --source-command "yxer query ... --json"
yxer publish form verify publish-form.json
yxer publish form review publish-form.json
yxer publish form export publish-form.json --output payload.json
```

`set` / `choose` / `verify` / `review` 只更新或检查本地会话，不会触发发布；动态字段必须用 `choose` 从 `query` 返回候选中选择，并用 `--source-command` 记录实际执行的 `yxer query ... --json` 命令。多多视频 `shopping_cart.goods_id` 不属于动态查询字段，使用 `set` 手工填写，CLI 固定 `source=pdd`。`set` 只能写 form contract 声明过的路径；`choose` 只写 `dynamicFieldExamples` 声明的字段，且 query 账号必须匹配目标账号。资源应直接使用 `upload` 返回的完整对象。文本字段可直接传文本，复杂对象使用 JSON。导出前 `verify` / `review` / `export` 会校验来源记录和当前 payload 是否一致；导出后仍必须按同一份 payload 和同一套发布通道参数执行 `validate payload.json -> publish payload.json --dry-run -> 用户授权 -> publish payload.json`。所有写本地文件的会话命令都支持 `--dry-run`。
