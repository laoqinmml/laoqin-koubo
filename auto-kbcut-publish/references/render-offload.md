# 云渲染分支：显式付费可选（2026-12-29；默认已是 FFmpeg 混合，见 ffmpeg-hybrid.md）

> **2026-12-29 后续决定**：默认改成 `_ffmpeg_hybrid.py`（FFmpeg 原生/混合合成直出，
> 约 9–12× 快），并明确“默认不回退 HyperFrames”。下面这份是**只在显式
> `DSH_RENDER_MODE=cloud` 时才走**的旧 HeyGen 云分支说明；文中“默认本机/默认关闭”
> 等历史措辞均以 [ffmpeg-hybrid.md](ffmpeg-hybrid.md) 和 config 最新口径为准。
> 云分支会产生费用，未获用户当次明确授权不得启用。

## 1. 先看实测：哪里真的重

依据 `E:\DSH\自动剪辑DS\_render_times.jsonl` 的 1229 批次 31 次成功渲染：

| 指标 | 实测值 |
|---|---:|
| 单条净渲染中位数 | 584.1 秒（9.7 分钟） |
| `capture_disk`（逐帧抓取写盘）中位数 | 350.9 秒（约占 60%） |
| `compile` 中位数 | 118.6 秒 |
| `encode` 中位数 | 36.3 秒 |
| 31 条净渲染合计 | 5.57 小时 |

同一批素材的交付文件共 32 条、97.2 分钟成片；32 个 render package 合计约
**3.01 GB**（中位 90.4 MB，最大 168.6 MB）。

所以：

- **只把最后一步 GPU 编码搬到云端，收益很小**：本机 NVENC 本来就只有约 36 秒，
  还要为它传一次大文件。真正该迁的是整个 HyperFrames render（compile + 浏览器抓帧 + 编码）。
- **转录、封面已在第三方**：词级转写走火山引擎 Seed ASR；AI 底图走 JojoCode。
  它们不需要再另造一遍云方案。
- **本地收口要保留**：云端只回传中间 `raw.mp4`，本机照旧执行响度归一 −23 LUFS、
  `h264_nvenc` 4 Mbps 交付压缩、自检与 `precheck`。这样云上即使编码参数变化，
  也不会绕过码率/响度/画幅门。
- 本机实测硬件 RTX 4060 8 GB。GPU 只救编码，救不了浏览器逐帧抓取；
  单纯换一张更强的本机显卡，预期提升也有限。

## 2. 已实现的通道：HeyGen 官方 HyperFrames Cloud

本机 `hyperframes` 0.7.6 自带官方命令 `hyperframes cloud render`，不需要自建
Chrome/FFmpeg 渲染集群。适配器已经落到真源并入库：

