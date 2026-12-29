# FFmpeg 原生/混合合成整片渲染（2026-12-29 起默认）

## 用户的最终决定

> 以后就采用这个渲染方案，推送到 Github 的 skill。
> 不管是不是已经验证的，默认就用混合渲染，不回退 HyperFrames。

因此从 2026-12-29 起，`auto-kbcut-publish` 的 `--stage render` 默认调用
`_ffmpeg_hybrid.py`，直接输出最终交付版。**默认不再走本机 HyperFrames，也不做自动回退。**
旧 HyperFrames 只在用户明确要求时用 `DSH_RENDER_MODE=local` 手工走；
没有用户明说，不得因报错、模板哈希变化或“未验证”擅自切回旧引擎。
报错就停下报告原因，按用户指示处理。

## 它怎么工作

1. **一次 Chrome 只截静态 RGBA 层**（`_ffmpeg_hybrid_capture.cjs`）：
   - 加载真实 package 的 `index.html`，拦截 footage 请求，不在 Chrome 里解码底片；
   - 同一个浏览器会话截 `all / topic / credentials` 三种透明图层（约 1.6 秒），
     不是每秒截图，也没有 PNG 帧序列。
   - 隐藏另一层必须用 `visibility:hidden!important`；用 `display:none` 会把同一
     flow column 下面的身份栏顶上去，overlay 就会压字（2026-12-29 实测踩到）。
2. **libass 字幕**（`build_ass`）：
   - 读 package 的 `captionSegments`，字体 `文悦后现代体 (须授权) W4-75`；
   - `PlayRes`/字号/底距/模糊随 HTML 的 `data-width/height`、`--caption-size`、
     `--caption-zone-bottom` 读取（横屏字号66/底距173，竖屏79/269 是实测对齐值）；
   - **一段多个 `lines` 必须拼成一个 Dialogue 的 `\N`**，不能发射多条同坐标事件
     叠在一起（竖屏 14s、112s 两处多行实测过）。
3. **GSAP 入场/退场用裁切小图层预计算 + overlay**：
   - 横屏：话题锁从 opacity0、y+10 → 1、0，duration0.34，power2.out（三次）；身份栏从
     opacity0、y+8 → 1、0，duration0.30，power2.out。入场各烘 11 帧透明 MOV 后，
     0.34s 后贴稳态合并 RGBA；两个入场图层的截层坐标都保持真实 flow 位置。
   - 竖屏：话题锁隐藏，只有身份栏；2.0s 开始 0.3s 淡入、y+8→0（三次 power2.out），
     持续到 6.0s，再用 0.3s 淡出到0（`(1-p)^2`）。只烘 **478×171、130 帧**
     的透明短 MOV（本地T=0对齐全片2.000s）。
   - **不要在全片 1080×1920 每帧跑 geq**：实测合成/编码会从约24s暴涨到424s。
     主视频只做普通 overlay；逐像素 alpha 曲线只在裁切小图的 11/130 帧上做。
4. **FFmpeg 一条过滤图直出最终交付版**：
   - 底片 footage + 上述时间受控 overlay；
   - `subtitles=...:fontsdir=...` 烧 libass 字幕；
   - 两遍 loudnorm（先用 `measure` 同款分析，再带 `measured_*`/`linear=true`）；
   - yuvj(full/pc) 的素材显式 `scale=in_range=full:out_range=tv,format=yuv420p`，
     原本 tv 的不转色域；成片必须 `yuv420p/tv/bt709`；
   - `tpad=stop_mode=clone` 补 recut VFR→30fps 少出的尾帧，`-frames:v`
     固定 `ceil(composition秒数×30)`（横屏5365、竖屏5472），不靠容器时长猜；
   - `h264_nvenc -preset p5 -tune hq -rc vbr -cq 14 -b:v 4M -maxrate 4M
     -bufsize 12M -g30`，AAC 192k、faststart，写 `*.ffmpeg_tmp.mp4` 完整成功
     后原子 rename 为交付版 `交付文件/<stem>_<aspect>_包装版.mp4`。

## 运行方式

**默认即新方案，不用设环境变量：**

```powershell
python E:\DSH\自动剪辑DS\_0923_batch.py --stage render --batch
python E:\DSH\自动剪辑DS\_0923_batch.py --stage render --keys "T1|小号1"
```

- `DSH_RENDER_MODE` 不设 / `ffmpeg` / `hybrid`：FFmpeg 混合（默认）。
- `DSH_RENDER_MODE=local` 或 `hyperframes`：**只在用户明确要求时**强制旧 HyperFrames；
  不自动使用，不因新渲染器报错而使用。
- `DSH_RENDER_MODE=cloud`：用户明确授权付费时走 HeyGen 云，规则见
  [render-offload.md](render-offload.md)（和默认新路线二选一）。
