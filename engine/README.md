# 引擎脚本镜像（engine/）

这个目录是 `E:\DSH\自动剪辑DS\` 顶层那几个**实际干活的引擎脚本**的只读镜像，
放进仓库是为了让它们有版本历史、可回退、可跨机器还原 —— 它们此前**只存在于本机 E 盘一份**。

## 真源在哪

| | 位置 |
|---|---|
| **真源（改这里）** | `E:\DSH\自动剪辑DS\` |
| **镜像（仓库里的这份）** | `laoqin-koubo/engine/` |

`auto-kbcut-publish` 技能文档里写的命令（`python _0923_batch.py ...`、`_render_broker.py` 等）
都是指向 **E 盘真源**。镜像不参与运行，只负责留痕。

**改完真源后必须同步镜像**，否则仓库里是旧版：

```powershell
# 同步（把真源复制到 engine/，跳过内容相同的）
python E:\DSH\自动剪辑DS\laoqin-koubo\engine\sync.py

# 只检查有没有漂移，不写入（退出码 1 = 有漂移）
python E:\DSH\自动剪辑DS\laoqin-koubo\engine\sync.py --check
```

`sync.py --check` 逐个比对 SHA-256，漂移时打印差异清单 —— 用它代替肉眼看。

> 用 Python 而不是 `.ps1`：本机 PowerShell 执行策略是 Restricted
> （`running scripts is disabled on this system`），`.ps1` 得靠 `-ExecutionPolicy Bypass` 才跑得动；
> 引擎本来就是 Python，用它更省事。

## 里面都是什么

| 文件 | 作用 |
|---|---|
| `_0923_batch.py` | 批次引擎主入口：init / recut / srt / package / covers / render / bgm / postcheck / materials / precheck 等阶段 |
| `_0923_publish.py` | 发布模块：upload / build / validate / dry / publish / records（含 preflight 并行校验） |
| `_render_broker.py` | 渲染闸门：限制本机同时跑几条 `hyperframes render`（默认 2 路），并落盘阶段耗时 |
| `_cloud_render.py` | 2026-12-29：可选的 HeyGen 官方云渲染适配器（默认不走）。`DSH_RENDER_MODE=cloud` 才启用；预检/提交/幂等/续查/下载/落账，回传后仍走本机响度与 4 Mbps 收口 |
| `_test_cloud_render.py` | 云适配器的离线模拟测试（假 CLI，不登录、不花积分）：`python _test_cloud_render.py`，6 个用例 |
| `_ffmpeg_hybrid.py` | **2026-12-29 起默认整片渲染**：FFmpeg 静态层 + libass 字幕 + 预计算短透明动效一次出交付版；不逐帧 Chrome、不先 raw 再编码；失败不回退 HF |
| `_ffmpeg_hybrid_capture.cjs` | 混合渲染的静态层采集：一次 Chrome 会话截 RGBA 图文层；visibility 隐藏避免流式排版位移 |
| `_test_ffmpeg_hybrid.py` | 混合渲染纯逻辑单测：帧数/时间轴/多行字幕同一 Dialogue（不启动 Chrome/FFmpeg） |
| `_0921_srt_semantic.py` | 字幕 AI 语义断行（含金句接缝强制换行 `--break-at`） |
| `_0921_qc_srt.py` | 字幕 QC（切词 / 超长 / 时间重叠 / 起点偏置） |
| `_0923_jobs.py`、`_0924_jobs.py`、`_0930_jobs.py`、`_1009_jobs.py` | 各批次的素材↔账号↔平台映射与 spec 路径（引擎按 `DSH_BATCH=<批次>` 动态加载） |
| `_0923_specs.json`、`_0924_specs.json`、`_0930_specs.json`、`_1009_specs.json` | 各批次的文案 / 封面标题 / 剪辑参数 spec |
| `_use_colored.py` | 把用户提供的成品颜色文件接进打包（`--go`） |
| `_sync_project_paths.py` | 项目目录移动/改名后同步文件内路径 |
| `_test_publish_preflight.py` | 发布侧离线自测（打桩，不连蚁小二、不碰真实账号） |
| `_render_times.jsonl` | 渲染阶段耗时台账（每次渲染追加一行，追踪「是不是又变慢了」） |

## 不镜像什么（有意排除）

- **素材与成片**：`G:\0 视频未剪辑`、`E:\自动剪辑\` 下的项目（体积大、含客户内容）；
- **一次性调试脚本**：根目录上百个 `_0921_*.py` / `_0922_*.py` / `_092w_probe*.py` 等历史探查脚本；
- **凭据**：`.env`、`JOJOCODE_*`、火山引擎 key 一律不入库；
- **发布产物**：`payload_*.json`、`_pub_*/`、`_cov_*.json`、`_rec_*.json` 等运行期数据。

## 注意

- 这些脚本是**本机专用**的：路径、`client-id`、FFmpeg 位置、技能目录都按本机写死；
  换机器要改 `_0923_batch.py` 顶部的 `FF` / `KBCUT` / `STYLE` / `PRECHECK` 常量。
- 镜像只能防「本机硬盘挂了」和「改坏了想回退」，**不能**让别的机器开箱即用。
