# 老秦口播剪辑（laoqin-koubo）

老秦个人定制的口播剪辑与发布工作流，聚合四个技能：

- `kbcut`：知识口播 AI 剪辑主流程（火山引擎转写、HyperFrames 包装、封面、发布物料），包含「5.2 字幕语义断行」必做步骤。
- `kbcut-style`：HyperFrames 风格预设（founder-interview 等）；横屏 IP 介绍整段常驻、竖屏仅 2–6 秒显示。
- `auto-kbcut-publish`：编排层，触发词「开始剪辑」，负责素材扫描、增量剪辑、活人感写作、gpt-image-2 生图封面、蚁小二定时发布与状态回写。
- `auto-kbcut-publish/diagram` + `motion`：**随片示意图**。按上下文挑 1–2 处（流程 / 对比），用 HyperFrames 做成 3–8 秒动效图，在**包装前**合成进底图；包装只让话题锁/身份栏在窗口内让位，**字幕保持不动、压在图上面**。入口门规定每次任务先问「要不要随片示意图」，未确认不开剪；规则见 `auto-kbcut-publish/motion/README.md`。
- `kbcut-style/founder-interview/template-motion.html`：上一版的字幕动效模板，保留但**不再作为动效入口**；字幕动画不做。
- `ffmpeg-hdr-color`：HDR/HLG → BT.709 SDR 的色调映射与色彩空间转换（kbcut 处理 iPhone HLG 素材时依赖）。上游为公开仓库 `damionrashford/media-os` 的 `skills/ffmpeg-hdr-color`，本仓库保存本地定制版：`hdrcolor.py` 增加 `--gpu`（有 NVENC 则走 GPU、否则自动回退 `libx264`），色调映射链与上游保持一致。同步上游更新时，注意保留这一处本地改动。

四个技能默认走 GPU 编码（NVENC）：口播优化版用 `hevc_nvenc`/`h264_nvenc -rc vbr -cq 26 -b:v 0`，成片压缩用 `h264_nvenc -cq 19 -b:v 4M`（**2026-10-10 用户看样片后定档，原 8M**；4.17 Mbps 实测 SSIM 0.9952，发布端数据量减半），HyperFrames 渲染加 `--gpu` 并允许 **2 路并发**（`_render_broker.py` 默认 `RENDER_SLOTS=2`，实测吞吐 1.9×）；无显卡或编码失败时自动回退 CPU。实测 60 秒 1080p 素材：`libx264` 压缩耗 CPU 105.6s，`h264_nvenc` 约 2s。渲染耗时基准与并发度、码率定档依据见 `auto-kbcut-publish/references/config.md` 对应章节。

**2026-12-29 起：整片渲染默认改用 FFmpeg 原生/混合合成直出，不再默认 HyperFrames、不自动回退。** 用户决定「以后就采用这个渲染方案」「不管是不是已经验证的，默认就用混合渲染，不回退 HyperFrames」。新默认 `_ffmpeg_hybrid.py`：Chrome 一次截静态 RGBA 图文层 + libass 字幕 + 裁切小图层预生成 GSAP 入场/退场短 MOV + FFmpeg overlay/loudnorm/NVENC 一次出交付版，不再逐帧截图、不再 raw 二次编码，约 **9–12×** 快。真实 1229 横/竖两条生产化回归见 [ffmpeg-hybrid.md](auto-kbcut-publish/references/ffmpeg-hybrid.md)。`DSH_RENDER_MODE=local` 仅在用户明确要求时手工走旧 HyperFrames；`cloud` 仍是另需明确授权的 HeyGen 官方云付费分支，说明见 [render-offload.md](auto-kbcut-publish/references/render-offload.md)。

另外本仓库保存一份 `yixiaoer/SKILL.md`：蚁小二 skill 本体由 `yxer update` 安装与更新，但 `SKILL.md` 开头那段「用户既定偏好（本机覆盖）」是本机定制，**执行过 `yxer update` 之后要把本仓库这份覆盖回 `C:\Users\NBAMA\.agents\skills\yixiaoer\SKILL.md`**，否则「发布一律走本机通道」等长期默认值会丢失。

账号映射、字幕规则与默认参数见 `auto-kbcut-publish/references/config.md`。