| 文件 | 作用 |
|---|---|
| `_cloud_render.py`（真源在 `E:\DSH\自动剪辑DS\`） | 整片云渲染适配器：预检、提交、续查、下载、幂等、账本 |
| `_0923_batch.py` 的 `stage_render` | 默认 FFmpeg 混合；显式 `DSH_RENDER_MODE=cloud` 才走本云适配器（旧 HyperFrames raw + 本机收口） |
| `_test_cloud_render.py` | 离线假 CLI 集成测试，不花积分、不碰真实项目 |

官方依据（价格和命令会变，使用前复查）：

- <https://hyperframes.heygen.com/deploy/cloud>
- <https://hyperframes.heygen.com/faq>
- <https://help.heygen.com/en/articles/19016846-hyperframes-plans-pricing-and-credits>

### 2.1 默认行为（历史段已更新）

不设 `DSH_RENDER_MODE`：`stage_render` 调 `_ffmpeg_hybrid.py` 混合合成。
只有显式 `DSH_RENDER_MODE=cloud` 才用本文的云；旧本机 HyperFrames 只在用户明确
要求时 `DSH_RENDER_MODE=local`。云与旧路的原命令：

```powershell
python E:\DSH\自动剪辑DS\_0923_batch.py --stage render --batch
```

### 2.2 云通道的启用门（费用 + 隐私）

**只有用户当次明确说要用云渲染/愿意付这项费用，才可设 `cloud`。**
用户问「能不能上云」「有什么方案」不是授权。全自动模式也一样：没有明确授权就走
默认 FFmpeg 混合，不要为了省事替用户花钱，也不要自动切旧本机 HyperFrames。

第一次给某批启用前，先把候选条数、合计预计积分和会上传的内容说清楚，拿到明确确认。
建议口径：

> 这批 24 条可送云（另 8 条企业号 1280×720 保持本机），官方高画质
> 1080p/30fps 按当前公开费率粗估约 1.36 万积分（成片合计 72.7 分钟；
> 实际以 HeyGen 当天费率和回执为准），会上传含完整口播和字体的项目包。
> 需要登录 HeyGen 并消耗你账号里的积分，确认只用本批吗？

用户可以说「开始剪辑 云渲染」或明确批准某批；不用在每条渲染前重复问。
若用户只说云渲染但没同意预算，先报量级再等一次确认。

**隐私边界**：云渲染会把 `工作文件/hyperframes/package/` **整个上传到 HeyGen**，
其中包含 `footage.mp4`（完整口播视频/原声）、字幕 HTML、字体与快照；**不含**
`.env`、转写 JSON、文案底稿、发布物料和项目其他目录。对需要保密、未授权的素材，
不要送云。任务完成后可在 HeyGen 账号里清理对应的云端渲染，
命令 `npx hyperframes cloud delete <render_id> --no-confirm --json`；删除是软删，
服务端保留策略以供应商为准。本地 `raw` 与成品不会自动回传丢失。

**登录/网络前提**：

```powershell
cmd /c npx --yes hyperframes auth status
```

已登录，或在启动进程的环境中设置 `HEYGEN_API_KEY`（只放环境变量，不写文档、
不入库、不回显），才可提交。2026-12-29 本机实测：CLI 已带 cloud 命令，
但未登录 HeyGen；带测试 key 的 auth 请求连接 `api2.heygen.com` 超时。
**因此当前只通过离线模拟测试；真实付费云渲染尚未在本机验收。**
未解决登录和网络前，不要 assume 可用，更不要反复重试提交。

### 2.3 哪些片能送云

适配器预检会读 package 里的 `footage.mp4`，**任一条不满足就拒绝送云**：

- 分辨率只接 **1920×1080（16:9）或 1080×1920（9:16）**。官方云只有
  1080p/4k 档；企业号 1280×720 送云会被放大，不能拿来冒充交付画质，**保持本机**。
  4:3 封面不走这个通道（封面本来也不是 HyperFrames 成片）。
- 只接 **SDR、8-bit `yuv420p`/`yuvj420p`**；HDR（PQ / HLG）、Dolby Vision、
  10-bit 等全部拒绝，不冒变色的风险。
- 固定请求 `--fps 30 --quality high --format mp4 --resolution 1080p`，
  与当前本机交付的默认帧率与画质档对齐。暂不接 4K、WEBM/MOV 透明输出。
- 需要 `index.html` 的渲染包存在。

可用 `--dry-run` 单条预检（不联网、不扣积分、不写账本）：

```powershell
python E:\DSH\自动剪辑DS\_cloud_render.py --dry-run `
  "E:\自动剪辑\1229\<某项目>\工作文件\hyperframes\package" `
  "E:\自动剪辑\1229\<某项目>\工作文件\raw.mp4" --quality high