- `--batch` 并发默认仍2；`--jobs N` / `DSH_STAGE_JOBS` 可覆盖（新路线未做高并发标定，
  不要自行拍脑袋加到很大）。
- 渲染后照旧清 `_bgm.json` 与无BGM备份，必须重跑 `--stage bgm`。后续 postcheck /
  precheck / 发布步骤完全沿用。

## 失败、诊断、没有回退

- **字幕文字门新增：拉丁/数字 token 不得被换行或字幕段切开**（2026-12-29 用户指出
  `会比较高一点但是做f` / `B也真的哈` 把 `FB` 拆开）。`check_subtitle_text.py`
  现在对块内行边界、相邻 SRT 块边界都 FAIL；`_ffmpeg_hybrid.py` 读
  `captionSegments.lines` 时也单查，不合格直接停，不走镜头对齐/编码。合并后按
  `FB / IG / WA / B2B` 的规范大小写写（至少 `FB` 不能是 `fB`）。同类历史导出还扫到
  `Wayback`+`Machine`、`B`+`to B` 等跨段切断，全按这一门处理。
- **测试/样片也必须过真实文字门并通读**：2026-12-29 竖屏基准样片直接取了归档
  字幕导出重建包，漏过 `subs_gate`（集成测试还临时 monkeypatch 了它），结果样片
  烧出了上述 FB 拆分。性能/几何数据仍可用，但那张样片不当作可发布成片；
  以后 benchmark 不能用假门绕过，必须先改好 SRT → 重跑 package → render。
- 失败会抛 `SystemExit`，日志里明确写“FFmpeg 混合渲染失败（默认不回退 HyperFrames）”。
  不要自动改 `DSH_RENDER_MODE`；把错误和证据报给用户，等明确指示。
- 单条证据在 `工作文件/_ffmpeg_hybrid/render.json`（资格、层坐标、filter_complex、
  loudnorm实测值、耗时、输出探测）和 `render.log`；每次重跑会重建该目录。
- 运行汇总追加到 `E:\DSH\自动剪辑DS\_ffmpeg_hybrid_times.jsonl`（与本机旧
  `_render_times.jsonl` 分账；不要混算）。
- `DSH_CHROME_PATH`、`DSH_HYBRID_PUPPETEER_CORE`、`DSH_FFMPEG_BIN`、
  `DSH_FFPROBE_BIN` 可覆盖工具路径；`DSH_FFMPEG_CQ` 默认14，`DSH_FFMPEG_TIMES_JSONL`
  可改汇总路径。
- **结构/能力问题仍会报错**（不是回退）：例如模板 DOM 缺必要层、captionSegments 不能解析、
  素材非 yuv420p/yuvj420p、画幅不是1920×1080/1080×1920、video-scale非1等。
  style/packaging_mode/motion/diagram_windows/emphasis/模板或字体哈希不匹配现在只记
  `warnings` 并继续尝试（按用户要求“不管是不是已经验证都默认混合”）；但这些高级
  特效目前没有一等复刻，output 可能不保留它们，需在日志/汇报中如实提示用户，
  后续按需升级渲染器而不是自动回退。

## 已做的生产化回归（2026-12-29）

同一台 i5-10600KF + RTX4060 8GB、同一批真实 1229 T3 源重建 package、单任务：

| 样本 | HyperFrames 基线（旧路线完整收口） | 生产 `_ffmpeg_hybrid.py` | 加速 |
|---|---:|---:|---:|
| 横屏 小号1 T3：178.82s/1080p/60段 | 436.6s | **47.8s** | **9.1×** |
| 竖屏 大号 T3：182.39s/1080p/89段，含2段多行 | 422.6s | **34.3s** | **12.3×** |

生产版相对对照最终版：横屏 SSIM0.991118；竖屏 SSIM0.989895。
横屏成片5365帧、3.614Mbps、−23.01LUFS；竖屏5472帧、4.160Mbps、−23.01LUFS；
两者都 yuv420p/tv/bt709。抽帧检查：横屏 0.15s/0.3s/1.0s 的话题锁+身份栏入场位置与
透明度对齐；竖屏 2.15/4.0/6.1s 身份栏对齐；竖屏14s/112s 两处多行字幕已修复为上下两行。

已知差异：libass 阴影是多层 CSS text-shadow 的近似；个别运动/转场帧与尾帧的
编码像素有差异（全片 SSIM 见上），需按既有 precheck/postcheck 和人工抽检继续把关。
**不得因为“默认用混合”就跳过既有的字幕文字门、预览、抽检、precheck 或发布回查。**

样片与详细数据：`E:\DSH\自动剪辑DS\_bench_ffmpeg\BENCHMARK.md`、
`portrait\PORTRAIT_BENCHMARK.md`（原型数据）；生产化复测输出
`_bench_ffmpeg\production_landscape.mp4` / `_bench_ffmpeg\production_portrait.mp4`。