```

输出 `eligible`、拒绝原因、视频时长、`estimated_credits`。
2026-12-29 抽查 1229：小号1 包 1920×1080 / bt709 / yuv420p → 可送云；
企业号 1280×720 → 拒绝。1229 的 32 个包中 3 个 1080p 账号合计 24 条可送，
8 条企业号保持本机（具体以当批实际预检为准）。

### 2.4 怎么启用（只在用户授权后）

环境变量必须在**执行 python 的同一进程/同一条命令**里设置，不要以为上一条 shell
的 `$env:` 还在：

```powershell
$env:DSH_RENDER_MODE='cloud'
$env:DSH_CLOUD_JOBS='4'       # 云上默认 4 条并发；本机 RENDER_SLOTS 不适用于云端
$env:DSH_CLOUD_QUALITY='high' # 生产用 high；standard 只供测价/试跑，不能直接当验收样
python E:\DSH\自动剪辑DS\_0923_batch.py --stage render --batch --keys "T1|小号1,T1|小号2"
```

传 `--jobs` 可压过云并发数；上传带宽紧张可把 `DSH_CLOUD_JOBS` 调低到 2。
只处理部分条时用 `--keys`；企业号这类不满足预检的条目在云模式下会明确失败，
**不要静默切回本机**，要按账号选择合适后端或单独说明。

云模式下 `stage_render` 做的事：

1. `_cloud_render.py` 打包指纹并提交，拿 `render_id`；
2. 每 10 秒 `hyperframes cloud get <id> --json` 查状态；
3. 完成后把云上 `raw.mp4` 流式下载到本机原路径；
4. 回到和本机完全相同的 `measure → loudnorm → h264_nvenc 4 Mbps → postcheck`
   收口流程。

回传后的 raw 在本机收口后会按原逻辑删掉；`.cloud-render.json` / `.render.json`
留在工作文件里。云端渲染与本地并发互相独立：云端 `DSH_CLOUD_JOBS` 默认 4，
本地仍是 `RENDER_SLOTS=2`。

### 2.5 费用量级（只做决策参考，以账号回执为准）

HeyGen 官方帮助中心列出的 CLI/API 云渲染费率（1080p、30 fps、**积分/分钟**）：
草稿 75、标准 150、高画质 187.5。

1229 实际有资格的 24 条（大号/小号1/小号2）成片合计 **72.7 分钟**，粗估：

| 画质 | 72.7 分钟约需积分 |
|---|---:|
| high（生产默认） | ≈ 13,631 |
| standard | ≈ 10,905 |

单条 3–4 分钟的 high 大约 570–750 积分。按 HeyGen 公开的入门订阅
600 积分/$29 粗算，1.36 万积分约 $660 量级；积分包、套餐和实际可购价格会变，
不要把这行美元当报价。**结论：偶发赶时间可用，常规批量继续用本机更经济。**
如果 32 条都合格、按全部成片 97.2 分钟假设来算，high 才约 18,233 积分；
8 条企业号 720p 不在可送范围，不能把这部分算进实际费用。
真正长期的大批量如果要更便宜，应评估租一台用后释放的云 GPU 主机
（自己控制账号、按小时计价，但要另做数据同步与运维，不是本适配器已具备的能力）。

### 2.6 断点、幂等与失败（不要重复扣费）

- 提交幂等键 = `影响成片的包输入指纹 + 参数 + 尝试次数` 的稳定哈希。指纹按 CLI
  实际收录的 index / 字体 / 脚本 / footage 等文件内容计算，但**忽略 `snapshots/`**：
  `stage_preview` 会重写这层预览缓存，不参与成片，不能因为它变化就误判新任务。
  提交后网络断/进程退出，**重跑同一条命令**会用同一键续上，不会重复提交。
- 状态账本：`<raw>.cloud-render.json`。常见 `status`：
  `submitted_unknown`（提交结果未知，重跑同命令续上）、`rendering`/`queued`、
  `wait_timeout`（等满默认 90 分钟，任务可能还在跑，重跑续查）、
  `failed`（云端明确失败）、`download_failed`（已完成但本机没下下来，重跑只重下）、
  `downloaded`（成功）。
- 默认等待上限 90 分钟（`DSH_CLOUD_MAX_WAIT_MIN` 可调）。轮询连续出错 8 次才停，
  不会因一次网络抖动就判失败重渲。
- **云端明确 `failed` 后默认不重提**：失败也可能已经产生费用。先看
  `failure_message`；人工确认要再花钱后，才显式加 `--retry-failed` 开新任务
  （新幂等键、`attempt`+1）。
- 已渲染完成但下载失败：重跑只重新取签名地址下载，**不会重新排队渲染**。
- 本地 `raw.mp4` 已存在且下载完成：直接命中账本，不调云端。
- 云端渲染的耗时/预估积分追加到 `E:\DSH\自动剪辑DS\_cloud_render_times.jsonl`；
  与本地 `_render_times.jsonl` 分账，别混着算中位数。

手工预检/续跑单条（不经过批处理）：

```powershell
python E:\DSH\自动剪辑DS\_cloud_render.py `
  "<package>" "<raw.mp4>" --aspect-ratio 16:9 --quality high
```

它打印的 `render_id` 也写在 `<raw>.cloud-render.json`，给用户汇报时如实带出。

### 2.7 已验证 / 未验证

**已验证（2026-12-29，离线）**：

```powershell
python E:\DSH\自动剪辑DS\_test_cloud_render.py
```

6 个用例通过：资格拒绝规则、dry-run 不提交、成功后同命令/删 raw 续下不重提、
「已受理但回包丢了」同幂等键重试仍只有一个任务、等待超时后重跑续查同一
`render_id`、云端明确失败默认不重提且 `--retry-failed` 才开第二次。
真实 `hyperframes cloud` 的 JSON 形状按本机 0.7.6 CLI 源码/帮助对齐，
但测试用的是假 CLI，**不等于真实 HeyGen 端到端已验证**。

**真实云上还必须做一次小样验收**（本机当前未登录且网络超时，所以尚未做）：

1. 账号有可用积分、当前网络能连通 HeyGen；
2. 选一条 1080p SDR 已通过全部本地前置门的片子，同一渲染包分别本机与云上 high；
3. 对照两条 raw 的时长、分辨率、帧率（30）、音轨/画面帧位置、字幕字形与颜色；
4. 云 raw 回传后全程经过本机响度/4Mbps/自查/precheck；
5. 时间和费用回执记进当批记录。**没做这步之前，只能说「适配器已实现、离线测试通过」，
   不能说「云渲染已跑通/画质一致」。**

如果试跑暴露云上字体/动画行为或帧率不一致，立即停用云通道（保持 local 默认）；
不要用云渲结果覆盖已验收的本地成片。
